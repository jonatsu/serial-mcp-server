"""Single writer thread per serial connection.

Every byte sent to a port goes through one ``SerialWriter``: MCP write tools
and the PTY mirror both submit jobs to it. The reader thread never writes, so
a slow paced write cannot delay receiving.
"""

from __future__ import annotations

import logging
import threading
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, InvalidStateError
from dataclasses import dataclass, field
from typing import Any

import serial as pyserial

from serial_mcp_server.port.pacing import NO_PACING, Pacing
from serial_mcp_server.portlog.log import PortLogSlot

logger = logging.getLogger("serial_mcp_server")

SOURCE_MCP = "mcp"
SOURCE_MIRROR = "mirror"

# Longest ``join`` waits for the writer thread at close. A thread still blocked in a serial write after that
# is left running with a warning, and the caller goes on to close the port.
JOIN_TIMEOUT_S = 3.0


class WriterClosed(Exception):
    """The writer was stopped, so it accepts or runs no more jobs."""


class WriteAborted(Exception):
    """A write stopped before its payload was fully sent.

    Attributes:
        bytes_written: Bytes the port accepted before the write stopped.
    """

    def __init__(self, message: str, bytes_written: int) -> None:
        super().__init__(message)
        self.bytes_written = bytes_written


# Without pacing, a file still goes out in segments so cancel and bytes_written
# work as they do for paced writes. Only file sends use it (``serial.send_file`` and ``@send_file``);
# an unpaced ``serial.write`` is one segment. Segments follow each other with no delay, each after a flush.
UNPACED_SEGMENT_BYTES = 4096


@dataclass(eq=False)
class WriteJob:
    """One queued write. ``future`` resolves to the number of bytes written.

    ``accepted`` counts the bytes the port took so far. Only the writer thread changes it; read it once
    ``future`` is done, for the progress of a write that failed with an error carrying no count of its own.
    """

    payload: bytes
    pacing: Pacing
    source: str
    future: Future[int] = field(default_factory=Future)
    cancel: threading.Event = field(default_factory=threading.Event)
    accepted: int = 0


def bytes_written_by(job: WriteJob) -> int:
    """The bytes a finished *job* got onto the port, also when it failed with an error that carries no count."""
    future = job.future
    if future.cancelled():
        return 0
    error = future.exception()
    if isinstance(error, WriteAborted):
        return error.bytes_written
    return job.accepted if error is not None else future.result()


def _write_segment(ser: Any, segment: bytes, bytes_before: int) -> int:
    """Write one segment, turning a pyserial write timeout into ``WriteAborted``."""
    try:
        return ser.write(segment)
    except pyserial.SerialTimeoutException as exc:
        # n_written counts completed segments only, so it is a lower bound:
        # the host may have accepted part of this segment.
        raise WriteAborted(f"Write timed out after {bytes_before} byte(s): {exc}", bytes_before) from exc


def write_serial_payload(
    ser: Any,
    payload: bytes,
    pacing: Pacing,
    cancel: threading.Event | None = None,
    on_sent: Callable[[bytes, int], None] | None = None,
) -> int:
    """Write bytes to a serial port, pausing between drained segments when paced.

    Without pacing the whole payload is one segment, and so one ``ser.write`` call. That call runs under the
    port's write timeout. With pyserial's POSIX backend that is
    one budget for the whole call, so a payload the OS cannot buffer and send within it fails with
    ``WriteAborted``. *cancel* is checked only between segments, so an unpaced write cannot be cancelled
    once it has started.

    Returns:
        The number of bytes the port accepted.

    Raises:
        WriteAborted: *cancel* was set, or the port timed out, before the payload
            was fully sent. ``bytes_written`` counts completed segments.
    """
    if not pacing.is_paced:
        if cancel is not None and cancel.is_set():
            raise WriteAborted("Write cancelled.", 0)
        n = _write_segment(ser, payload, bytes_before=0)
        if on_sent is not None:
            on_sent(payload, n)
        return n

    cancel = cancel or threading.Event()
    size, delay_s = pacing.segment_size, pacing.segment_delay_ms / 1000.0
    n_written = 0
    for offset in range(0, len(payload), size):
        if cancel.is_set():
            raise WriteAborted("Write cancelled.", n_written)
        segment = payload[offset : offset + size]
        n = _write_segment(ser, segment, n_written)
        if on_sent is not None:
            on_sent(segment, n)
        n_written += n
        ser.flush()
        if n != len(segment):
            break
        if offset + size < len(payload) and cancel.wait(delay_s):
            raise WriteAborted("Write cancelled.", n_written)
    return n_written


def _fail(job: WriteJob, exc: BaseException) -> None:
    """Resolve *job* with an error unless its caller already cancelled it."""
    try:
        job.future.set_exception(exc)
    except InvalidStateError:
        pass


class SerialWriter:
    """Runs write jobs for one serial port, one at a time, in submission order.

    The writer owns the connection's default pacing and taps the bytes the port accepts into the port log.
    Changing ``pacing`` affects jobs submitted afterwards.

    The queue has no size limit. Only mirror input is bounded, by the reader (``MIRROR_BACKLOG_LIMIT``), which
    checks ``pending_bytes``.
    """

    def __init__(self, ser: Any, pacing: Pacing = NO_PACING, log_slot: PortLogSlot | None = None) -> None:
        self.ser = ser
        self.pacing = pacing
        self.log_slot = log_slot if log_slot is not None else PortLogSlot()
        self._cond = threading.Condition()
        self._queue: deque[WriteJob] = deque()
        self._current: WriteJob | None = None
        self._pending_bytes: dict[str, int] = {}
        self._closed = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="serial-writer")
        self._thread.start()

    def submit(self, payload: bytes, pacing: Pacing | None = None, source: str = SOURCE_MCP) -> WriteJob:
        """Queue *payload* for writing.

        Raises:
            WriterClosed: The writer was stopped.
        """
        job = WriteJob(payload, self.pacing if pacing is None else pacing, source)
        with self._cond:
            if self._closed:
                raise WriterClosed("Connection is closed.")
            self._queue.append(job)
            self._pending_bytes[source] = self._pending_bytes.get(source, 0) + len(payload)
            self._cond.notify()
        return job

    def pending_bytes(self, source: str) -> int:
        """Bytes from *source* that are queued or being written."""
        with self._cond:
            return self._pending_bytes.get(source, 0)

    def discard_pending(self) -> None:
        """Fail every queued job and cancel the running one.

        The cancel takes effect at the next segment boundary or pause, so an unpaced write that has already
        started still completes.
        """
        with self._cond:
            queued = self._drain_locked()
        for job in queued:
            _fail(job, WriteAborted("Write discarded by flush.", 0))

    def stop(self) -> None:
        """Refuse new jobs, cancel the running one, and fail the queued ones."""
        with self._cond:
            self._closed = True
            queued = self._drain_locked()
            self._cond.notify_all()
        for job in queued:
            _fail(job, WriterClosed("Connection closed before the write started."))

    def join(self, timeout: float = JOIN_TIMEOUT_S) -> None:
        """Wait up to *timeout* seconds for the thread to exit; keep the handle and warn if it does not."""
        if self._thread is None:
            return
        self._thread.join(timeout=timeout)
        if self._thread.is_alive():
            logger.warning("Writer thread for %s did not stop within %.1f s.", self.ser.port, timeout)
        else:
            self._thread = None

    @property
    def alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _drain_locked(self) -> list[WriteJob]:
        """Remove and return the queued jobs and cancel the running one. Caller holds the lock."""
        queued = list(self._queue)
        self._queue.clear()
        for job in queued:
            self._release(job)
        if self._current is not None:
            self._current.cancel.set()
        return queued

    def _release(self, job: WriteJob) -> None:
        """Remove *job*'s bytes from the pending count. Caller holds the lock."""
        self._pending_bytes[job.source] -= len(job.payload)

    def _next_job(self) -> WriteJob | None:
        with self._cond:
            while not self._queue and not self._closed:
                self._cond.wait()
            if self._closed:
                return None
            job = self._queue.popleft()
            self._current = job
            return job

    def _run(self) -> None:
        while (job := self._next_job()) is not None:
            try:
                self._execute(job)
            finally:
                with self._cond:
                    self._current = None
                    self._release(job)

    def _execute(self, job: WriteJob) -> None:
        # Skip a job whose caller cancelled it while queued; writing it would
        # send bytes nobody wants, and set_result on it would raise.
        if not job.future.set_running_or_notify_cancel():
            return

        def sent(segment: bytes, accepted: int) -> None:
            job.accepted += accepted
            self.log_slot.tx(segment, job.source, accepted)

        try:
            n = write_serial_payload(self.ser, job.payload, job.pacing, job.cancel, sent)
            if not job.pacing.is_paced:
                self.ser.flush()
        except BaseException as exc:  # hand every failure to the waiting caller
            job.future.set_exception(exc)
        else:
            job.future.set_result(n)

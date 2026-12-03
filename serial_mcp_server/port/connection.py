"""``SerialConnection``: one open port with its writer, reader, buffer, and log slot."""

from __future__ import annotations

import logging
import os
import sys
import threading
import time
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import serial as pyserial

from serial_mcp_server.port.buffer import SerialBuffer
from serial_mcp_server.port.pacing import frame_bits, wire_seconds
from serial_mcp_server.port.reader import ReaderThread
from serial_mcp_server.port.writer import SerialWriter
from serial_mcp_server.portlog.log import PortLogSlot

logger = logging.getLogger("serial_mcp_server")

# How long ``stop_connections`` waits for all the threads it stops, together. Threads still running then are
# left behind and their ports closed. The server's exit waits for this stop, so the limit also bounds how long
# the server takes to exit with connections open.
STOP_LIMIT_SECONDS = 3.0
# How long ``stop_connections`` lets queued output leave all its ports, together, before it discards the rest
# and closes them; see ``_close_ports``. One second carries about 11 KB at 115200 baud.
PORT_DRAIN_SECONDS = 1.0
_DRAIN_POLL_SECONDS = 0.01
# How long the server and the command may take to stop their connections when they exit: the joins, the port
# drain, and a second to close the logs and ports. A close that blocks past it, such as a log on a stalled disk,
# makes ``exit_deadline`` end the process, which loses whatever the port logs had not written yet.
EXIT_DEADLINE_SECONDS = 5.0


@dataclass
class SerialConnection:
    """A managed serial port connection."""

    connection_id: str
    port: str
    baudrate: int
    bytesize: int
    parity: str
    stopbits: float
    # Seconds. The default wait of the read tools, 200 ms unless ``serial.open`` set it. pyserial's own read
    # timeout is ``READ_POLL_MS`` instead, whatever this is.
    timeout: float
    # Seconds. How long one ``ser.write`` may block; see ``write_serial_payload``.
    write_timeout: float
    encoding: str
    newline: str
    ser: pyserial.Serial
    writer: SerialWriter
    buffer: SerialBuffer = field(default_factory=SerialBuffer)
    reader: ReaderThread | None = None
    opened_at: float = field(default_factory=time.time)
    last_seen_ts: float = field(default_factory=time.time)
    spec: dict[str, Any] | None = None

    def wire_seconds(self, size: int) -> float:
        """Time *size* bytes take on the wire at this port's baud rate and frame settings."""
        return wire_seconds(size, self.baudrate, frame_bits(self.bytesize, self.parity, self.stopbits))

    @property
    def log_slot(self) -> PortLogSlot:
        """The port log holder shared with this connection's writer and reader."""
        return self.writer.log_slot


def stop_connections(conns: list[SerialConnection], limit: float = STOP_LIMIT_SECONDS) -> None:
    """Signal every connection's threads before joining any, then close the logs and ports.

    All the joins together wait at most *limit* seconds, however many connections there are. A thread that
    has not stopped by then is left running, and its port is closed anyway.
    """
    deadline = time.monotonic() + limit

    def remaining() -> float:
        return max(0.0, deadline - time.monotonic())

    for conn in conns:
        conn.writer.stop()
        if conn.reader is not None:
            conn.reader.signal_stop()
    for conn in conns:
        conn.writer.join(remaining())
        if conn.reader is not None:
            try:
                conn.reader.join(remaining())
            except Exception:
                logger.warning("Reader for %s did not stop cleanly.", conn.port, exc_info=True)
        try:
            conn.log_slot.close_log()
        except Exception:
            logger.warning("Closing the port log for %s failed.", conn.port, exc_info=True)
    _close_ports(conns)


@contextmanager
def exit_deadline(status: int, seconds: float = EXIT_DEADLINE_SECONDS) -> Generator[None]:
    """Run the block, which ends the process's work; if it is still running after *seconds*, exit with *status*.

    Python cannot stop a stuck thread, so the only way past one is to end the whole process: a daemon timer logs
    the threads still running and calls ``os._exit``, which skips every cleanup that has not run yet. Finishing
    the block in time cancels the timer. An exception out of the block, such as a second Ctrl-C, leaves it
    running: the stop's worker thread may still be stuck, and the interpreter would wait for it at exit. A
    process that exits in time ends the daemon timer with it.
    """
    timer = threading.Timer(seconds, _force_exit, args=(status, seconds))
    timer.daemon = True
    timer.name = "serial-exit-deadline"
    timer.start()
    yield
    timer.cancel()


def _force_exit(status: int, seconds: float) -> None:
    current = threading.current_thread()
    running = sorted(thread.name for thread in threading.enumerate() if thread is not current)
    try:
        logger.error(
            "Stopping took longer than %.0f s, so the process exits with status %d without waiting further. "
            "Threads still running: %s.",
            seconds,
            status,
            ", ".join(running),
        )
        sys.stderr.flush()
    finally:
        os._exit(status)


def _queued_output(ser: pyserial.Serial) -> int:
    """Bytes the port's driver still holds to send; 0 when the port cannot tell."""
    try:
        return int(ser.out_waiting)
    except (OSError, ValueError, pyserial.SerialException):
        return 0


def _close_ports(conns: list[SerialConnection]) -> None:
    """Close every open port, first letting queued output go out for at most ``PORT_DRAIN_SECONDS`` in total.

    A write returns once the driver holds its bytes, so closing at once would cut off the end of the last
    command. Closing with output still queued is no better: Linux holds ``close()`` until a real UART or USB
    adapter sends it, for up to the port's ``closing_wait`` (30 s by default, or forever), which a peer that
    never takes the bytes turns into a hang. Output still queued at the deadline is discarded instead.
    """
    open_conns = []
    for conn in conns:
        try:
            if conn.ser.is_open:
                open_conns.append(conn)
        except Exception:
            logger.warning("Checking %s failed.", conn.port, exc_info=True)
    deadline = time.monotonic() + PORT_DRAIN_SECONDS
    while any(_queued_output(conn.ser) for conn in open_conns) and time.monotonic() < deadline:
        time.sleep(_DRAIN_POLL_SECONDS)
    for conn in open_conns:
        try:
            queued = _queued_output(conn.ser)
            if queued:
                logger.warning("Discarding %d unsent bytes queued for %s.", queued, conn.port)
                conn.ser.reset_output_buffer()
            conn.ser.close()
        except Exception:
            logger.warning("Closing %s failed.", conn.port, exc_info=True)

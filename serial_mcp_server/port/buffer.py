"""``SerialBuffer``: the thread-safe byte buffer that holds received bytes until a tool reads them."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import NamedTuple

logger = logging.getLogger("serial_mcp_server")


# ---------------------------------------------------------------------------
# SerialBuffer — thread-safe byte buffer
# ---------------------------------------------------------------------------


# The read tools' ``MAX_READ_BYTES`` is this value, so one read can take the whole buffer.
DEFAULT_BUFFER_BYTES = 1_048_576  # 1 MiB


class Received(NamedTuple):
    """Bytes a read took from the buffer, and the receive position of the first of them."""

    position: int
    data: bytes


class SerialBuffer:
    """Thread-safe byte buffer with blocking reads.

    The background reader writes into this buffer. MCP tool handlers
    read from it, and a read removes the bytes it returns.

    The buffer holds at most *max_size* bytes. A write that would pass the limit drops the oldest unread bytes
    and keeps the newest, so a device that sends faster than tools read loses its earlier output without an
    error. The writer never blocks and the serial reader is never slowed. The loss shows only in
    ``dropped_bytes`` (``serial.connection_status``) and as ``buffer_drop`` events in the port log.

    Every byte written has a receive position: the number of bytes written before it. Bytes that a read, a
    ``clear``, or a drop removes keep their positions, so a position names the same byte in the port log.
    """

    def __init__(
        self, max_size: int = DEFAULT_BUFFER_BYTES, on_drop: Callable[[int], None] | None = None
    ) -> None:
        self._buf = bytearray()
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._max_size = max_size
        self._on_drop = on_drop
        self._dropped_bytes = 0
        self._head = 0  # receive position of the first byte in _buf

    @property
    def end_position(self) -> int:
        """Receive position of the next byte written: the count of bytes written so far."""
        with self._lock:
            return self._head + len(self._buf)

    def write(self, data: bytes) -> None:
        """Append data to the buffer and wake any waiting readers.

        When the buffer exceeds its limit, the oldest bytes are dropped and counted, and
        ``on_drop`` is called with the count after the lock is released.
        """
        if not data:
            return
        excess = 0
        with self._cond:
            self._buf.extend(data)
            if len(self._buf) > self._max_size:
                excess = len(self._buf) - self._max_size
                del self._buf[:excess]
                self._head += excess
                self._dropped_bytes += excess
            self._cond.notify_all()
        if excess and self._on_drop is not None:
            self._on_drop(excess)

    def read(self, nbytes: int, timeout: float) -> bytes:
        """``receive`` without the position."""
        return self.receive(nbytes, timeout).data

    def read_until(self, delimiter: bytes, max_bytes: int, timeout: float) -> bytes:
        """``receive_until`` without the position."""
        return self.receive_until(delimiter, max_bytes, timeout).data

    def receive(self, nbytes: int, timeout: float) -> Received:
        """Read up to *nbytes*, blocking until data arrives or *timeout* expires.

        Returns as soon as any byte is buffered, so the result can be shorter than *nbytes*; it is empty
        only on timeout, at the position the next byte will have.
        """
        deadline = time.monotonic() + timeout
        with self._cond:
            while not self._buf:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return Received(self._head, b"")
                self._cond.wait(timeout=remaining)
            return self._take(min(nbytes, len(self._buf)))

    def receive_until(self, delimiter: bytes, max_bytes: int, timeout: float) -> Received:
        """Read until *delimiter* is found, *max_bytes* reached, or *timeout* expires.

        On a timeout or at *max_bytes* it returns whatever it has, without the delimiter, and removes those
        bytes, so a partial reply is not left for the next read.
        """
        deadline = time.monotonic() + timeout
        with self._cond:
            while True:
                idx = self._buf.find(delimiter)
                if idx != -1:
                    return self._take(min(idx + len(delimiter), max_bytes))
                if len(self._buf) >= max_bytes:
                    return self._take(max_bytes)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return self._take(min(len(self._buf), max_bytes))
                self._cond.wait(timeout=remaining)

    def _take(self, count: int) -> Received:
        """Remove the first *count* bytes; the caller holds the lock."""
        taken = Received(self._head, bytes(self._buf[:count]))
        del self._buf[:count]
        self._head += count
        return taken

    def clear(self) -> int:
        """Discard all buffered data and return how many bytes that was. It is not counted in ``dropped_bytes``."""
        with self._lock:
            discarded = len(self._buf)
            self._buf.clear()
            self._head += discarded
            return discarded

    @property
    def dropped_bytes(self) -> int:
        """Bytes discarded because the buffer was full and nothing read them in time."""
        with self._lock:
            return self._dropped_bytes

    @property
    def available(self) -> int:
        """Number of bytes currently in the buffer."""
        with self._lock:
            return len(self._buf)

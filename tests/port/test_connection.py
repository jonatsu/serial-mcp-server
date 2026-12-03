"""Tests for serial_mcp_server.port.connection — SerialConnection."""

from __future__ import annotations

import time
from typing import cast
from unittest.mock import MagicMock

from serial_mcp_server.port.connection import SerialConnection, stop_connections
from serial_mcp_server.port.reader import ReaderThread
from serial_mcp_server.port.writer import SerialWriter


class _StuckThread:
    """A writer or reader whose thread never stops: each join waits its whole timeout."""

    def __init__(self) -> None:
        self.log_slot = MagicMock()  # SerialConnection.log_slot reads it from the writer

    def stop(self) -> None: ...

    def signal_stop(self) -> None: ...

    def join(self, timeout: float = 3.0) -> None:
        time.sleep(timeout)


def _stuck_connection(connection_id: str) -> SerialConnection:
    conn = SerialConnection(
        connection_id=connection_id,
        port=f"/dev/{connection_id}",
        baudrate=115200,
        bytesize=8,
        parity="N",
        stopbits=1,
        timeout=0.2,
        write_timeout=0.2,
        encoding="utf-8",
        newline="\n",
        ser=MagicMock(),
        writer=cast("SerialWriter", _StuckThread()),
    )
    conn.reader = cast("ReaderThread", _StuckThread())
    return conn


def test_stopping_stuck_connections_waits_at_most_the_limit_in_total():
    conns = [_stuck_connection(f"s{index}") for index in range(3)]
    start = time.monotonic()

    stop_connections(conns, limit=0.2)

    # Six stuck threads; one fresh 0.2 s wait each would take 1.2 s.
    assert time.monotonic() - start < 0.5
    assert all(cast("MagicMock", conn.ser).close.called for conn in conns)


class TestSerialConnection:
    def test_defaults(self):
        conn = SerialConnection(
            connection_id="s1",
            port="/dev/ttyUSB0",
            baudrate=115200,
            bytesize=8,
            parity="N",
            stopbits=1,
            timeout=0.2,
            write_timeout=0.2,
            encoding="utf-8",
            newline="\n",
            ser=MagicMock(),
            writer=SerialWriter(MagicMock()),
        )
        assert conn.opened_at > 0
        assert conn.last_seen_ts > 0

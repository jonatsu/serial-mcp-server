"""Tests for serial_mcp_server.port.reader — ReaderThread."""

from __future__ import annotations

import time
from typing import cast
from unittest.mock import MagicMock, PropertyMock

from serial_mcp_server.port.buffer import SerialBuffer
from serial_mcp_server.port.reader import ReaderThread
from serial_mcp_server.portlog.log import PortLogSlot


class TestReaderThread:
    def test_data_flows_to_buffer(self):
        buf = SerialBuffer()
        ser = MagicMock()
        type(ser).in_waiting = PropertyMock(side_effect=[5, 0, 0, 0])
        ser.read.side_effect = [b"hello", b"", b"", b""]

        reader = ReaderThread(ser, buf)
        reader.start()
        time.sleep(0.1)
        reader.stop()

        assert buf.available >= 5
        assert buf.read(5, timeout=0.01) == b"hello"

    def test_start_stop(self):
        buf = SerialBuffer()
        ser = MagicMock()
        type(ser).in_waiting = PropertyMock(return_value=0)
        ser.read.return_value = b""

        reader = ReaderThread(ser, buf)
        reader.start()
        assert reader.alive
        reader.stop()
        assert not reader.alive

    def test_mirror_info_returns_none(self):
        buf = SerialBuffer()
        ser = MagicMock()
        reader = ReaderThread(ser, buf)
        assert reader.mirror_info() is None

    def test_delivers_to_subscriber_after_log_and_buffer(self):
        buffer = SerialBuffer()
        events = []

        class LogSlot:
            def rx(self, data, rx_pos=None):
                events.append(("log", data))

        class Subscriber:
            def feed(self, data):
                events.append(("subscriber", data, buffer.available))

            def close(self, error=None):
                pass

        reader = ReaderThread(MagicMock(), buffer, cast("PortLogSlot", LogSlot()))
        reader.subscribe(Subscriber())

        reader._deliver(b"hello")

        assert events == [("log", b"hello"), ("subscriber", b"hello", 5)]
        assert buffer.read(5, timeout=0.01) == b"hello"

    def test_the_log_gets_each_chunk_at_the_position_the_buffer_gives_it(self):
        buffer = SerialBuffer()
        logged = []

        class LogSlot:
            def rx(self, data, rx_pos=None):
                logged.append((rx_pos, data))

        reader = ReaderThread(MagicMock(), buffer, cast("PortLogSlot", LogSlot()))
        buffer.write(b"before the log")  # 14 bytes received earlier
        reader._deliver(b"abc")
        reader._deliver(b"de")

        assert logged == [(14, b"abc"), (17, b"de")]
        buffer.read(14, timeout=0.01)
        assert buffer.receive(5, timeout=0.01) == (14, b"abcde")


# ---------------------------------------------------------------------------
# MirrorSession (Unix only)
# ---------------------------------------------------------------------------

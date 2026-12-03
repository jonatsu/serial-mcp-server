"""Tests for serial_mcp_server.port.connection — SerialConnection."""

from __future__ import annotations

import subprocess
import sys
import time
from typing import cast
from unittest.mock import MagicMock

import serial as pyserial

from serial_mcp_server.port import connection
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
    cast("MagicMock", conn.ser).out_waiting = 0
    return conn


def test_stopping_stuck_connections_waits_at_most_the_limit_in_total():
    conns = [_stuck_connection(f"s{index}") for index in range(3)]
    start = time.monotonic()

    stop_connections(conns, limit=0.2)

    # Six stuck threads; one fresh 0.2 s wait each would take 1.2 s.
    assert time.monotonic() - start < 0.5
    assert all(cast("MagicMock", conn.ser).close.called for conn in conns)


class _DrainingPort:
    """A port whose driver sends one queued byte per check of ``out_waiting``."""

    def __init__(self, queued: int) -> None:
        self.queued = queued
        self.is_open = True
        self.calls: list[str] = []

    @property
    def out_waiting(self) -> int:
        self.queued = max(0, self.queued - 1)
        return self.queued

    def reset_output_buffer(self) -> None:
        self.calls.append("reset_output_buffer")
        self.queued = 0

    def close(self) -> None:
        self.calls.append(f"close with {self.queued} queued")
        self.is_open = False


def _connection_on(port: object) -> SerialConnection:
    conn = _stuck_connection("s0")
    conn.ser = cast("pyserial.Serial", port)
    conn.writer = cast("SerialWriter", _StoppedThread())
    conn.reader = None
    return conn


class _StoppedThread(_StuckThread):
    def join(self, timeout: float = 3.0) -> None: ...


def test_a_port_closes_once_its_queued_output_has_left():
    port = _DrainingPort(queued=5)

    stop_connections([_connection_on(port)])

    assert port.calls == ["close with 0 queued"]


def test_output_still_queued_at_the_drain_limit_is_discarded_before_the_close(monkeypatch):
    monkeypatch.setattr(connection, "PORT_DRAIN_SECONDS", 0.1)
    port = _DrainingPort(queued=1_000_000)
    start = time.monotonic()

    stop_connections([_connection_on(port)])

    assert time.monotonic() - start < 0.5
    assert port.calls == ["reset_output_buffer", "close with 0 queued"]


# Runs exit_deadline in a child process, because a deadline that fires ends the process it runs in.
_DEADLINE_CHILD = """
import logging, sys, threading, time
from serial_mcp_server.port.connection import exit_deadline
logging.basicConfig(level=logging.WARNING)
block_seconds = float(sys.argv[1])
with exit_deadline(7, seconds=0.3):
    if block_seconds:
        stuck = threading.Thread(target=time.sleep, args=(60,), name="stuck-close")
        stuck.start()
        stuck.join(block_seconds)
time.sleep(0.6)  # past the deadline, so a timer left running would end the process here
print("left the block", flush=True)
"""


# A second Ctrl-C during the stop: the block raises while the stop's worker, a non-daemon thread, still runs, and
# the interpreter would wait for that thread at exit.
_INTERRUPTED_CHILD = """
import threading, time
from serial_mcp_server.port.connection import exit_deadline
worker = threading.Thread(target=time.sleep, args=(20,), name="stuck-stop")
worker.start()
try:
    with exit_deadline(7, seconds=0.3):
        raise KeyboardInterrupt
except KeyboardInterrupt:
    pass
"""


def _run_deadline_child(
    block_seconds: float, code: str = _DEADLINE_CHILD
) -> tuple[subprocess.CompletedProcess[str], float]:
    start = time.monotonic()
    child = subprocess.run(  # noqa: S603 - fixed interpreter and code
        [sys.executable, "-c", code, str(block_seconds)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return child, time.monotonic() - start


def test_a_block_that_overruns_the_exit_deadline_ends_the_process_naming_the_stuck_thread():
    child, elapsed = _run_deadline_child(block_seconds=60)

    assert child.returncode == 7
    assert "left the block" not in child.stdout
    assert "stuck-close" in child.stderr
    # The stuck thread is not a daemon thread, so only os._exit can end the process before its 60 s sleep.
    assert elapsed < 10


def test_an_interrupt_that_leaves_the_block_keeps_the_exit_deadline():
    child, elapsed = _run_deadline_child(block_seconds=0, code=_INTERRUPTED_CHILD)

    assert child.returncode == 7
    assert "stuck-stop" in child.stderr
    assert elapsed < 10  # the stuck worker sleeps 20 s, and only the deadline ends the process sooner


def test_a_block_that_ends_in_time_cancels_the_exit_deadline():
    child, _elapsed = _run_deadline_child(block_seconds=0)

    assert child.returncode == 0
    assert child.stdout == "left the block\n"
    assert child.stderr == ""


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

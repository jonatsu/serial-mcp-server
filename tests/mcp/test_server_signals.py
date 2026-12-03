"""Process-level tests of how the real server ends on SIGTERM and on a second SIGINT."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator

import pytest

from tests.mcp.test_stdin import _read_response_line

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals to a child process")

# The server's exit deadline is 5 s; a stuck stop must end the process near it, far below the 30 s sleep.
STUCK_STOP_SECONDS = 30
EXIT_WAIT_SECONDS = 5
FORCED_EXIT_STATUS = 1

_INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "t", "version": "0"},
    },
}
_RUN_SERVER = "runpy.run_module('serial_mcp_server', run_name='__main__', alter_sys=True)"
_RESET_SIGINT = "import runpy, signal; signal.signal(signal.SIGINT, signal.default_int_handler); "
_STUCK_STOP = (
    "import time, serial_mcp_server.mcp.state as state; "
    f"state.stop_connections = lambda conns: time.sleep({STUCK_STOP_SECONDS}); "
)


def _start_server(tmp_path, bootstrap: str, *, launcher: str | None = None) -> subprocess.Popen[bytes]:
    """Start the server through *bootstrap*; a *launcher* script first runs and then execs the interpreter."""
    env = {**os.environ, "SERIAL_MCP_SPEC_ROOT": str(tmp_path / ".serial_mcp")}
    command = [sys.executable, "-X", "faulthandler", "-c", bootstrap]
    if launcher is not None:
        command = [sys.executable, "-c", launcher, *command]
    server = subprocess.Popen(  # noqa: S603 - fixed interpreter and test-owned bootstrap
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
    )
    assert server.stdin is not None
    assert server.stdout is not None
    server.stdin.write((json.dumps(_INITIALIZE) + "\n").encode())
    server.stdin.flush()
    assert json.loads(_read_response_line(server.stdout.fileno(), timeout=10))["id"] == 1
    return server


def _close(server: subprocess.Popen[bytes]) -> None:
    if server.poll() is None:
        server.kill()
        server.wait(timeout=5)
    for stream in (server.stdin, server.stdout, server.stderr):
        if stream is not None:
            stream.close()


@pytest.fixture
def stuck_stop_server(tmp_path) -> Iterator[subprocess.Popen[bytes]]:
    # SIGINT is reset in case a background launcher ignored it; the stop is stuck although no connection is open.
    server = _start_server(tmp_path, _RESET_SIGINT + _STUCK_STOP + _RUN_SERVER)
    try:
        yield server
    finally:
        _close(server)


def test_sigterm_ends_the_server_with_status_0_while_its_client_keeps_stdin_open(tmp_path):
    # SIGTERM borrows the runner's SIGINT handler, which exists only while SIGINT has Python's default handler.
    server = _start_server(tmp_path, _RESET_SIGINT + _RUN_SERVER)
    try:
        assert server.stderr is not None
        server.send_signal(signal.SIGTERM)
        try:
            status = server.wait(timeout=EXIT_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            server.send_signal(signal.SIGABRT)  # faulthandler writes every thread's stack to stderr
            server.wait(timeout=5)
            pytest.fail(
                f"the server was still running after SIGTERM; its stderr:\n{server.stderr.read().decode()}"
            )
        assert status == 0
        assert b"Traceback" not in server.stderr.read()
    finally:
        _close(server)


def test_an_inherited_ignored_sigterm_stays_ignored(tmp_path):
    # exec keeps the ignored disposition, as a launcher that started the server in the background would.
    launcher = "import os, signal, sys; signal.signal(signal.SIGTERM, signal.SIG_IGN); os.execv(sys.executable, sys.argv[1:])"
    server = _start_server(tmp_path, "import runpy; " + _RUN_SERVER, launcher=launcher)
    try:
        assert server.stdin is not None
        server.send_signal(signal.SIGTERM)
        with pytest.raises(subprocess.TimeoutExpired):
            server.wait(timeout=1)

        server.stdin.close()  # the client ending the session still stops the server
        assert server.wait(timeout=EXIT_WAIT_SECONDS) == 0
    finally:
        _close(server)


def test_sigterm_keeps_its_default_action_when_sigint_was_inherited_as_ignored(tmp_path):
    # With SIGINT ignored the runner installs no handler for SIGTERM to borrow, so SIGTERM must still end the server.
    launcher = "import os, signal, sys; signal.signal(signal.SIGINT, signal.SIG_IGN); os.execv(sys.executable, sys.argv[1:])"
    server = _start_server(tmp_path, "import runpy; " + _RUN_SERVER, launcher=launcher)
    try:
        server.send_signal(signal.SIGTERM)

        assert server.wait(timeout=EXIT_WAIT_SECONDS) == -signal.SIGTERM
    finally:
        _close(server)


def test_a_second_sigint_during_a_stuck_stop_exits_at_the_deadline_with_status_1(stuck_stop_server):
    server = stuck_stop_server
    assert server.stderr is not None
    started = time.monotonic()

    server.send_signal(signal.SIGINT)
    time.sleep(1)  # the first SIGINT has started the stuck stop by now
    assert server.poll() is None
    server.send_signal(signal.SIGINT)
    try:
        status = server.wait(timeout=EXIT_WAIT_SECONDS + 5)
    except subprocess.TimeoutExpired:
        server.send_signal(signal.SIGABRT)
        server.wait(timeout=5)
        pytest.fail(f"the server outlived the exit deadline; its stderr:\n{server.stderr.read().decode()}")
    elapsed = time.monotonic() - started

    stderr = server.stderr.read().decode(errors="replace")
    assert status == FORCED_EXIT_STATUS, stderr
    assert "Threads still running" in stderr
    assert elapsed < STUCK_STOP_SECONDS / 2

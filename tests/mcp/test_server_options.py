"""serial_mcp answers --help and --version itself, instead of waiting for an MCP client on standard input."""

from __future__ import annotations

import subprocess
import sys

import pytest

from serial_mcp_server import __version__
from serial_mcp_server.mcp.server import _answer_options

# Long enough for a cold interpreter start; a server that waits for a client never finishes.
OPTION_TIMEOUT_SECONDS = 20


def _run_server(tmp_path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run the server with *args*, keeping its standard input open as an MCP client would."""
    with subprocess.Popen(  # noqa: S603 - fixed interpreter and arguments
        [sys.executable, "-m", "serial_mcp_server", *args],
        cwd=tmp_path,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    ) as server:
        try:
            stdout, stderr = server.communicate(timeout=OPTION_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            server.kill()
            server.communicate()
            pytest.fail(f"serial_mcp {' '.join(args)} waited on standard input instead of answering")
        return subprocess.CompletedProcess(server.args, server.returncode, stdout, stderr)


def test_version_prints_the_version_and_exits(tmp_path):
    result = _run_server(tmp_path, "--version")

    assert result.returncode == 0
    assert result.stdout.strip() == f"serial_mcp {__version__}"


def test_help_describes_the_server_and_exits(tmp_path):
    result = _run_server(tmp_path, "--help")

    assert result.returncode == 0
    assert "usage: serial_mcp" in result.stdout
    assert "SERIAL_MCP_*" in result.stdout


def test_other_arguments_are_ignored_as_before():
    assert _answer_options(["--stdio", "extra"]) is None


def test_an_abbreviation_of_version_is_not_read_as_version():
    assert _answer_options(["--ver"]) is None

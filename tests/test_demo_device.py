"""The demo device ends a command line the way a terminal's Enter key does."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

DEMO_DIR = Path(__file__).resolve().parents[1] / "examples" / "demo-device"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, DEMO_DIR / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(params=["pty_server", "uart_server"])
def device_and_output(request):
    """A demo device from each server, not booted, and the list that collects every byte it sends."""
    sent: list[bytes] = []
    device = _load(request.param).DemoDevice(sent.append)
    return device, sent


def test_a_bare_carriage_return_ends_the_command(device_and_output):
    device, sent = device_and_output

    device.feed(b"ping\r")

    assert b"".join(sent) == b"pong\r\n> "


def test_a_line_feed_split_from_its_carriage_return_adds_no_empty_line(device_and_output):
    device, sent = device_and_output

    device.feed(b"ping\r")
    device.feed(b"\n")

    assert b"".join(sent) == b"pong\r\n> "


def test_a_line_feed_after_a_handled_carriage_return_does_not_swallow_the_next_command(device_and_output):
    device, sent = device_and_output

    device.feed(b"ping\r")
    device.feed(b"version\r\n")

    assert b"".join(sent) == b"pong\r\n> DemoDevice v1.0.0\r\n> "

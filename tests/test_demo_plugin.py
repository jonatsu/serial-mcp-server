"""The demo device's plugin answers each command with that command's reply."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pytest

PLUGIN_PATH = Path(__file__).resolve().parents[1] / "examples" / "demo-device" / "demo_device_plugin.py"
BOOT_OUTPUT = b"[BOOT] DemoDevice v1.0.0\r\n[BOOT] Ready.\r\n> "


def _load_plugin() -> ModuleType:
    spec = importlib.util.spec_from_file_location("demo_device_plugin", PLUGIN_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.anyio
async def test_a_command_gets_its_own_reply_when_boot_output_is_still_buffered(connected_entry, mock_serial):
    state, conn = connected_entry
    conn.buffer.write(BOOT_OUTPUT)  # the device booted before anything read its output

    def device_replies(data: bytes) -> int:
        if data == b"version\n":
            conn.buffer.write(b"DemoDevice v1.0.0\r\n> ")
        return len(data)

    mock_serial.write.side_effect = device_replies
    plugin = _load_plugin()

    result = await plugin.HANDLERS["demo.version"](state, {"connection_id": "s1"})

    assert result == {"ok": True, "version": "DemoDevice v1.0.0"}

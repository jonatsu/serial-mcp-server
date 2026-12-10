# Demo Device

A simulated serial device for trying out and testing the Serial MCP server. [Getting\
started](../../docs/getting-started.md) walks through a whole session with it. Same protocol, two ways to run it:

- **`pty_server.py`** — virtual serial port using a PTY pair. Local testing on Linux, no hardware needed, pure\
  stdlib.
- **`uart_server.py`** — real UART port. Designed for Raspberry Pi but works with any serial port. Requires pyserial.

Both run the same device, `DemoDevice` in `demo_device.py`, so a change to its commands or replies goes there.

Run every command on this page from the repository's root directory.

## Quick start (PTY — local)

```bash
python3 examples/demo-device/pty_server.py
```

Output:

```
DemoDevice pty ready.
Connect to: /dev/pts/10
  screen /dev/pts/10 115200
  or point the Serial MCP server at this path.
```

## Quick start (UART — Raspberry Pi)

Run the script with [uv](https://docs.astral.sh/uv/) from the repository's root. `uv run` provides pyserial, because\
the server depends on it.

```bash
# Default: /dev/serial0 at 115200 baud
uv run python examples/demo-device/uart_server.py

# Custom port and baud rate
uv run python examples/demo-device/uart_server.py --port /dev/ttyAMA0
uv run python examples/demo-device/uart_server.py --port /dev/ttyUSB0 --baud 9600
```

Connect from your dev machine using the USB-to-serial adapter port, such as `/dev/ttyUSB0`. Linux is the tested\
platform; Windows is unsupported.

## Test with the Serial MCP server

To drive the device from an agent, follow [Getting started](../../docs/getting-started.md#talk-to-the-device). To see\
the device's commands, ask the agent to send `help`, or read the [protocol spec](demo-device-spec.md).

## Protocol spec

See [demo-device-spec.md](demo-device-spec.md). Register it with the MCP server:

```
serial.spec.register  →  { "path": "examples/demo-device/demo-device-spec.md" }
```

The server accepts a spec only when the file lies inside the project directory, the directory that holds the data\
directory (`.serial_mcp/` by default). A relative path resolves against the server's working directory. The example\
path therefore works when the server runs from the root of this repository. In any other project, copy the spec into\
that project and register the copy.

## Plugin

See [demo_device_plugin.py](demo_device_plugin.py). Plugins are off by default, and the plugin file must lie inside the\
plugins directory, `.serial_mcp/plugins/` under the data root, which `SERIAL_MCP_SPEC_ROOT` moves. Copy it there:

```bash
mkdir -p .serial_mcp/plugins && cp examples/demo-device/demo_device_plugin.py .serial_mcp/plugins/
```

Allow the plugin by name when you start the server: `SERIAL_MCP_PLUGINS=demo_device_plugin`, the plugin's file name\
without `.py`. A plugin copied before the server starts and allowed this way loads at start. If you copy it while the\
server already runs with the plugin allowed, call `serial.plugin.load` with the path\
`.serial_mcp/plugins/demo_device_plugin.py`. The [tools reference](../../docs/reference/tools.md#serialpluginload) says\
how the server resolves a relative path. See [Enabling plugins](../../docs/how-to/use-plugins.md#enabling-plugins) and\
[Installing a plugin](../../docs/how-to/use-plugins.md#installing-a-plugin) for the rules.

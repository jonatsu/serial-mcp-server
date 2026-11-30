# Demo Device

A simulated serial device for trying out and testing the Serial MCP server. [Getting\
started](../../docs/getting-started.md) walks through a whole session with it. Same protocol, two ways to run it:

- **`pty_server.py`** — virtual serial port using a PTY pair. Local testing on Linux, no hardware needed, pure\
  stdlib.
- **`uart_server.py`** — real UART port. Designed for Raspberry Pi but works with any serial port. Requires pyserial.

## Quick start (PTY — local)

```bash
python3 pty_server.py
```

Output:

```
DemoDevice pty ready.
Connect to: /dev/pts/10
  screen /dev/pts/10 115200
  or point the Serial MCP server at this path.
```

## Quick start (UART — Raspberry Pi)

```bash
pip install pyserial

# Default: /dev/serial0 at 115200 baud
python3 uart_server.py

# Custom port and baud rate
python3 uart_server.py --port /dev/ttyAMA0
python3 uart_server.py --port /dev/ttyUSB0 --baud 9600
```

Connect from your dev machine using the USB-to-serial adapter port (e.g. `/dev/ttyUSB0` on Linux,\
`/dev/tty.usbserial-*` on macOS).

## Test with the Serial MCP server

```
serial.open  →  { "port": "/dev/pts/10" }
serial.write →  { "connection_id": "...", "data": "ping", "append_newline": true }
serial.readline → { "connection_id": "..." }
```

Type `help` to see all available commands.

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

See [demo_device_plugin.py](demo_device_plugin.py). Plugins are off by default. Start the server with\
`SERIAL_MCP_PLUGINS=all` or `SERIAL_MCP_PLUGINS=demo_device_plugin`, the plugin's file name without `.py`. The plugin\
file must lie inside the plugins directory, `.serial_mcp/plugins/` under the data root, which `SERIAL_MCP_SPEC_ROOT`\
moves. See [Enabling plugins](../../docs/how-to/use-plugins.md#enabling-plugins) and [Installing a\
plugin](../../docs/how-to/use-plugins.md#installing-a-plugin) for the rules. Copy the file there and load it:

```
serial.plugin.load  →  { "path": ".serial_mcp/plugins/demo_device_plugin.py" }
```

A relative `path` resolves against the server's working directory, so this one works when the server runs from the\
project root. A plugin allowed by `SERIAL_MCP_PLUGINS` also loads by itself when the server starts.

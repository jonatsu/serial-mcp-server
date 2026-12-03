# Serial MCP Server

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)\
![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)

serial-mcp-server lets an AI agent use serial ports: open a port, send commands, read the replies, toggle reset lines,\
and turn a working session into a script that runs again without the agent. It is a [Model Context\
Protocol](https://modelcontextprotocol.io/) (MCP) server, so it works with Claude Code, Claude Desktop, Cursor, VS\
Code, Gemini CLI, Codex, and other MCP clients.

## Is it for you?

Use it when you want an agent to work with a device over a serial port: bringing up a board, debugging firmware over\
its console, automating a test sequence, or exploring a device whose protocol you do not know yet. While the agent\
works, you can watch the same port, or type into it, from `minicom` or `screen`.

*"But can't the agent just run `screen` or a Python one-liner in a shell?"* It can send a line that way, but it loses\
the port between commands, and with it everything the device prints in between. This server keeps each connection open\
and buffers what the device sends, so output that arrives between commands waits for the next read. It also records the\
wire to a log, mirrors the port to your terminal, and can save the session as a script for CI.

Know the limits before you install it:

- **Linux is the only tested platform.** Windows is unsupported for now; the server may run there, but the terminal\
  mirror does not, and nothing is tested. Support is best effort.
- **Serial ports only.** Bluetooth LE, USB HID, and CAN devices need other servers.
- **One client per server, over stdio.** There is no network transport for sharing one server between several agents.
- **It does not make the device safe from the agent.** A write can reset a board, erase flash, or move an actuator.\
  Your MCP client's approval prompts are what control the agent's writes, so think before you choose "always allow".

## See it work

Ask the agent to talk to a device; here it is the simulated demo device from [Getting started](docs/getting-started.md):

> Open /dev/pts/10 at 115200 baud, send ping, and show me the reply.

The agent calls `serial.open`, then `serial.write` with `ping`, then `serial.read_until` for the prompt, and gets the\
device's reply as JSON:

```json
{
  "ok": true,
  "n_read": 8,
  "data": "pong\r\n> ",
  "format": "text",
  "encoding": "utf-8"
}
```

The same check, saved as a [script](docs/how-to/run-scripts.md), runs in CI with no agent, and its exit status says\
whether the device passed:

```bash
serial_mcp_script .serial_mcp/scripts/smoke.serial --port /dev/ttyUSB0 --var VERSION=1.0.0
```

<p align="center">
  <img src="docs/assets/scan.gif" alt="An agent session listing serial ports and connecting to one" width="600">
</p>

## Get started

You need Linux, Python 3.11 or newer, and an MCP client. Install the server from this repository:

```bash
pip install git+https://github.com/jonatsu/serial-mcp-server.git
```

This installs the `serial_mcp` server and the `serial_mcp_script` command. The `serial-mcp-server` package on PyPI is\
the upstream project, which lacks this fork's features, so install from this repository or from a wheel on its\
[releases page](https://github.com/jonatsu/serial-mcp-server/releases).

Register the server with your client. With Claude Code:

```bash
claude mcp add serial -- serial_mcp
```

Then ask the agent to list the serial ports. [Set up MCP clients](docs/how-to/set-up-clients.md) covers the other\
clients, settings, and running the server with `uvx` and no install.

## Where to go next

- [Getting started](docs/getting-started.md) walks through a first session with the demo device, no hardware needed.
- [Share a port with the agent](docs/how-to/share-a-port.md) shows how to watch or type into the port while the agent\
  holds it.
- [Run a serial script](docs/how-to/run-scripts.md) turns a session into a repeatable test.
- The [documentation index](docs/README.md) lists every guide and reference, including the tools, configuration, and\
  plugins.
- If something fails, the agent can read the tool-call trace with `serial.trace.tail`, and\
  `SERIAL_MCP_LOG_LEVEL=DEBUG` turns on the server's own log on standard error.
- Report bugs in the [issues](https://github.com/jonatsu/serial-mcp-server/issues), and vulnerabilities privately as\
  [SECURITY](SECURITY.md) describes.

This project is a fork of Enrico Santagati's [es617/serial-mcp-server](https://github.com/es617/serial-mcp-server),\
built on [pyserial](https://github.com/pyserial/pyserial). Its goals and scope are in [docs/goals.md](docs/goals.md),\
and known work is in the [roadmap](docs/roadmap.md).

[CONTRIBUTING](CONTRIBUTING.md) covers development and releases, and the [CHANGELOG](CHANGELOG.md) lists what changed\
in each release. Releases follow Semantic Versioning. The project is licensed under the MIT License; see\
[LICENSE](LICENSE).

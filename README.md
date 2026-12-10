# Serial MCP Server

![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)\
[![CI/CD](https://img.shields.io/github/actions/workflow/status/jonatsu/serial-mcp-server/cicd.yml?branch=main)](https://github.com/jonatsu/serial-mcp-server/actions/workflows/cicd.yml)\
[![Release](https://img.shields.io/github/v/release/jonatsu/serial-mcp-server)](https://github.com/jonatsu/serial-mcp-server/releases)

serial-mcp-server lets an AI agent use serial ports: open a port, send commands, read the replies, toggle reset lines,\
and turn a working session into a script that runs again without the agent. It is a [Model Context\
Protocol](https://modelcontextprotocol.io/) (MCP) server, so it works with Claude Code, Claude Desktop, Cursor, VS\
Code, Gemini CLI, Codex, and other MCP clients.

## Is it for you?

Use it when you want an agent to work with a device over a serial port: bringing up a board, debugging firmware over\
its console, automating a test sequence, or exploring a device whose protocol you do not know yet. The terminal mirror\
is off until you set `SERIAL_MCP_MIRROR`. Once it is on, you can watch the same port from `minicom` or `screen` while\
the agent works, and in `rw` mode you can type into it too. [Share a port with the agent](docs/how-to/share-a-port.md)\
shows how.

*"But can't the agent just run `screen` or a Python one-liner in a shell?"* It can send a line that way, but it loses\
the port between commands, and with it everything the device prints in between. This server keeps each connection open\
and buffers what the device sends, so output that arrives between commands waits for the next read. It also records the\
wire to a log, can mirror the port to your terminal, and can save the session as a script for CI.

This project is a fork of Enrico Santagati's [es617/serial-mcp-server](https://github.com/es617/serial-mcp-server),\
built on [pyserial](https://github.com/pyserial/pyserial). The fork adds write pacing, port logs, file sending, and a\
script runner.

Know the limits before you install it:

- **Linux is the only tested platform.** Windows is unsupported until CI tests it: the server may run there, but the\
  terminal mirror does not, and nothing is tested.
- **Serial ports only.** Bluetooth LE, USB HID, and CAN devices need other servers.
- **One client per server, over stdio.** There is no network transport for sharing one server between several agents.
- **It does not make the device safe from the agent.** A write can reset a board, erase flash, or move an actuator.\
  Your MCP client's approval prompts are what control the agent's writes, so think before you choose "always allow".

## See it work

Ask the agent to talk to a device. It lists the serial ports and connects to one, as this recording shows:

<p align="center">
  <img src="docs/assets/scan.gif" alt="An agent session listing serial ports and connecting to one" width="600">
</p>

Here the device is the simulated demo device from [Getting started](docs/getting-started.md):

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

The same check, saved as a [script](docs/how-to/run-scripts.md), runs in CI with no agent. Once the agent has closed\
the port, this command runs the script that [Getting started](docs/getting-started.md#turn-a-check-into-a-script)\
writes:

```bash
serial_mcp_script .serial_mcp/scripts/smoke.serial --port /dev/pts/10 --var VERSION=1.0.0
```

It exits with status 0 when the device passes. With `--var VERSION=2.0.0` the device output no longer matches, and the\
exit status is 1.

## Get started

You need Linux, Python 3.11 or newer, Git, and an MCP client. Install the current release from this repository with\
[uv](https://docs.astral.sh/uv/), [pipx](https://pipx.pypa.io/), or pip. Each way gives you the `serial_mcp` server\
and the `serial_mcp_script` command.

With uv or pipx, the commands get their own environment and land on your `PATH`, where the MCP client finds them:

```bash
uv tool install git+https://github.com/jonatsu/serial-mcp-server.git@v0.4.0
# or
pipx install git+https://github.com/jonatsu/serial-mcp-server.git@v0.4.0
```

If uv or pipx warns that its directory for commands is not on your `PATH`, run the command it suggests.

With pip, install into a virtual environment, because Debian, Ubuntu, and other distributions refuse a pip install into\
the system Python:

```bash
python3 -m venv ~/.venvs/serial-mcp
~/.venvs/serial-mcp/bin/pip install git+https://github.com/jonatsu/serial-mcp-server.git@v0.4.0
```

The commands are then in `~/.venvs/serial-mcp/bin/`. Put that directory on your `PATH`, or give the client the\
absolute path to `serial_mcp` in it, because a client's configuration file does not expand `~`. On Debian and Ubuntu,\
`python3 -m venv` needs the `python3-venv` package.

Without Git, download the wheel from the [releases page](https://github.com/jonatsu/serial-mcp-server/releases) and\
pass the file to `uv tool install`, `pipx install`, or `pip install`. Do not install from PyPI: its `serial-mcp-server`\
package is the upstream project, which lacks this fork's features.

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

## Project

- [Project goals](docs/goals.md) state the scope, and the [roadmap](docs/roadmap.md) lists known work.
- [CONTRIBUTING](CONTRIBUTING.md) covers development and releases.
- The [CHANGELOG](CHANGELOG.md) lists what changed in each release. Below 1.0 a minor release breaks something, so when\
  you upgrade across one, read its section, where each breaking change is marked "Breaking:". From 0.3, read the\
  [0.4.0 section](CHANGELOG.md#040---2026-12-11), and from 0.2 or earlier, the [0.3.0\
  section](CHANGELOG.md#030---2026-12-03) too.
- The project is licensed under the MIT License; see [LICENSE](LICENSE).

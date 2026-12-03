# Getting started

In this tutorial you connect an AI agent to a simulated serial device, let it talk to the device, teach it the device's\
protocol with a spec, give it shortcut tools with a plugin, and turn a check into a script that runs without the agent.\
It takes about 15 minutes and needs no hardware: the demo device runs on a pseudo-terminal on your machine.

The steps use [Claude Code](https://docs.anthropic.com/en/docs/claude-code/overview) as the MCP client. Any other\
client works the same way once the server is registered; [Set up MCP clients](how-to/set-up-clients.md) shows how.

## Before you start

You need Linux, Python 3.11 or newer, [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/), and Claude Code.\
The server is tested on Linux only; Windows is unsupported.

## Install the server and get the demo device

Clone the repository, which holds the demo device, and install the server from it:

```bash
git clone --branch v0.3.0 https://github.com/jonatsu/serial-mcp-server.git
cd serial-mcp-server
uv tool install .
```

`uv tool install` puts two commands on your `PATH`: `serial_mcp`, the MCP server, and `serial_mcp_script`, which runs\
scripts without an agent. If uv warns that its tool directory is not on your `PATH`, run the command it suggests.

Stay in the repository's root directory for the rest of the tutorial. The server keeps its files in a data directory,\
`.serial_mcp/`, which it finds there.

## Start the demo device

Open a second terminal in the repository's root and start the device:

```bash
python3 examples/demo-device/pty_server.py
```

It prints the path of its port:

```text
DemoDevice pty ready.
Connect to: /dev/pts/10
  screen /dev/pts/10 115200
  or point the Serial MCP server at this path.
```

Your number will differ. Keep this terminal open; the device runs until you press Ctrl-C.

## Prepare the data directory

Copy the demo device's spec and plugin to where the server looks for them, and create the script directory:

```bash
mkdir -p .serial_mcp/specs .serial_mcp/plugins .serial_mcp/scripts
cp examples/demo-device/demo-device-spec.md .serial_mcp/specs/
cp examples/demo-device/demo_device_plugin.py .serial_mcp/plugins/
```

## Register the server with Claude Code

Plugins run Python code on your machine, so they are off until you allow them. In your first terminal, register the\
server with the demo plugin allowed:

```bash
claude mcp add serial -e SERIAL_MCP_PLUGINS=demo_device_plugin -- serial_mcp
```

Check the registration. `serial` should show as connected:

```bash
claude mcp list
```

If it does not, see [If the client cannot start the\
server](how-to/set-up-clients.md#if-the-client-cannot-start-the-server). Then start Claude Code in the same terminal:

```bash
claude
```

## Talk to the device

Claude Code may ask you to approve each serial tool the first time the agent calls it. Ask the agent, with your own\
port path:

> Open /dev/pts/10 at 115200 baud, send ping, and show me the reply.

The agent calls `serial.open`, then `serial.write` with `ping`, then reads until the prompt. The device's reply comes\
back as JSON, which the agent reads:

```json
{
  "ok": true,
  "n_read": 8,
  "data": "pong\r\n> ",
  "format": "text",
  "encoding": "utf-8"
}
```

`pong` is the answer, `\r\n` ends the line, and `> ` is the device's prompt. The connection stays open, so the agent\
can keep working with it.

## Teach the agent the protocol

The agent found the device, but it does not know what commands it has. A spec tells it. Ask:

> Register the spec in .serial_mcp/specs/demo-device-spec.md and attach it to the connection. Which commands does the\
> device have?

The agent registers the spec with `serial.spec.register`, attaches it with `serial.spec.attach`, and answers from it:\
`help`, `version`, `status`, `config get`, and the rest. From now on it can look up a command before it sends one.

## Use the plugin's tools

The demo plugin loaded when the server started, so the agent also has tools such as `demo.status`. Ask:

> What is the device's status?

The agent calls `demo.status`, one tool instead of a write and a read, and gets:

```json
{
  "ok": true,
  "state": "idle",
  "temp": 42.5,
  "uptime": 2,
  "logs_enabled": false,
  "authenticated": false
}
```

## Turn a check into a script

Some checks you want to run the same way every time. Create `.serial_mcp/scripts/smoke.serial` with this content:

```text
# Smoke test: the device answers and runs the expected firmware
@prompt "> "
@timeout 5s
@fail_on "ERROR"
ping
@expect pong
version
@expect "DemoDevice v{{VERSION}}"
```

The first line is a comment. `@prompt "> "` makes each command wait for the device's prompt before the next one starts.\
`@timeout 5s` limits how long each wait lasts, and `@fail_on "ERROR"` fails the run if the device prints `ERROR`.\
`ping` and `version` are commands, sent as lines. Each `@expect` checks the reply to the command before it.\
`{{VERSION}}` is filled in with the value you give when you run the script. [Run a serial\
script](how-to/run-scripts.md) explains the rest.

Then ask:

> Run smoke.serial on the connection with VERSION set to 1.0.0.

The agent calls `serial.script.run`, and the result says `"state": "passed"`, with a record of every step.

## Run the script without the agent

Ask the agent to close the connection, because only one program should hold the port. Then open a third terminal in the\
repository's root and run the same script with your port path. The `echo` prints the exit status:

```bash
serial_mcp_script .serial_mcp/scripts/smoke.serial --port /dev/pts/10 --var VERSION=1.0.0; echo "exit status $?"
```

It prints `Run passed.`, the result file, and the port log, and exits with status 0. Run it again with\
`--var VERSION=2.0.0` and it fails with status 1, showing the device output that did not match. A CI job reads the same\
exit status.

## What you built

The agent opened a serial port, talked to a device, learned its protocol from a spec, used a plugin's tools, and ran a\
script that also runs without it. Next:

- [Share a port with the agent](how-to/share-a-port.md) to watch or type into the device from your own terminal while\
  the agent works.
- [Run a serial script](how-to/run-scripts.md) for writing scripts for a real device.
- [Use plugins](how-to/use-plugins.md) to write a plugin for your own device.
- [Concepts](explanation/concepts.md) for how the pieces fit together.

When you are done, stop the demo device with Ctrl-C. `claude mcp remove serial` unregisters the server, and\
`uv tool uninstall serial-mcp-server` removes it. Neither touches `.serial_mcp/`. It stays in the clone with the copied\
spec, plugin, and script, and the logs and results of your runs. Delete that directory to start the tutorial afresh.

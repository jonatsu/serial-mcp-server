# Share a port with the agent

Watch a device, or type into it, from your own terminal while the agent holds the port. The server's PTY mirror gives\
each connection a pseudo-terminal that `screen`, `minicom`, or a script can open, and it carries exactly the bytes the\
agent sees. The mirror is tested on Linux. It needs a Unix pseudo-terminal, so it is not available on Windows.

Do not open the device itself, such as `/dev/ttyUSB0`, in a second program while the server has it open. Both programs\
would read from the same port, and each would get only part of what the device sends.

## Choose a mode

The mirror mode is set once, when the server starts, and applies to every connection:

- `ro` lets you watch everything the device sends. What you type is ignored.
- `rw` also sends what you type to the device. Your input goes through the same writer as the agent's writes, so it\
  lands between them, never inside one. During a script run your input is not blocked, so it can change the run's\
  outcome.

## Turn on the mirror

Set `SERIAL_MCP_MIRROR` where your MCP client starts the server. With Claude Code:

```bash
claude mcp add serial -e SERIAL_MCP_MIRROR=rw -- serial_mcp
```

Other clients take it in the `env` block of their configuration, as [Set up MCP clients](set-up-clients.md) shows.\
Restart the client's server for a changed mode to take effect.

Each connection gets a numbered link, `/tmp/serial-mcp0` for the first, `/tmp/serial-mcp1` for the next, and so on. To\
put the links elsewhere, set `SERIAL_MCP_MIRROR_LINK` to another prefix. The server replaces only a stale link that a\
crashed server left behind. When anything else already has the name, the mirror runs without a link, `link` is `null`\
in the open result, and you open its `pty_path` instead. Give each server its own prefix when you run several.

## Open the mirror

Once the agent has opened the port, the `mirror` field of its `serial.open` result names the link. Ask the agent for\
it, then open it in a terminal with `minicom`:

```bash
minicom -w -b 115200 -D /tmp/serial-mcp0
```

Or open it with `screen`:

```bash
screen /tmp/serial-mcp0 115200
```

The baud rate does not matter to the mirror, because a pseudo-terminal has no line speed; the server talks to the\
device at the connection's own rate. In `minicom`, `-w` turns on line wrapping, which long lines need.

To check the setup, type a harmless command. Against the [demo device](../../examples/demo-device/README.md), typing\
`ping` in an `rw` mirror reaches the device, and both your terminal and the agent's next `serial.read` receive the same\
bytes: `pong`, a carriage return and line feed, and the prompt `> `.

## Fix the display

The mirror passes every byte through unchanged, carriage returns, line feeds, and escape sequences included. Your\
terminal program decides how they look, so display problems are fixed in the terminal or on the device. The keystrokes\
in this table are `minicom`'s, and other terminal programs have their own settings:

| What you see | Why | What to do |
| -- | -- | -- |
| A long command line overwrites its own row | One known cause: the device's shell wraps at its own idea of the width, with a carriage return and no line feed, and the terminal does not wrap | Turn on wrapping (`minicom -w`, or Ctrl-A W in `minicom`). On a Linux device, also run `stty cols C rows R` there with your window's size, which `tput cols` and `tput lines` print on your machine. |
| Lines start further right each time, like a staircase | The device ends lines with a line feed only | Have the terminal add carriage returns (Ctrl-A U in `minicom`). |
| Every line is followed by a blank line | The device ends lines with a carriage return and line feed, and the terminal adds another line feed | Turn off the terminal's added line feeds (Ctrl-A A in `minicom`). |
| What you type does not appear | The device does not echo, or the mirror is `ro` | Turn on local echo (Ctrl-A E in `minicom`), or restart the server with `rw`. |

If long lines still overwrite the row after these fixes, collect the evidence that [the mirror\
investigation](../investigations/mirror-long-line-overwrite.md) lists. It records a report whose cause is still\
unconfirmed: a reboot of the device cleared it, not a change to wrapping.

## When the mirror stops

If your terminal stops reading for long enough, or the pseudo-terminal fails, the server gives up on the mirror rather\
than slow down the device or the agent. Your terminal is disconnected and the link removed, while the agent's reads,\
scripts, and the port log carry on. `serial.connection_status` shows the mirror's `state` as `failed`, with a\
`failure_reason`, and counts the output your terminal missed.

Caution: reopening the connection can toggle DTR or RTS, which resets some devices. To get a mirror back, stop any\
running script, then have the agent close and reopen the connection.

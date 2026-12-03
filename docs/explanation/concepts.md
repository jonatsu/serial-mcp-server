# Concepts

How the server works and why it works that way, for someone deciding how to use it: how an agent drives a port, who\
else may use the port, what the server enforces, how specs and plugins carry device knowledge, and how the mirror, the\
port log, scripts, and the trace fit around an open connection. The [tools reference](../reference/tools.md) and the\
[configuration reference](../reference/configuration.md) hold the exact arguments, defaults, and limits.

## An agent drives a port through stateful tools

The server is an MCP server: an MCP client, such as Claude Code, starts it as a child process and talks to it over\
stdin and stdout. The client offers the server's tools, such as `serial.open`, `serial.write`, and `serial.readline`,\
to its AI agent. The agent calls them, gets structured JSON back, and decides what to do next.

```mermaid
flowchart LR
    agent[AI agent in an MCP client] -- "tool calls over stdio" --> server[serial-mcp-server]
    server -- "JSON results" --> agent
    server -- "pyserial" --> device[Serial device]
    device --> server
```

The server is stateful. A connection opened by `serial.open` stays open across tool calls until `serial.close` or the\
end of the session, so the agent does not reopen the port for each step, and received bytes wait in the connection's\
buffer until a tool reads them. One server serves one client.

## Inside an open connection, receiving never waits for sending

Every open connection runs a reader thread and a writer thread. The reader moves received bytes from the port into a\
buffer, and every read tool takes its bytes from that buffer. Every write, from a tool, a script, or the mirror, goes\
through the writer, which runs one job at a time in the order the jobs arrive. A slow, paced write therefore never\
delays receiving, and two writers never interleave their bytes inside one job.

```mermaid
flowchart LR
    port[Serial port] --> reader[Reader thread]
    reader --> buffer[Buffer]
    buffer --> tools[Read tools]
    reader --> mirror[PTY mirror]
    reader --> log[Port log]
    reader --> matcher[Script output matcher]
    writes[Write tools, scripts, mirror input] --> writer[Writer thread]
    writer --> port
    writer --> log
```

The buffer, the mirror, and the port log are all bounded, so a device that talks faster than anything reads cannot\
exhaust the host's memory. What happens at each bound is in the [fixed\
limits](../reference/configuration.md#fixed-limits).

## The mirror is how a person shares the port

A serial port usually has one owner at a time. A second program that opens the same device competes with the server\
for the received bytes, so each sees only part of the stream. The server therefore locks the port when it opens it,\
unless the agent passes `exclusive: false` to `serial.open`. The lock is advisory, so it stops only programs that\
check it. To work beside the agent, a person uses the PTY mirror instead.

The mirror gives each connection a pseudo-terminal, a virtual serial port that a terminal program such as `screen` or\
`minicom` can open, at a stable symlink such as `/tmp/serial-mcp0`. The reader copies every received byte to it, so the\
person sees exactly what the agent sees. The `SERIAL_MCP_MIRROR` variable picks the mode for every connection:

| Mode | What the person can do |
| -- | -- |
| `off` | Nothing; there is no mirror. This is the default. |
| `ro` | Watch everything the device sends. |
| `rw` | Watch, and type into the device; the typed bytes go through the writer like any other write. |

The mirror passes bytes through unchanged, carriage returns, line feeds, and escape sequences included. The terminal\
program owns line wrapping, local echo, and how it shows line endings, so a display problem is usually a terminal\
setting. The mirror needs a Unix pseudo-terminal: it works on Linux, where it is tested, and on Windows the server logs\
a warning and runs without it.

When the person's terminal stops reading, mirror output queues up to a fixed limit. Past it, the mirror fails rather\
than slowing the device or the agent: the terminal is disconnected and the symlink removed, while reads, scripts, and\
the port log go on. `serial.connection_status` reports the mirror's `state`, why it failed, and how many bytes the\
terminal missed. Closing and reopening the connection starts a new mirror; reopening can toggle DTR or RTS and so reset\
the device.

## The server treats the agent as untrusted

The agent can do only what the tools allow, and the server enforces each limit itself, whatever the agent asks for:

- Plugins run arbitrary Python with the server's privileges, so they are off until `SERIAL_MCP_PLUGINS` enables them,\
  and the agent can load only plugins the policy allows, from `plugins/` in the data directory. The data directory is\
  where the server keeps its specs, plugins, scripts, files, logs, and traces, `.serial_mcp/` by default;\
  [the configuration reference](../reference/configuration.md#the-data-directory) says how the server finds it.
- File access is confined, with one exception. Script files load only from the scripts directory, and\
  `serial.send_file` reads only from the files directory. Both are subdirectories of the data directory by default. The\
  exception is specs: the agent can register and read a spec from anywhere in the project directory, the parent of the\
  data directory, as [the roadmap](../roadmap.md#spec-registration-reads-any-project-file) records. Logs and result\
  files are created owner-only.
- Every tool call is recorded in the trace, so you can see afterwards what the agent did.

The server does not make the device safe from the agent. A write can reset a board, erase flash, or move an actuator,\
and the server cannot know which bytes do that. Your MCP client's approval prompts are the control over what the agent\
may send; "always allow" lets it repeat a tool without asking again.

## Specs carry knowledge, plugins carry shortcuts

A protocol spec is a Markdown file with a small YAML header that describes a device's protocol: its connection\
settings, message format, commands, and multi-step flows. The agent reads it and reasons about it. Without a spec, the\
agent can still open the port and exchange bytes, but it has to explore to learn what the device expects. With one, it\
knows which commands to send and what the replies mean. The agent can write a spec from a datasheet, from your\
description, or from what it discovers, and later sessions start from it. Specs are freeform, so they can grow with the\
protocol, and they double as protocol documentation in your repository.

A plugin is a Python module that adds device-specific tools, such as the demo device's `demo.status`, so the agent\
calls one tool instead of composing writes and reads. The agent can draft a plugin from a spec with\
`serial.plugin.template`, and you review it before enabling it.

|  | Spec | Plugin |
| -- | -- | -- |
| What it is | Documentation, in Markdown | Code, a Python module |
| What it gives the agent | Knowledge of what the device can do | Tools that do it in one call |
| Needed? | No; raw tools still work | No; raw tools still work |
| Scope | Attached to one connection with `serial.spec.attach` | Global, for every connection |

## The port log records the wire

The port log is a per-connection recording of the bytes the port sends and receives, with their timing. It answers\
"what was actually on the wire", which the trace cannot: the trace records what the agent asked for. It is off by\
default; `SERIAL_MCP_LOG` turns it on for every connection, and the agent can turn it on for one with `log` on\
`serial.open` or with `serial.log.start`.

The reader records each received chunk before it reaches the buffer, whether or not anything reads it, and the writer\
records each segment after the port accepts it, so a paced write appears with its real timing. One disk thread writes\
the files, so a slow disk never blocks the port. When data arrives faster than the disk takes it, the log drops whole\
entries past a bound and counts them rather than stall the port. A log is complete only when `serial.log.status`\
reports no dropped entries and no admission error.

## Scripts make a session repeatable

A serial script is a plain-text file of lines to send and output to expect, with directives for timing, prompts, and\
failure patterns. It turns a session an agent ran by hand into something anyone can run again: through\
`serial.script.run`, or with no agent at all through the `serial_mcp_script` command, for example in CI. Both share one\
engine and write result files of the same structure.

While a script runs, it owns its connection's writes and control lines. The server rejects the agent's writes,\
configuration changes, flushes, DTR and RTS tools, and log start and stop on that connection with `script_running`, so\
the agent cannot interleave bytes with the script. Reads, status, and log marks still work, and `serial.close` cancels\
the run first. Input typed through a `rw` mirror is not blocked, so a person can still reach the device during a run.

Each pattern search has a time limit, so a regular expression that backtracks without end ends its run instead of\
freezing the server. The [script reference](../reference/scripts.md) covers the language, its limits, and the command.

## The trace records every tool call

The trace is a JSON Lines file, `traces/trace.jsonl` in the data directory, with a start and an end event for each tool\
call, and an in-memory ring of recent events that the agent reads with `serial.trace.tail`. It is on by default. Write\
payloads and script sources are left out unless `SERIAL_MCP_TRACE_PAYLOADS` turns them on, because they can hold device\
input and credentials.

## How an agent picks its approach

The tool descriptions guide an agent through the same flow each time it opens a port: it looks for a spec that matches\
the device and attaches it, then looks for a plugin. With a plugin, it uses the plugin's tools. With a spec and no\
plugin, it follows the spec with the raw tools, and can offer to write a plugin. With neither, it asks you or explores\
with the raw tools.

```mermaid
flowchart TD
    open[Open the port] --> speclist{Matching spec?}
    speclist -- yes --> attach[Attach the spec] --> pluginlist
    speclist -- no --> pluginlist{Matching plugin?}
    pluginlist -- yes --> use[Use the plugin's tools]
    pluginlist -- "no, but a spec" --> follow[Follow the spec with raw tools, or draft a plugin]
    pluginlist -- "no spec, no plugin" --> explore[Ask the user, or explore with raw tools]
```

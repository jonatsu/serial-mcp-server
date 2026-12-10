# Run a serial script

Use a script when a device session should run the same way every time: a smoke test after flashing, a boot check in CI,\
or a sequence an agent worked out that you want to keep. A script is a text file of lines to send and output to expect.\
It runs from an agent through `serial.script.run`, or with no agent through the `serial_mcp_script` command. Both use\
the same engine and write the same result file.

Scripts have limits that matter before you rely on one. There is no cleanup step after a failure, and there are no\
conditionals or loops. A run deadline cannot interrupt a write already blocked in the operating system.\
[Limitations](../reference/scripts.md#limitations) lists them all.

Before you start, [install the server](../../README.md#get-started), which also installs `serial_mcp_script`. To run\
from an agent, the agent needs an open connection to the device. To run with `serial_mcp_script`, nothing else may hold\
the port: close it in the MCP server and in any terminal first.

## Write the script

This script checks that a device answers and runs the expected firmware. It is written for the [demo\
device](../../examples/demo-device/README.md), which answers each command and then prints the prompt `> `:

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

The first comment line becomes the script's description. `@prompt` makes each command wait for the device's prompt, so\
the next command starts only when the device is ready. `@timeout` sets how long each wait lasts, and `@fail_on` fails\
the run at once if the device prints `ERROR`. A line that is not a directive or a comment, such as `ping`, is a\
command: it is sent with the connection's newline. `{{VERSION}}` is a variable that you set when you run the script.

The prompt wait keeps the command's reply, so the `@expect` after a command checks that reply. The reply is dropped\
when the script sends the next command, so an `@expect` cannot match an earlier command's output.

If the device echoes commands, as a Linux shell or U-Boot does, an `@expect` right after a command can match the echo\
instead of the reply. Add `@echo on` near the top, and each command's echo is consumed before its reply is checked.

Save the script in the scripts directory, `.serial_mcp/scripts/` by default, so the agent can run it by name. The\
[script reference](../reference/scripts.md) lists every directive.

## Have the agent write the script

When the agent has just worked out a sequence on the device, ask it to keep that sequence as a script, for example:\
"Turn the checks you just ran into a script, save it as smoke.serial in the scripts directory, and run it." The agent\
reads the script language from `serial.script.template`, and checks `serial.script.list` for a script you already keep.\
The server has no tool that writes files, so the agent saves the script with its client's own file tool, as Claude\
Code's agent does.

If the client gives the agent no file tool, the agent can still pass the script's text to `serial.script.run` as\
`source` and run it once. Save that text in `.serial_mcp/scripts/` yourself, so the agent and `serial_mcp_script` can\
run it again.

Read the script before you keep it. Check that every line it sends is one you want sent on every run, and that each\
`@expect` checks the reply you care about. [Write the script](#write-the-script) explains each line of an example.

## Run it from an agent

Ask the agent, for example: "Run smoke.serial on the open connection with VERSION set to 1.0.0." The agent calls\
`serial.script.run`:

```json
{
  "connection_id": "s1a2b3c4",
  "path": "smoke.serial",
  "vars": {
    "VERSION": "1.0.0"
  },
  "wait_ms": 10000
}
```

With `wait_ms`, the call waits up to that many milliseconds and returns the full result if the run finishes in time.\
Otherwise it returns a `run_id` at once, and the agent follows the run with `serial.script.status` or stops it with\
`serial.script.cancel`. While the script runs, it owns the connection: the agent's writes and control-line changes on\
it are refused with `script_running`, and reads still work.

Each run starts a port log when the connection has none, unless you pass `log: false`, and writes a result file to the\
log directory, `.serial_mcp/logs/` by default. The server never deletes either, so clean that directory yourself.

## Run it without an agent

Run the same file with `serial_mcp_script`, for example in a CI job, and read the outcome from its exit status. The\
command takes the script's path, not its name in the scripts directory, so run this from the project's root:

```bash
serial_mcp_script .serial_mcp/scripts/smoke.serial --port /dev/ttyUSB0 --var VERSION=1.0.0 \
  --log-dir logs --result results/smoke.json
```

The exit status is 0 when the script passed, 1 when it failed, 2 when it errored, and 130 when you interrupted it. The\
[script reference](../reference/scripts.md#exit-status) lists every case behind each status.

The command prints its progress and a summary to standard error. Against the demo device with `VERSION=2.0.0`, the\
version check fails and the summary shows what the device actually sent:

```text
line 8: @expect "DemoDevice v{{VERSION}}"
Run failed (timeout).
Stopped at line 8: @expect "DemoDevice v{{VERSION}}"
Device output before it stopped:
DemoDevice v1.0.0

Result: results/smoke.json
Log: logs/serial-mcp-log-20261130-2004-1.txt
```

The command opens the port at 8 data bits, no parity, and one stop bit, with UTF-8 text and the newline `\r\n`; only\
the baud rate can be changed, with `--baud`. `--result` must name a file that does not exist yet, so one run never\
overwrites another. [Running from the command line](../reference/scripts.md#running-from-the-command-line) lists every\
option.

## Find out why a run failed

Start from the failing line and the device output before it, which the summary and the result's `failure` field both\
show. The port log holds every byte sent and received, with timing.

| What you see | Why | What to do |
| -- | -- | -- |
| An `@expect` for the prompt times out right after a command | The prompt wait already removed that prompt | Leave the prompt to `@prompt`, or turn prompt waits off with `@prompt --off` and expect the prompt yourself |
| An `@expect` passes too early | It matched the command's echo | Add `@echo on`, or expect text the echo cannot contain |
| Every command times out with `@echo on` | The device does not echo input exactly | Turn `@echo` off |
| The run ends `errored` with `regex_timeout` | A pattern backtracks without end | Rewrite it without nested or overlapping quantifiers |
| Exit status `2` and nothing was sent | A syntax error, a busy or missing port, a port your user may not open, or an existing `--result` file | Read the message; it names every syntax error with its line. If it contains `Permission denied`, see [If the port will not open](set-up-clients.md#if-the-port-will-not-open) |
| The agent's tools return `script_running` | A run owns the connection | Wait for it, or cancel it with `serial.script.cancel` |

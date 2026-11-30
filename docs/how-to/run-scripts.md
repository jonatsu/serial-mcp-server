# Run a serial script

Use a script when a device session should run the same way every time: a smoke test after flashing, a boot check in CI,\
or a sequence an agent worked out that you want to keep. A script is a text file of lines to send and output to expect.\
It runs from an agent through `serial.script.run`, or with no agent through the `serial_mcp_script` command. Both use\
the same engine and write the same result file.

Before you start, have the server installed. To run from an agent, the agent needs an open connection to the device. To\
run with `serial_mcp_script`, nothing else may hold the port: close it in the MCP server and in any terminal first.

## Write the script

This script checks that a device answers and runs the expected firmware. It is written for the [demo\
device](../../examples/demo-device/README.md), which answers each command and then prints the prompt `> `:

```text
# Smoke test: the device answers and runs the expected firmware
@prompt --off
@timeout 5s
@fail_on "ERROR"
@sendline ping
@expect pong
@expect "> "
@sendline version
@expect "DemoDevice v{{VERSION}}"
@expect "> "
```

The first comment line becomes the script's description. `@timeout` sets how long each `@expect` waits, and `@fail_on`\
fails the run at once if the device prints `ERROR`. `@sendline` sends a command with the connection's newline. Each\
command is followed by an `@expect` for its reply and an `@expect` for the prompt, so the next command starts only when\
the device is ready. `{{VERSION}}` is a variable that you set when you run the script.

**Check output with prompt waits off.** `@prompt` makes every command wait for the prompt, and that wait consumes\
everything before the prompt, the reply included. A following `@expect` for the reply then has nothing left to match\
and times out. The `@prompt --off` line and the explicit `@expect "> "` lines avoid that. Use `@prompt` only for\
commands whose output you do not check.

If the device echoes commands, an `@expect` right after a command can match the echo instead of the reply. Expect text\
that the echo cannot contain, such as `pong` after `ping`.

Save the script in the scripts directory, `.serial_mcp/scripts/` by default, so the agent can run it by name. The\
[script reference](../reference/scripts.md) lists every directive.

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

Run the same file with `serial_mcp_script`, for example in a CI job, and read the outcome from its exit status:

```bash
serial_mcp_script smoke.serial --port /dev/ttyUSB0 --var VERSION=1.0.0 \
  --log-dir logs --result results/smoke.json
```

| Exit status | Meaning |
| -- | -- |
| `0` | The script passed. |
| `1` | The script failed: an `@expect` timed out, a `@fail_on` pattern matched, or the run took too long. |
| `2` | The run errored or was cancelled, or the script, the arguments, or the port were unusable. |
| `130` | You interrupted it with Ctrl-C. |

The command prints its progress and a summary to standard error. Against the demo device with `VERSION=2.0.0`, the\
version check fails and the summary shows what the device actually sent:

```text
line 9: @expect "DemoDevice v{{VERSION}}"
Run failed (timeout).
Stopped at line 9: @expect "DemoDevice v{{VERSION}}"
Device output before it stopped:
DemoDevice v1.0.0
>
Result: results/fail.json
Log: logs/serial-mcp-log-30112026-2004-1.txt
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
| An `@expect` times out right after a command, but the port log shows the reply | A prompt wait consumed the reply | Turn prompt waits off with `@prompt --off`, and expect the prompt yourself |
| An `@expect` passes too early | It matched the command's echo | Expect text the echo cannot contain |
| The run ends `errored` with `regex_timeout` | A pattern backtracks without end | Rewrite it without nested or overlapping quantifiers |
| Exit status `2` and nothing was sent | A syntax error, a busy or missing port, or an existing `--result` file | Read the message; it names every syntax error with its line |
| The agent's tools return `script_running` | A run owns the connection | Wait for it, or cancel it with `serial.script.cancel` |

Scripts have limits that matter before you rely on one: there is no cleanup step after a failure, no conditionals or\
loops, and a run deadline that cannot interrupt a write already blocked in the operating system.\
[Limitations](../reference/scripts.md#limitations) lists them all.

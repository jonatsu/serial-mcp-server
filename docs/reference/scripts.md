# Serial Script Reference

A serial script is UTF-8 text containing device input and output checks. The parser validates the whole script before\
execution. Any syntax error prevents every step from reaching the port.

## Lines

The parser removes each line ending (`\n` or `\r\n`) before classifying a line.

| Line form | Meaning |
| -- | -- |
| Blank or whitespace-only | Ignored. |
| `# text`, with optional leading whitespace | Comment. The first nonempty comment line describes the script. |
| `@@text` at column zero | A bare line whose sent content starts with `@`. |
| `@name args` at column zero | A directive. Most arguments use Portable Operating System Interface (POSIX) shell quoting; see the rest-of-line rules below. |
| Anything else | A bare line. Its whitespace is preserved, and variables are substituted. The runner appends the configured newline and waits for an enabled prompt. |

Only `@` in column zero begins a directive. A line with leading whitespace before `@` is sent as a bare line. A `#`\
after optional leading whitespace begins a comment. Use `@sendline # text` to send text starting with `#`.

## Directives

| Directive | Syntax | Effect |
| -- | -- | -- |
| `@send` | `@send TEXT` | Send the remaining text without a newline. Decode `\r`, `\n`, `\t`, `\xHH`, and `\\`. |
| `@sendline` | `@sendline [TEXT]` | Send the remaining text, append the configured newline, and wait for an enabled prompt. Without text, send only the newline, which wakes most prompts. |
| `@sendhex` | `@sendhex HEX` | Send raw bytes decoded from hexadecimal digits. Spaces are allowed. |
| `@expect` | `@expect REGEX [--timeout D]` | Wait for a regular expression after the cursor. Consume through the match; `--timeout` overrides this step's timeout. |
| `@prompt` | `@prompt REGEX` or `@prompt --off` | Set the prompt waited for after bare lines and `@sendline`, or disable prompt waits. The wait removes the prompt and keeps the command's output for `@expect`. Prompt waiting starts disabled. |
| `@echo` | `@echo on` or `@echo off` | For a device that echoes input: after each bare line and `@sendline`, wait for the echo of the sent text and consume it before any other wait. It starts off. |
| `@fail_on` | `@fail_on REGEX` or `@fail_on --clear` | Add a failure pattern; several can stay active. Clear all active patterns with `--clear`. |
| `@timeout` | `@timeout D` | Set the default timeout for expects and prompt waits. It starts at `10s`. |
| `@sleep` | `@sleep D` | Wait for a duration while checking active failure patterns. |
| `@discard` | `@discard` | Discard the output that the run has not yet consumed. |
| `@dtr` | `@dtr on` or `@dtr off` | Set the data terminal ready (DTR) control line. |
| `@rts` | `@rts on` or `@rts off` | Set the request to send (RTS) control line. |
| `@pulse` | `@pulse dtr D` or `@pulse rts D` | Set the selected control line low for a duration, then high. |
| `@pacing` | `@pacing off`, `@pacing char D`, or `@pacing chunk N D` | Override pacing on later writes. Otherwise, connection pacing applies. |
| `@newline` | `@newline TEXT` | Set the newline appended to later bare lines and `@sendline`. Initially, it uses the connection's newline. |
| `@mark` | `@mark LABEL` | Write the remaining text as a port-log mark and record it in the result. |
| `@send_file` | `@send_file PATH` | Send a confined regular file from [`SERIAL_MCP_FILES_DIR`](configuration.md#environment-variables) with current pacing. |

`@send`, `@sendline`, `@sendhex`, `@newline`, and `@mark` take the rest of their line as one argument, and the parser\
strips leading and trailing whitespace from it. In all of them but `@sendhex`, when the whole text is wrapped in a pair\
of matching quotes, `"…"` or `'…'`, and that quote character appears nowhere else in it, the parser removes the pair,\
so `@sendline "help"` sends `help` and `@send " "` sends one space. Any other quotes are sent as written:\
`@sendline echo "hi"` sends the quotes. To send text that starts and ends with the same quote, write it as an escape,\
such as `@sendline \x22help\x22`. Other directives use POSIX shell-style argument quoting, where quotes group words.\
The parser substitutes variables after splitting, so spaces and quotes in values stay inside one argument.

Changed in 0.3.0: the parser removes wrapping quotes from `@send`, `@sendline`, `@newline`, and `@mark`. See the\
[0.3.0 changelog](../../CHANGELOG.md#030---2026-12-03).

The text directives `@send`, `@sendline`, and `@newline` decode escapes before variable substitution. Backslashes in\
variable values therefore stay literal. An escape other than `\r`, `\n`, `\t`, `\xHH`, and `\\` is a parse error.\
`@sendhex` sends raw bytes. Text writes use the connection's encoding. In those directives, `\xHH` is a Unicode code\
point encoded with that setting.

`@send_file` paths must resolve to regular files inside the configured files directory. Directories, other file types,\
paths outside that directory, and files larger than 1 MiB are refused. Quote paths that contain spaces, as in\
`@send_file "images/boot image.bin"`.

## Durations and pacing

A duration is a number followed by `ms`, `s`, or `m`, such as `250ms`, `10s`, or `1.5m`. A bare number is an error\
because its unit is ambiguous.

Pacing delays must be whole numbers of milliseconds from 1 to 1000. The chunk size `N` must be a positive whole number.

`@pacing`, `@newline`, `@timeout`, `@prompt`, and `@fail_on` affect the current run only. They do not change the\
connection's configuration.

## Variables

Write variables as `{{NAME}}`. A name starts with a letter or underscore, followed by letters, digits, or underscores.\
An undefined variable is a parse error with its source line. The parser leaves `${...}` unchanged for shells and\
bootloaders that use that form.

Inside a regular expression, variable values are escaped so they match literal text rather than regular-expression\
syntax. For example, `@expect {{VERSION}}` with `VERSION=U-Boot 2026.10` matches that text literally. Patterns use the\
syntax of the [`regex`](https://pypi.org/project/regex/) package, which accepts Python `re` syntax and adds features\
such as Unicode property classes (`\p{N}`). Inline flags, such as `(?i)`, work.

Each step retains its original source line before substitution. With `SERVER_IP=192.0.2.1`, a step's `text` in the [run\
result](#run-result) stays `{{SERVER_IP}}`, and the result's `variables` list holds the name `SERVER_IP`, never the\
value. Values still appear elsewhere: device output is recorded as received, so echoes can expose values in output and\
port logs; the `tx` entries of the port log hold every byte sent, including substituted values; and a variable used in\
an `@mark` label is stored in the result's `marks` and in the port log.

## Matching device output

A matcher stores decoded output that arrives after a run subscribes to the reader. It decodes bytes incrementally with\
the connection's encoding and replaces invalid sequences.

A cursor marks the start of unconsumed text. `@expect` searches after the cursor, then moves it through the match. One\
occurrence cannot satisfy two waits.

A prompt wait removes only the prompt. The command's output before the prompt stays unconsumed, so an `@expect` after\
the command still finds it, as in `@prompt "> "`, `ping`, `@expect pong`. That output stays until the script sends its\
next input, with a bare line or any `@send` directive, and is then dropped, so an `@expect` after a later command\
cannot match an earlier command's output.

Changed in 0.3.0: a prompt wait keeps the command's output; before, it consumed the output with the prompt. See the\
[0.3.0 changelog](../../CHANGELOG.md#030---2026-12-03).

Fail patterns search new output whenever the runner wakes. They also include the 256 characters before the latest\
output, so a pattern split across chunks still matches. Every search has a time limit (see\
[Timeouts and cancelling](#timeouts-and-cancelling)).

The matcher holds at most 1,048,576 characters of unconsumed decoded text. It drops older text beyond that limit. The\
result records `window_overflow` and the exact drop count.

A pattern that can match the empty string, such as `@expect "x*"`, matches immediately at the cursor and consumes\
nothing. Anchor expects on output the echo cannot produce, or require at least one character.

Devices often echo input. For example, `@expect DONE` after the bare command `echo DONE` matches the echo even when the\
command fails. With `@echo on`, the runner consumes the echo of each bare line and `@sendline` text before the prompt\
wait, so an `@expect` sees only what came after it. The echo must contain the sent text exactly, newline aside. The\
wait uses the current `@timeout`, and the run fails with the reason `timeout` when the echo does not arrive. Leave\
`@echo` off for a device that does not echo, or that changes the line as it echoes it, as a shell does when it wraps a\
line longer than its terminal width. Anchor `@expect` on output the echo cannot contain instead.

## Parse errors

The parser returns every syntax error together, with its source line. Unknown directives, malformed arguments, invalid\
regular expressions, undefined variables, unitless durations, rejected `@send_file` paths, and text to send that the\
connection's encoding cannot encode produce errors. Fix them before starting a run.

## How a run ends

A run ends in one of four states. Every state but `passed` comes with a reason, and `serial_mcp_script` turns the state\
into its exit status.

| State | Reason | When | Exit status |
| -- | -- | -- | -- |
| `passed` |  | Every step completed. | `0` |
| `failed` | `timeout` | An `@expect` or prompt wait ran out of time. | `1` |
| `failed` | `fail_pattern` | An active `@fail_on` pattern matched. | `1` |
| `failed` | `max_duration` | The run passed [`SERIAL_MCP_SCRIPT_MAX_SECONDS`](configuration.md#environment-variables). | `1` |
| `errored` | `regex_timeout` | A pattern search passed its time limit. | `2` |
| `errored` | `end_of_stream` | The port stopped delivering data, for example because the device was unplugged. | `2` |
| `errored` | `serial_error` | A write was not fully accepted, a serial call failed, or text could not be encoded. A run that otherwise passed also ends this way when the port log cannot record its end, or the run cannot detach from the connection. | `2` |
| `errored` | `file_error` | The `@send_file` file was missing, unreadable, or a directory when its step ran, or the result file could not be written, whatever the run's outcome before. A run that otherwise passed also ends this way when the paths of its port logs cannot be read. | `2` |
| `cancelled` | `cancelled` | [`serial.script.cancel`](tools.md#serialscriptcancel), [`serial.close`](tools.md#serialclose), Ctrl-C, or SIGTERM stopped the run. | `130` after Ctrl-C, `143` after SIGTERM, else `2` |
| `cancelled` | `writer_closed` | The connection's writer closed under the run. | `2` |

## Run result

A run's outcome is a JSON object called the result. The MCP tools return it as the `result` key once the run ends, and\
every run also writes it to a result file. This result comes from a script whose `@expect` timed out:

```text
# Boot check
version
@expect "U-Boot 2026"
```

```json
{
  "schema_version": 1,
  "script": "boot-check.script",
  "sha256": "4da3e8dfcf1ea36ab751cb276a741255d1b2ba0a269cf4dadd64807e81e6bc25",
  "variables": [],
  "connection": {
    "port": "/dev/ttyUSB0",
    "baudrate": 115200,
    "...": "..."
  },
  "started_at": "2026-10-08T12:00:00.123456+00:00",
  "ended_at": "2026-10-08T12:00:10.124756+00:00",
  "state": "failed",
  "reason": "timeout",
  "steps": [
    {
      "line": 2,
      "text": "version",
      "kind": "bare",
      "start_offset": 0.0004,
      "duration": 0.0002,
      "outcome": "passed",
      "matched_text": null
    },
    {
      "line": 3,
      "text": "@expect \"U-Boot 2026\"",
      "kind": "expect",
      "start_offset": 0.0007,
      "duration": 10.0004,
      "outcome": "timeout",
      "matched_text": null
    }
  ],
  "marks": [],
  "failure": {
    "line": 3,
    "text": "@expect \"U-Boot 2026\"",
    "reason": "timeout",
    "output_tail": "U-Boot 2024.01\r\n",
    "matched_text": null,
    "detail": null
  },
  "log_paths": [
    "/home/me/project/.serial_mcp/logs/serial-mcp-log-20261008-1200.txt"
  ],
  "window_overflow": 0
}
```

### Result keys

| Key | Type | Meaning |
| -- | -- | -- |
| `schema_version` | integer | Version number of the result structure. |
| `script` | string | The `path` that `serial.script.run` was given, `inline` for a `source` script, or the file name that `serial_mcp_script` ran. |
| `sha256` | string | SHA-256 of the script source as UTF-8, in hexadecimal. |
| `variables` | array of strings | The names of the variables the run received, never their values. |
| `connection` | object | The connection's settings when the run started, in the shape of the `config` of the [`serial.open`](tools.md#serialopen) result. |
| `started_at`, `ended_at` | string | When the run started and ended, as UTC timestamps with a `+00:00` offset. |
| `state` | string | `passed`, `failed`, `errored`, or `cancelled`; [How a run ends](#how-a-run-ends) explains each. |
| `reason` | string or null | The reason column of that table, or `null` when the run passed. |
| `steps` | array of objects | One [step entry](#step-entries) for each step the run started, in order, ending with the step that stopped the run. Empty when the run stopped before its first step. |
| `marks` | array of strings | The label of each `@mark` the run executed, in order. |
| `failure` | object or null | The [failure object](#the-failure-object), or `null` when the run passed. A cancelled run has one too. |
| `log_paths` | array of strings | The paths of the connection's port log files when the run ended. Empty when the connection had no port log. |
| `window_overflow` | integer | The number of characters the matcher dropped because more than its limit stayed unconsumed; see [Matching device output](#matching-device-output). |

### Step entries

Comments and blank lines are not steps. Each directive and each bare line is one step.

| Key | Type | Meaning |
| -- | -- | -- |
| `line` | integer | The one-based line number of the step in the script. |
| `text` | string | The source line before variable substitution, so it never shows a variable's value. |
| `kind` | string | What the step does: the directive's name without the `@`, as in `expect` or `send_file`. Two differ: `bare` is a bare line, and `line` is `@dtr` or `@rts`. |
| `start_offset` | number | Seconds from the start of the run to the start of the step. |
| `duration` | number | Seconds the step took. |
| `outcome` | string | `passed`, or the reason that this step stopped the run. |
| `matched_text` | string or null | For `@expect`, the output text that the pattern matched. `null` for every other step, and for an `@expect` that stopped the run. |

### The failure object

The failure object describes the step that stopped a run that did not pass.

| Key | Type | Meaning |
| -- | -- | -- |
| `line`, `text` | integer or null, string or null | The line number and source text of that step. `null` when the run stopped before its first step. |
| `reason` | string | The same reason as the result's `reason`. |
| `output_tail` | string | The newest unconsumed output when the run stopped, at most 2048 characters, which shows what the device sent instead of what the script expected. |
| `matched_text` | string or null | For the reason `fail_pattern`, the output text that the `@fail_on` pattern matched. `null` for every other reason. |
| `detail` | string or null | A sentence about the cause, where the runner has one: the message of a failed serial or file call, how many bytes a short write accepted, which pattern ran too long, or that the device did not echo a line. `null` for a plain `timeout`, a `fail_pattern` match, and `max_duration`. |

### The status reply

`serial.script.status` returns these keys, together with `"ok": true`, for every run, active or ended.

| Key | Type | Meaning |
| -- | -- | -- |
| `run_id`, `connection_id` | string | The run and the connection it runs on. |
| `state` | string | `running` while the run is active. Afterwards, the result's `state`. |
| `current_line`, `current_text` | integer or null, string or null | The line number and source text of the step the run is on. `null` before the first step starts and after the run ends. |
| `completed_steps` | integer | The number of steps recorded so far, including a step that stopped the run. |
| `elapsed_seconds` | number | Seconds since the run started. It stops growing when the run ends. |
| `variables` | array of strings | The same names as the result's `variables`. |

Once the run has ended, the reply also holds these keys:

| Key | Type | Meaning |
| -- | -- | -- |
| `result` | object | The whole [result](#run-result). |
| `result_path` | string or null | The path of the result file. `null` when there is no result file. |
| `log_paths` | array of strings | The same paths as the result's `log_paths`. |
| `failure` | object or null | The same object as the result's `failure`. |
| `output_tail` | string | The `output_tail` of the failure, or an empty string when there is no failure. |

The reply has no top-level `reason`; read `result.reason`. If a run has ended but the server is still closing its port\
log, `serial.script.status` waits up to five seconds for that. After that wait, the reply can still lack the keys\
above, and a second call returns them. [`serial.script.run`](tools.md#serialscriptrun) returns only `run_id` and\
`state` when the call returns before the run ends, and the whole status reply when the run ends within `wait_ms`.\
[`serial.script.cancel`](tools.md#serialscriptcancel) returns `run_id`, `state`, and `result` when it stops the run.

## Timeouts and cancelling

Each pattern search has a limit, two seconds unless\
[`SERIAL_MCP_SCRIPT_PATTERN_SECONDS`](configuration.md#environment-variables) sets another. A pattern that backtracks\
without end, such as `(a|aa)+$` against a long run of `a` characters, stops at the limit and ends the run `errored`\
with the reason `regex_timeout`. A cancel that arrives during a search takes effect when the search returns, at the\
latest at the limit. If a pattern hits the limit, rewrite it without nested or overlapping quantifiers.

[`SERIAL_MCP_SCRIPT_MAX_SECONDS`](configuration.md#environment-variables) and `@fail_on` remain active while writes\
wait, including paced `@send` and `@send_file`. Runtime checks run every 50 ms during a write wait, and a pattern\
search in progress can delay one by up to its time limit. A detected failure cancels a queued write, or stops a running\
write between segments or during a pacing pause. The run waits for the writer to settle before it finishes, and it\
keeps the reason of the failure it detected even if the interrupted serial call then returns short or raises. If the\
writer closes under the run, the run ends `cancelled` with the reason `writer_closed`. A file send that a runtime check\
stops records the bytes the port accepted in its port log events.

A serial write or flush already blocked in the operating system must return before the run can finish. File reads\
also remain synchronous, so the run deadline is not a hard bound on these calls. A script's writes use the run\
deadline and are not subject to the separate\
[`SERIAL_MCP_MAX_WRITE_SECONDS`](configuration.md#environment-variables) estimate cap.

## Limitations

Know these before you rely on a script:

- A run stops at the failing step and leaves the device in whatever state that step left it. Run a separate reset\
  script when the next job needs a known state.
- A script is a straight sequence of steps, with no conditionals, loops, or includes. It has no shell escape, and\
  `@send_file` is its only file operation, confined to the configured files directory.
- The matcher sees only output that arrives after the run starts; see\
  [Matching device output](#matching-device-output).
- Matching works on decoded text, so bytes the connection's encoding cannot decode become replacement characters and\
  binary replies are hard to match. `@sendhex` sends raw bytes, but nothing expects them.
- The run deadline is not a hard bound; see [Timeouts and cancelling](#timeouts-and-cancelling).
- Bytes typed through a read/write PTY mirror reach the device during a run, and the result does not flag them; see\
  [`serial.script.run`](tools.md#serialscriptrun).
- A script drives the one connection it runs on.
- `serial_mcp_script` fixes its port settings; see [Running from the command line](#running-from-the-command-line).

## Running from the command line

`serial_mcp_script` runs one script on one serial port without an agent or the MCP server. It uses the same engine,\
writer, reader, and port log as the MCP tools.

```bash
serial_mcp_script SCRIPT --port PORT [options]
```

| Option | Meaning |
| -- | -- |
| `SCRIPT` | Path of the script, which must be UTF-8 text. Any readable path works, and no size limit applies. |
| `--port PORT` | Serial port to open. Required. |
| `--baud N` | Baud rate. Default `115200`. |
| `--var NAME=VALUE` | Set a script variable. Repeat for several; a repeated name keeps its last value. The value starts after the first `=`. The command exits with status `2` if a name breaks the [variable naming rule](#variables). |
| `--log-format FORMAT` | Port log format: `text`, `jsonl`, `lines`, or `raw`. Repeat for several. Default: [`SERIAL_MCP_LOG_FORMATS`](configuration.md#environment-variables), else `text`. |
| `--no-log` | Do not record a port log. |
| `--log-dir DIR` | Directory for the port log and, unless `--result` is set, the result file. Default: [`SERIAL_MCP_LOG_DIR`](configuration.md#environment-variables), else `.serial_mcp/logs/`. |
| `--files-dir DIR` | Directory `@send_file` reads from. Default: [`SERIAL_MCP_FILES_DIR`](configuration.md#environment-variables), else `.serial_mcp/files/`. |
| `--result FILE` | Write the result file here. |

The port opens with 8 data bits, no parity, one stop bit, 200 ms read and write timeouts, UTF-8 text, the newline\
`\r\n`, and an exclusive lock. The command records a port log unless you pass `--no-log`.

The command reads and parses the script before it opens the port. A parse error prints every error with its line and\
exits with status `2`; nothing reaches the port. If `--result` names a file that already exists, the command exits with\
status `2` before it opens the port, so a result is never overwritten. A missing port exits with status `2` and a\
message, and so does a port that another program holds with an exclusive lock. The lock stops only programs that ask\
for one too, so close the port in the MCP server and in other tools before you run a script.

While the script runs, the command prints the line number and text of the current step to standard error. It checks\
five times a second, so a step that ends sooner may not appear; the result file lists every step. When the run ends,\
the command prints a summary: the final state, the reason, the failing line and its text, the device output before the\
failure, the result file path, and the log paths. Standard output stays empty.

### Exit status

| Status | Meaning |
| -- | -- |
| `0` | The script passed. |
| `1` | The script failed: an `@expect` timed out, an `@fail_on` pattern matched, the run reached `SERIAL_MCP_SCRIPT_MAX_SECONDS`, or another check failed. |
| `2` | The run errored, the arguments or script were unusable, the port could not be opened, the run ended `cancelled` without an interrupt, or the command hit an unexpected error. It is also the status when releasing the port took longer than 5 s, whatever the run's outcome; the result file still records the outcome. |
| `130` | You interrupted the command with Ctrl-C. |
| `143` | SIGTERM ended the command, for example a CI job timeout. |

### Result file

The result file holds the [run result](#run-result), with the same keys as the `result` object that the MCP tools\
return. Without `--result`, the file goes in the log directory with a name that cannot collide with an earlier run.\
With `--result`, the command creates the file's parent directories and refuses an existing file.

### Interrupting

Ctrl-C (SIGINT) and SIGTERM cancel the run. The command waits up to five seconds for the run to stop, then stops the\
writer and reader, closes the port log and the port, and exits with status `130` after Ctrl-C or `143` after SIGTERM.\
The result file records the state `cancelled`. A second signal does not skip that cleanup. If the command inherited\
SIGTERM as ignored, such as from a background job, it stays ignored. Other signals, such as SIGKILL, end the command at\
once and write no result file.

### Paths

The script path is not confined: the command reads whatever file you name. `@send_file` stays confined to the files\
directory, as it is under the MCP tools.

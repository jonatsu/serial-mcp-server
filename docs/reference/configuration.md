# Configuration

The server and the `serial_mcp_script` command take their settings from `SERIAL_MCP_*` environment variables. Set them\
where the MCP client starts the server: `claude mcp add serial -e NAME=value -- serial_mcp`, or the `env` block of the\
client's MCP configuration, as [Set up MCP clients](../how-to/set-up-clients.md) shows. Every variable is optional.

## Environment variables

Both programs read and validate their variables once, when they start. An unset or blank variable means its default.\
Any invalid value stops the start with exit status 2 and a message that names every invalid variable, so one start\
reports every mistake. The "Used by" column tells which program reads a variable. The command reads only the ones\
marked "command" and ignores the rest, so an invalid server-only value, such as a mistyped `SERIAL_MCP_MIRROR`, cannot\
stop it. It records a port log unless `--no-log` is given, as `serial.script.run` does, whatever `SERIAL_MCP_LOG` says.\
Both programs log a warning that names each `SERIAL_MCP_*` variable they do not know, such as a misspelled one, and\
otherwise ignore it.

A boolean accepts `1`, `true`, `yes`, `on`, `y`, or `t` for true, and `0`, `false`, `no`, `off`, `n`, or `f` for false,\
in any case. Choice variables (log level, log formats, timestamp mode, mirror mode) are also case-insensitive. A number\
must be greater than 0. The variables that count seconds accept decimals, but not `inf` or `nan`.

### General

| Variable | Used by | Default | Description |
| -- | -- | -- | -- |
| `SERIAL_MCP_SPEC_ROOT` | server, command | `.serial_mcp/`, found as [The data directory](#the-data-directory) describes | The data directory that holds specs, plugins, scripts, files, logs, and traces. The directory variables below default to subdirectories of it. |
| `SERIAL_MCP_MAX_CONNECTIONS` | server | `10` | Maximum simultaneous open serial connections, a whole number. One more open returns `limit_reached`. |
| `SERIAL_MCP_PLUGINS` | server | disabled | Plugin policy: `all` or `*` to allow every plugin, or a comma-separated list of plugin names to allow only those. Unset or blank disables plugins. Names are case-sensitive. See [the plugin interface reference](plugin-api.md#plugin-policy). |
| `SERIAL_MCP_TOOL_SEPARATOR` | server | `.` | Text that replaces the dots in tool names. It can be any non-empty string. Set it to `_` for MCP clients that warn about or rewrite dots in tool names, such as Cursor. It renames plugin tools too, and the tool names inside tool messages and hints. |

### PTY mirror

| Variable | Used by | Default | Description |
| -- | -- | -- | -- |
| `SERIAL_MCP_MIRROR` | server | `off` | PTY mirror mode: `off`, `ro` (read-only), or `rw` (read-write). On Windows the server logs a warning and uses `off`. |
| `SERIAL_MCP_MIRROR_LINK` | server | `/tmp/serial-mcp` when the mirror is on | Prefix of the PTY symlinks. The server appends a number: `/tmp/serial-mcp0`, `/tmp/serial-mcp1`, and so on. A prefix that ends in `/` puts the links in that directory. [Mirror link names](#mirror-link-names) says how the server picks the number and handles a name that is taken. |

### Mirror link names

The number that the server appends to `SERIAL_MCP_MIRROR_LINK` is the lowest one this server process is not using, so\
two servers with the same prefix pick the same names. The server replaces only a symbolic link to a pseudo-terminal\
that no longer exists, as a crashed server leaves. Anything else with that name stays: the server logs a warning,\
creates no link, and reports `link` as `null`.

### Writes, scripts, and files

| Variable | Used by | Default | Description |
| -- | -- | -- | -- |
| `SERIAL_MCP_MAX_WRITE_SECONDS` | server | `60` | Cap on the estimated duration of a paced `serial.write` and of any `serial.send_file` transfer. The estimate is the larger of the pauses between segments and the time on the wire at the connection's baud rate, counting each byte's start, data, parity, and stop bits. Longer writes are rejected with `invalid_params` before any byte is sent. Script writes are not subject to it. |
| `SERIAL_MCP_SCRIPT_MAX_SECONDS` | server, command | `3600` | Duration limit for one script run, including waits for paced writes. Exceeding it ends the run `failed` with the reason `max_duration`. Active serial calls and synchronous file reads must settle before the run finishes. |
| `SERIAL_MCP_SCRIPT_PATTERN_SECONDS` | server, command | `2` | Longest one pattern search in a script may take. A search that runs longer ends the run `errored` with `regex_timeout`. A cancel that arrives during a search waits for it, so a larger value also slows cancelling. |
| `SERIAL_MCP_SCRIPTS_DIR` | server | `.serial_mcp/scripts/` | Directory for script files used by `serial.script.run` and `serial.script.list`. |
| `SERIAL_MCP_FILES_DIR` | server, command | `.serial_mcp/files/` | The only directory `serial.send_file` and `@send_file` read from. Files must be regular and at most 1 MiB. Do not put hard links or bind mounts to sensitive files in it: the server cannot tell them from regular files. |

### Port log

| Variable | Used by | Default | Description |
| -- | -- | -- | -- |
| `SERIAL_MCP_LOG` | server | disabled | Set to a true value, such as `1`, to record every connection's bytes in a port log. `serial.open` can override it per connection with `log`. |
| `SERIAL_MCP_LOG_FORMATS` | server, command | `text` | Comma-separated port log formats (`text`, `jsonl`, `lines`, `raw`) used when a connection does not choose its own. |
| `SERIAL_MCP_LOG_TEXT_TIMESTAMPS` | server, command | `off` | Prefix each line of the `text` log with `[time delta]`: `off`, `elapsed`, or `system`. `serial.open` can override it with `log_text_timestamps`. |
| `SERIAL_MCP_LOG_DIR` | server, command | `.serial_mcp/logs/` | Directory for port log and script result files. Files are created with mode `0600`. The server never rotates or deletes them, and every `serial.script.run` adds a result file and, when the connection has no active log, a port log. Point this at a directory you clean. |

### Server log and trace

| Variable | Used by | Default | Description |
| -- | -- | -- | -- |
| `SERIAL_MCP_LOG_LEVEL` | server, command | `WARNING` | Python log level: `DEBUG`, `INFO`, `WARNING` (or `WARN`), `ERROR`, or `CRITICAL` (or `FATAL`). Logs go to stderr. |
| `SERIAL_MCP_TRACE` | server | enabled | JSONL tracing of every tool call. Set to a false value, such as `0` or `off`, to disable. |
| `SERIAL_MCP_TRACE_PAYLOADS` | server | disabled | Include the top-level `data`, `source`, and `vars` arguments of every tool call, plugin tools too, in the traced arguments. The trace strips them by default. |
| `SERIAL_MCP_TRACE_MAX_BYTES` | server | `16384` | Most characters of one traced payload before it is cut. It applies only when `SERIAL_MCP_TRACE_PAYLOADS` is on. A whole number. |

## The data directory

The server keeps its files in one data directory, `.serial_mcp/` by default, which `SERIAL_MCP_SPEC_ROOT` moves.\
Without that variable, the server uses the first `.serial_mcp/` it finds from the working directory upwards. If there\
is none, it uses one next to the nearest directory that holds `.git`, or else one in the working directory. `.git`\
counts whether it is a directory or the file that a Git worktree or submodule has.

```text
.serial_mcp/
├── index.json  # the spec index
├── specs/      # protocol specs
├── plugins/    # plugins, loaded when SERIAL_MCP_PLUGINS allows them
├── scripts/    # script files for serial.script.run (SERIAL_MCP_SCRIPTS_DIR)
├── files/      # files that serial.send_file may send (SERIAL_MCP_FILES_DIR)
├── logs/       # port logs and script results (SERIAL_MCP_LOG_DIR)
└── traces/     # trace.jsonl, the tool-call trace
```

Specs, plugins, scripts, and files are project material worth keeping in version control. Port logs, script results,\
and the trace hold device output and what was sent to the device, so keep `logs/` and `traces/` out of it; the server\
never deletes those files. Leave `index.json` out too: it records each spec by its absolute path on this machine, so a\
clone elsewhere registers its specs again with `serial.spec.register`.

## Fixed limits

These limits are constants in the code, and no variable changes them. Each row gives the value, what happens when a\
call or a stream reaches it, and the constant that holds it. Module paths are relative to `serial_mcp_server/`. The\
limits that a variable sets are in the table above.

| Limit | Value | When reached | Constant |
| -- | -- | -- | -- |
| Read size: `nbytes` of `serial.read`, `max_bytes` of `serial.readline` and `serial.read_until` | 1 MiB | A larger request is clamped to the limit with no error. Check `n_read` in the reply. | `MAX_READ_BYTES`, `mcp/tools/io.py` |
| Read buffer per connection | 1 MiB | The buffer drops its oldest unread bytes and keeps the newest. `dropped_bytes` of `serial.connection_status` and `buffer_drop` events in the port log count the loss. | `DEFAULT_BUFFER_BYTES`, `port/buffer.py` |
| Failed reads of a port in a row | 10, 0.1 s apart | The connection's reader stops for good and logs a warning. The connection stays open, reads return only what was already buffered, and a mirror or script run on it sees its output end. Close and reopen the connection. | `ReaderThread._MAX_CONSECUTIVE_ERRORS`, `port/reader.py` |
| Pacing delay: `inter_char_delay_ms` and `chunk_delay_ms` | 1000 ms | A larger value is rejected with `invalid_params`. | `MAX_PACING_DELAY_MS`, `port/pacing.py` |
| Read poll of every port, the longest a read of the port object blocks | 200 ms | The reader thread checks for a stop request at this interval. Code that reads the port object directly, such as a plugin, waits at most this long, whatever `timeout_ms` of `serial.open` says. | `READ_POLL_MS`, `port/reader.py` |
| Pulse duration: `duration_ms` of `serial.pulse_dtr` and `serial.pulse_rts` | 10 000 ms | A longer duration is clamped, and the reply reports the duration used. | `_MAX_PULSE_MS`, `mcp/tools/lines.py` |
| File size for `serial.send_file` and `@send_file` | 1 MiB | A larger file is refused with `invalid_params`, never truncated. | `MAX_CONFINED_FILE_BYTES`, `confined_files.py` |
| Segment size of an unpaced file send | 4 KiB | `serial.send_file` and `@send_file` without pacing write the file in segments of this size, one after another with no delay and each followed by a flush, so a cancel and `bytes_written` work as they do with pacing. | `UNPACED_SEGMENT_BYTES`, `port/writer.py` |
| Script size for `serial.script.run`, from `source` or from `path` | 256 KiB | A larger script is rejected with `invalid_params`. The command has no size limit. | `MAX_SCRIPT_BYTES`, `mcp/tools/script.py` |
| `wait_ms` of `serial.script.run` | 60 000 ms | A larger value is rejected with `invalid_params`. | `MAX_WAIT_MS`, `mcp/tools/script.py` |
| Wait for a finished script run to close its log | 5 s | `serial.script.status` returns what the run has so far, and the reply can lack the result and log path keys. | `RUN_FINISH_WAIT_SECONDS`, `mcp/tools/script.py` |
| Finished script runs kept | 20, across all connections | A new finish evicts the oldest run. `serial.script.status` and `serial.script.cancel` then return `not_found` for its `run_id`; its result file stays on disk. A restart forgets every run. | `ScriptJobs._MAX_FINISHED`, `mcp/state.py` |
| Wait for a cancelled script run to stop | 5 s | `serial.script.cancel` returns `cancel_requested: true` while the run is still active. `serial.close` closes the connection anyway. | `SCRIPT_CANCEL_WAIT_SECONDS`, `script/runner.py` |
| Wait for a connection's threads to stop, on `serial.close` and at exit | 3 s, shared by all the connections closed together | The rest of the close goes on, and a thread still running is left behind. | `STOP_LIMIT_SECONDS`, `port/connection.py` |
| Wait for queued output to leave a port before it closes | 1 s, shared by all the ports closed together | The output still queued is discarded, and a warning in the server log counts the bytes. | `PORT_DRAIN_SECONDS`, `port/connection.py` |
| Time to stop every connection when the server or the command exits | 5 s | The process logs the threads still running and exits at once, the server with status 1 and the command with status 2. Port log entries not yet written are lost. | `EXIT_DEADLINE_SECONDS`, `port/connection.py` |
| Unconsumed script output kept for `@expect` and `@prompt` | 1 048 576 characters | The oldest characters are dropped, an earlier match can be lost, and the result counts the loss as `window_overflow`. | `_MAX_WINDOW_CHARS`, `script/matcher.py` |
| Text that each `@fail_on` check searches again | 256 characters | A match longer than this that spans two checks can be missed. | `FAIL_PATTERN_OVERLAP_CHARS`, `script/matcher.py` |
| Output tail in a failure result | 2048 characters | The tail holds only the newest unconsumed output, so it can be shorter than the output that led to the failure. | `_MAX_OUTPUT_TAIL_CHARS`, `script/runner.py` |
| Default `@timeout` of a script | 10 s | `@expect` and prompt waits time out after this long until the script sets `@timeout`, and the run fails. | `_DEFAULT_TIMEOUT_SECONDS`, `script/runner.py` |
| Interval of runtime checks while a script waits for a write | 50 ms | A cancel, a failing `@fail_on` pattern, and the run's time limit are noticed at the next check, not at once. A pattern search in progress can delay a check. | `_WRITE_WAIT_SECONDS`, `script/connection_session.py` |
| Mirror output waiting for a viewer | 1 MiB | The mirror fails with `failure_reason` `output_overflow` and closes its PTY. Serial I/O and the port log go on. Close and reopen the connection to get a mirror again. | `MIRROR_OUTPUT_LIMIT`, `port/mirror.py` |
| Mirror input waiting for the serial writer | 64 KiB | Nothing is lost. The rest waits in the kernel's PTY buffer, and the program writing to the PTY blocks once that buffer is full. | `MIRROR_BACKLOG_LIMIT`, `port/mirror.py` |
| Port log payload retained before writing | 8 MiB | The log drops whole new entries and counts them in `dropped_bytes`, `dropped_entries`, and `dropped_events`. | `QUEUE_LIMIT_BYTES`, `portlog/log.py` |
| Port log entries retained before writing | 4096 | The log drops new ordinary entries, as for the payload limit. | `QUEUE_LIMIT_ENTRIES`, `portlog/log.py` |
| Port log metadata retained before writing | 1 MiB | The log drops new entries and events, as for the payload limit. | `QUEUE_LIMIT_METADATA_BYTES`, `portlog/log.py` |
| One metadata snapshot in a port log event | 64 KiB, depth 4, 128 values | The log rejects the snapshot. `serial.log.mark` returns `log_failed` for an oversized label. | `METADATA_LIMIT_BYTES`, `METADATA_MAX_DEPTH`, `METADATA_MAX_VALUES`, `portlog/admission.py` |
| Unfinished line in the `lines` log format, and the unfinished multibyte character carried into the next record | 64 KiB per direction, for each | The log writes the pending bytes as a partial record and continues the line in the next one. A multibyte sequence that fills the carry limit is written with a replacement character. | `LINE_BUFFER_BYTES`, `portlog/formats.py` |
| Silence before the `lines` format writes an unfinished line | 500 ms | The log writes the line as a partial record, so a prompt without a newline still appears. | `PARTIAL_IDLE_S`, `portlog/formats.py` |
| Wait for the port log's disk thread when a log closes | 5 s | The close returns while the thread still writes, so file sizes read right then can fall short, and a warning goes to the server log. The thread closes its files itself. | `CLOSE_JOIN_TIMEOUT_S`, `portlog/log.py` |
| Log or result files that share one base name | 1000 | The base name carries the minute, not the second. Once a minute holds this many files of one kind, the next file fails to start. A port log then returns `log_failed`. | `MAX_NAME_COLLISIONS`, `private_files.py` |
| Trace events kept in memory | 2000 | The ring drops the oldest event. `serial.trace.tail` returns only what the ring holds, and the trace file keeps every event. | Default of `max_items` in `TraceBuffer`, `mcp/trace.py` |

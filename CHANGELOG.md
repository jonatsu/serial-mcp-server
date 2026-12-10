# Changelog

This project follows [Semantic Versioning](https://semver.org/). Below 1.0, a minor release (0.2 to 0.3) means\
something broke; [CONTRIBUTING](CONTRIBUTING.md#versions-and-releases) lists what counts as the public interface.

## Unreleased

## 0.4.0 - 2026-12-11

### Added

- `serial_mcp --version` prints the installed version, and `serial_mcp --help` says what the server is and how a client\
  starts it. Before, both started the server, which waited for a client on standard input without a word. Other\
  arguments are still ignored.

### Changed

- **Breaking:** a tool call with an argument the tool does not take returns `invalid_params`, and the message lists the\
  arguments the tool does take. Before, the tool ran as if the argument were absent, so `serial.trace.tail` with\
  `limit` instead of `n` silently returned 50 events. Plugin tools follow the same rule: declare every argument a\
  handler reads under `properties`, or set `additionalProperties` in the tool's `inputSchema` to take any.
- **Breaking:** port logs and script result files carry the date as year, month, day, such as\
  `serial-mcp-log-20261211-0039.txt`, so a directory listing sorts them by time. Before, the date was day, month, year\
  (`serial-mcp-log-11122026-0039.txt`). Update any script or CI step that matches the old names. Files already\
  written keep their names.
- **Breaking:** `serial.spec.read` returns the spec file once, as `content`, and no longer repeats the text after its\
  front matter as `body`, which cost the agent the spec's tokens twice on every read. Read the text from `content`, and\
  the front matter's values from `meta`.

### Fixed

- The demo device answers a command you type through the mirror in `screen` or `minicom`. Before, it waited for a line\
  feed after the carriage return that Enter sends, so the command got no reply until the next key.

## 0.3.2 - 2026-12-03

### Added

- `serial.list_ports` shows each port's `/dev/serial/by-path/` link as `by_path`, named after the USB socket. Use it to\
  tell identical adapters apart. `by_id` is now left out for adapters that share vendor, product, and serial number,\
  because udev keeps one `by-id` link for them that can point at either adapter.
- While a connection has a port log, `serial.read`, `serial.readline`, and `serial.read_until` report `rx_pos` and\
  `rx_end`, the receive positions of the bytes they read. Received records in the `jsonl` and `lines` logs carry\
  `rx_pos`, and `serial.log.status` reports `rx_pos_base` for the `raw` log. Use them to find in the log the bytes a\
  `tail_bytes` read left out.

### Fixed

- Every directory the server or `serial_mcp_script` creates for port logs, result files, and the trace is readable by\
  its owner only (mode `0700`). Before, only the last directory got that mode, and the others, such as the data\
  directory, let other users list their contents. A directory that already exists keeps its mode.

## 0.3.1 - 2026-12-03

### Added

- `serial.connections.list` and `serial.open` report `server_version`, the version of the running server. An agent can\
  compare it with the release you installed and ask you to restart the client when the running server is older.
- `serial.list_ports` shows each port's `/dev/serial/by-id/` link as `by_id`. Open that link to get the same adapter\
  even after it reconnects under another name, such as `/dev/ttyACM1`.
- SIGTERM ends the server and `serial_mcp_script` the way Ctrl-C does: the connections stop, the port log closes, and\
  the command writes its result file. The server exits with status 0, and the command with the new status 143. Before,\
  SIGTERM killed either program at once, so a CI job timeout left no result file. A SIGTERM a launcher set to ignored\
  stays ignored. A server started with SIGINT ignored, as a background job is, still ends at once on SIGTERM.
- The server and `serial_mcp_script` log a warning naming each `SERIAL_MCP_*` variable that no setting reads, such as\
  a misspelled `SERIAL_MCP_MIRRRO`. Before, such a variable was ignored without a word.

### Fixed

- `serial.script.list` describes a script by its first nonempty comment line, as a run does. Before, a script that\
  opened with an empty `#` line was listed with no description.
- The demo device's plugin answers each command with that command's reply. Before, the boot banner still in the buffer\
  answered the first command, and output a timed-out read left behind answered the next one. The plugin examples in\
  the documentation now discard earlier output the same way and return a failed write or read as it is.
- A file send that fails partway with a serial error records the bytes the port already took in its `send_file_end`\
  port-log event, from `serial.send_file` and from a script's `@send_file` alike. Before, the event said 0.
- The `text` port log writes control characters that a terminal could act on as `\xNN` escapes, so printing it with\
  `cat` is safe. Before, a device's terminal query such as `ESC[6n` in the log made the reader's terminal answer into\
  its own input. Read the `raw` or `jsonl` log for the exact bytes.
- `serial_mcp_script` reads and validates only the `SERIAL_MCP_*` variables it uses, and `SERIAL_MCP_LOG_LEVEL` now\
  sets its log level. Before, an invalid server-only value, such as a mistyped `SERIAL_MCP_MIRROR`, stopped it with\
  exit status 2, and the log level had no effect on it.
- `serial.script.run` no longer needs a second thread per run. Before, if the system could not start that thread, the\
  request could wait forever for a run stuck in a serial write.
- The server and `serial_mcp_script` exit within 5 seconds however their ports misbehave. Before, the server waited up\
  to 6 seconds for each port with stuck threads, one after another. Closing a port whose device never took the queued\
  output could hang for 30 seconds or more on a real UART or USB adapter; now `serial.close` and the exit give that\
  output one second, then discard it. If stopping still takes longer than 5 seconds, the process logs what is stuck and\
  exits anyway, the server with status 1 and the command with status 2, and port log entries not yet written are lost.
- `serial.open` returns `already_open` for a port this server holds under another name, such as its by-id link and\
  its kernel name. Before, the second open reached the port and failed with `io_error`, or with `exclusive: false`\
  opened the port a second time.
- The server shuts down when reading its stdin fails, as when its terminal goes away. Before, it kept running with no\
  way to receive another request.
- `serial.script.run` runs a script with the encoding it was checked against. Before, a `serial.configure` that changed\
  the encoding while the script was being checked made the run use the new encoding, so text that passed the check\
  could fail mid-run.

## 0.3.0 - 2026-12-03

### Added

- `serial.read`, `serial.readline`, and `serial.read_until` take `tail_bytes`, which returns only the end of what the\
  call read and reports the rest in `n_omitted`. An agent can now wait through a whole boot log for `login:` and get\
  back the last lines, not a reply too large for its client.
- `serial.flush` reports `n_discarded`, the buffered bytes that flushing input dropped.
- A script directive, `@echo on`, for a device that echoes input: each bare line and `@sendline` consumes its own echo\
  before any other wait, so `echo DONE` followed by `@expect DONE` checks the command's output, not its echo.
- In a script, `@sendline` with no text sends only the newline, the usual way to wake a prompt. Before, it was a\
  syntax error, and a bare newline needed `@send \r`.

### Changed

- **Breaking:** in a script, a prompt wait removes only the prompt and keeps the command's output for the next\
  `@expect`, until the script sends its next input. `@prompt "> "`, `ping`, `@expect pong` now passes. Before, the\
  wait consumed the reply with the prompt, the `@expect` timed out, and checking output needed `@prompt --off`. A\
  script that expected the prompt itself after a prompt wait must drop that `@expect`, because the prompt is gone.
- **Breaking:** in a script, `@send`, `@sendline`, `@newline`, and `@mark` remove a pair of matching quotes that wraps\
  their whole text, so `@sendline "help"` sends `help` and `@send " "` sends a space. Before, the quotes were sent, and\
  on a shell such as U-Boot's a stray quote opened a continuation prompt that made every later step time out. Quotes\
  inside the text are still sent. To send text that starts and ends with the same quote, write it as `\x22` or `\x27`.
- **Breaking:** `serial.open` locks the port by default (`exclusive` now defaults to `true`). An open now fails with\
  `io_error` while another program holds the lock. Before, the port opened shared, so a terminal program on the same\
  device could take bytes the agent was waiting for. Share the port with a person through the mirror. If another\
  program must open the port alongside the server, pass `exclusive: false`.
- **Breaking:** a connection's `newline` setting is reported as the string itself, such as `"\r\n"` in JSON. That\
  applies to the results of `serial.open`, `serial.configure`, and `serial.connection_status`, to script results, and\
  to the port log's open events. Before, it was a quoted Python literal such as `"'\\r\\n'"`. A reader that strips the\
  quotes or evaluates the old form must now take the value as it is.
- **Breaking:** only the connection limit returns `limit_reached`. Any other `RuntimeError` in a tool, a plugin's\
  included, now returns `internal`, with the details in the server log. Before, it returned `limit_reached`, which sent\
  the agent closing connections over failures such as a thread that could not start. A plugin that relied on\
  `RuntimeError` for `limit_reached` should return `err("limit_reached", "...")` instead.

### Fixed

- A script line whose text the connection's encoding cannot encode is now a syntax error, reported with the other\
  errors before anything is sent. Before, the run sent the earlier steps and then ended `errored` with `serial_error`\
  at that line.
- In a Git worktree or submodule, the server now puts its data directory at the top of the checkout, beside the `.git`\
  file. Before, it ignored that file and used the working directory, so specs, plugins, and scripts saved in the\
  checkout's `.serial_mcp/` were not found when the client started the server in a subdirectory.
- `serial.plugin.reload` returns `plugins_disabled` when the plugin policy does not allow the plugin. Before, it\
  returned `not_found` with plugins disabled, which sent the agent looking for a plugin instead of the setting.
- A call to an unknown tool now records a `tool_call_end` event in the trace, with `error_code` `unknown_tool`. Before,\
  it recorded only `tool_call_start`, so the trace showed a call that never ended.
- The `SERIAL_MCP_MAX_WRITE_SECONDS` estimate counts the connection's parity and stop bits. Before, it assumed ten bits\
  per byte, so on a port with parity or two stop bits it allowed writes and file sends that took longer than the cap.
- `serial.open` checks `SERIAL_MCP_MAX_CONNECTIONS` before it opens the port, and counts opens still in progress.\
  Before, an open past the limit opened and closed the port first, which can toggle DTR and RTS and reset the device.
- A mirror link no longer deletes what already has its name. The server replaces only a stale link to a\
  pseudo-terminal that no longer exists. Otherwise the mirror runs without a link and reports `link` as `null`. Before,\
  a mistaken `SERIAL_MCP_MIRROR_LINK` could delete a user's file, and a second server took over the first one's links.
- The server starts when it cannot open the trace file. Tracing then stays in memory, and `serial.trace.status` reports\
  `file_state` `failed` with the error class and errno. Before, the server failed to start.
- A relative `path` in `serial.plugin.load` is looked up in the plugins directory, then in the project root, so\
  `gps.py` and `.serial_mcp/plugins/gps.py` work wherever the client starts the server. Before, it resolved only\
  against the working directory, so the documented form failed outside the project root.

## 0.2.4 - 2026-10-15

### Fixed

- Script deadlines and `@fail_on` patterns now interrupt paced writes and file sends instead of waiting for the\
  whole transfer to finish. Queued writes are cancelled, cooperative aborts retain the accepted byte count in\
  file-send logs, and the run keeps the connection until any active serial call settles.

- The `lines` port-log format emits long unfinished lines as bounded partial records instead of growing memory\
  indefinitely during continuous output. Continuations preserve multibyte characters across size boundaries and\
  retain CRLF handling. Pending text is decoded with its original encoding before an encoding change.

## 0.2.3 - 2026-10-15

### Fixed

- The Ctrl-C shutdown check no longer reports a server hang solely because its launcher ignores SIGINT. It now enables\
  the signal in the test child and covers that background-launcher case explicitly.

- Port-log admission now bounds entries and metadata as well as payload bytes, including the entry being written.\
  Stalled disks no longer allow event-only or tiny-entry traffic to grow the queue without limit. Status and stop\
  results report lost entries and events. If an encoding-change event cannot be retained, logging stops admitting\
  data explicitly while serial I/O continues; stop and restart the log to recover.

- `serial.trace.tail` returns no events for zero and rejects negative or invalid counts, including when tracing is\
  disabled. Before, zero returned every buffered event and negative counts selected an unintended slice.

- A runtime trace-file failure no longer prevents a tool from running or replaces its result. In-memory trace events\
  remain available, and `serial.trace.status` reports the failed file sink.

- PTY mirrors retain and retry output after partial writes or temporary terminal backpressure, instead of silently\
  losing bytes. CR, LF, and escape sequences pass through unchanged. A mirror that exceeds 1 MiB of pending output\
  or encounters an unrecoverable PTY error disconnects and reports its failure in connection status, while MCP reads\
  and logging continue. Recover by closing and reopening the serial connection. Raw-mode initialization failures now\
  fail the open request instead of leaving a mirror with unintended terminal processing.

## 0.2.2 - 2026-10-10

### Added

- `serial_mcp_server.plugin_api` exports `ToolAnnotations`, so a plugin can mark its tools read-only or destructive\
  without importing from the MCP SDK. The plugin template uses it.

### Changed

- Requires PyYAML 6.0.1 or later. PyYAML 6.0 no longer builds from source with current build tools, so the old minimum\
  could not be installed where no wheel exists; CI now tests the lowest version of every dependency.
- Security scanning uses GitHub CodeQL instead of Bandit. Bandit matches code patterns, and Ruff's `S` rules, which\
  already run in pre-commit and CI, are Ruff's port of those checks, so Bandit found nothing new and needed a second\
  suppression comment. CodeQL follows data flow from inputs to sensitive calls, which pattern checks cannot, and it\
  also checks the GitHub workflows.

### Fixed

- The tool-call trace file, `.serial_mcp/traces/trace.jsonl`, is readable by its owner only (mode `0600`), like the\
  port logs; a trace file from an earlier version is tightened when the server starts. Before, it was created readable\
  by every user on the machine, and with `SERIAL_MCP_TRACE_PAYLOADS` it holds the data sent to the device.
- The server reports its own version to MCP clients when they connect. Before, it reported the MCP SDK's version.
- The demo device plugin returns an error when a command's write or read fails or its prompt never arrives, instead of\
  an empty success, and `demo.sample` waits long enough for up to 1000 samples. Its README says how to enable plugins\
  and where a spec must be.

## 0.2.1 - 2026-10-10

### Fixed

- `serial.pulse_dtr` and `serial.pulse_rts` set the line high again when the request is cancelled during the pulse.\
  Before, the line stayed low, which can hold a device in reset.
- A connection opened with `timeout_ms` 0 no longer keeps a CPU core busy. `timeout_ms` now sets only the default wait\
  of the read tools; the port's own read timeout is fixed at 200 ms, so the reader thread also stops promptly when a\
  connection with a long `timeout_ms` closes. A plugin that reads the port object directly waits at most 200 ms per\
  read.

## 0.2.0 - 2026-10-10

The first release from this fork of es617/serial-mcp-server, which it extends from upstream's 0.1.3. It adds write\
pacing, port logs, file sending, and a serial script runner with a command-line runner, and changes the plugin\
interface. Releases are published on GitHub only; install from this repository.

### Added

- Write pacing for slow receivers: `inter_char_delay_ms`, or `chunk_size` with `chunk_delay_ms`, on `serial.open` for\
  the connection, and on `serial.write` and `serial.send_file` for one call. Input from a read/write mirror follows the\
  connection's pacing. Cancelling the request stops a paced write between segments.
- Port log: set `SERIAL_MCP_LOG=1`, or pass `log` or `log_formats` to `serial.open`, to record the bytes on the wire in\
  `text` (received bytes unchanged, with optional `grabserial`-style timestamps), `jsonl` (both directions plus control\
  events), `lines` (one entry per line, with partial prompts flagged), and `raw` (received bytes, byte-exact) files\
  under `SERIAL_MCP_LOG_DIR` (default `.serial_mcp/logs/`). Off by default; files are mode `0600`. See\
  [docs/reference/tools.md](docs/reference/tools.md#serialopen).
- `serial.log.start`, `serial.log.stop`, `serial.log.status`, and `serial.log.mark` start, stop, inspect, and annotate\
  the port log of an open connection. `serial.connection_status` now reports `dropped_bytes`, the received bytes the\
  read buffer discarded because nothing read them, and each drop is recorded as a `buffer_drop` event in the port log.
- `serial.send_file` sends a prepared file from `SERIAL_MCP_FILES_DIR` (default `.serial_mcp/files/`) to the device\
  with the connection's pacing. Paths that leave the directory, directories, FIFOs, links that point outside it, and\
  files over 1 MiB are refused before any byte is sent.
- `serial.configure` changes write pacing, encoding, and newline on an open connection without reopening it, which\
  avoids a DTR or RTS toggle that can reset the device.
- `SERIAL_MCP_MAX_WRITE_SECONDS` (default 60) caps the estimated duration of a paced `serial.write` and of any\
  `serial.send_file` transfer. The estimate is the larger of the pauses between segments and the time on the wire at\
  the connection's baud rate (ten bits per byte). Longer writes are rejected with `invalid_params` before any byte is\
  sent.
- Serial scripts send, expect, and prompt on a connection in the background, and each run writes a private JSON result\
  under `SERIAL_MCP_LOG_DIR`. Agents use them through `serial.script.run`, `serial.script.status`,\
  `serial.script.cancel`, `serial.script.list`, and `serial.script.template`. Script files must stay inside\
  `SERIAL_MCP_SCRIPTS_DIR` (default `.serial_mcp/scripts/`), and inline source is limited to 256 KiB. A running script\
  owns its connection's writes and control lines. The tool-call trace strips the `source` and `vars` arguments, as it\
  strips write `data`, from every tool, plugin tools included. See\
  [docs/reference/scripts.md](docs/reference/scripts.md).
- `SERIAL_MCP_SCRIPT_MAX_SECONDS` (default `3600`) caps each script run. Each pattern search is limited to two seconds\
  unless `SERIAL_MCP_SCRIPT_PATTERN_SECONDS` sets another, so a pattern that backtracks without end ends the run\
  `errored` with the reason `regex_timeout` instead of freezing the server.
- `serial_mcp_script` runs one serial script on a port with no agent and no MCP server, and reports the outcome through\
  its exit status (`0` passed, `1` failed, `2` error or unusable input, `130` interrupted) and a result file. See\
  [Running from the command line](docs/reference/scripts.md#running-from-the-command-line).
- [docs/how-to/use-plugins.md](docs/how-to/use-plugins.md) explains plugins, and\
  [docs/reference/configuration.md](docs/reference/configuration.md) lists every variable and the data directory.

### Changed

- **Breaking for plugins:** plugins import from `serial_mcp_server.plugin_api` only. The server's modules moved into\
  packages (`mcp/`, `port/`, `portlog/`, `script/`, `specs/`), so `serial_mcp_server.helpers`,\
  `serial_mcp_server.state`, and `serial_mcp_server.handlers_serial` no longer exist, and a plugin that imports them\
  fails to load: the server logs the import error at start, and `serial.plugin.load` returns it as `plugin_error`.\
  Replace `from serial_mcp_server.helpers import _ok, _err`, `from serial_mcp_server.state import SerialState`, and\
  `from serial_mcp_server.handlers_serial import handle_write, ...` with\
  `from serial_mcp_server.plugin_api import ok, err, SerialState, handle_write, ...`, and call `ok`/`err` instead of\
  `_ok`/`_err`. Plugins generated by `serial.plugin.template` now follow this. `SerialState` now takes the server's\
  `Settings` instead of `max_connections`, so read the connection limit from `state.settings.max_connections`.
- Requires `mcp` 1.30 or later, which carries the tool annotations clients use to decide what to ask before running a\
  tool. New runtime dependencies: `anyio`, `regex`, and `pydantic-settings`.
- Configuration is read once, when the server or `serial_mcp_script` starts, into one validated set of settings;\
  changing the process environment afterwards has no effect. An invalid `SERIAL_MCP_*` value now stops the start with\
  exit status 2 and one message that names every invalid variable. Before, the outcome depended on the variable:\
  `SERIAL_MCP_MAX_CONNECTIONS` and `SERIAL_MCP_TRACE_MAX_BYTES` crashed with a traceback, `SERIAL_MCP_MIRROR` and\
  `SERIAL_MCP_MAX_WRITE_SECONDS` logged a warning and used the default, `SERIAL_MCP_LOG_LEVEL` silently used `WARNING`\
  for an unknown name (it now accepts `DEBUG`, `INFO`, `WARNING`, `ERROR`, and `CRITICAL`), and\
  `SERIAL_MCP_SCRIPT_MAX_SECONDS` and the log variables failed each call that used them. `serial_mcp_script` also stops\
  on an invalid variable that only the server uses, such as `SERIAL_MCP_MIRROR`. See the\
  [environment variables](docs/reference/configuration.md#environment-variables).
- Every boolean variable accepts `1`, `true`, `yes`, `on`, `0`, `false`, `no`, and `off` in any case.\
  `SERIAL_MCP_TRACE=off` now disables tracing; before, only `0`, `false`, and `no` did.
- Every tool description now opens with when to use the tool, and every property has a description. `serial.configure`,\
  `serial.set_dtr`, `serial.set_rts`, `serial.spec.register`, and `serial.spec.attach` carry `idempotentHint`, and\
  `serial.spec.register` and `serial.spec.attach` are no longer marked destructive, so clients that ask before\
  destructive tools stop asking for them.
- The schema defaults of `newline` on `serial.open` and `delimiter` on `serial.read_until` are now the real characters\
  (`\r\n` and `\n`) that the server uses, not their backslash spellings.
- The package's project URLs (homepage, repository, issues, changelog) now point to\
  <https://github.com/jonatsu/serial-mcp-server>.
- `serial.write` returns `write_aborted` with `bytes_written` when a write stops early or times out partway. A write\
  still queued when the connection closes returns `connection_closed`, and `serial.flush` with `output` or `both` also\
  discards queued writes.
- Releases are GitHub releases of this repository, with the wheel and source archive attached. Nothing is published to\
  PyPI or the MCP registry, whose `serial-mcp-server` entries remain upstream's, and `server.json` is removed.

### Fixed

- One Ctrl-C (SIGINT) now stops the server, which closes its connections and port logs and exits 0. Before, it\
  stayed up until the client also closed stdin, because the SDK read stdin in a thread that nothing could interrupt.
- A spec index (`.serial_mcp/index.json`) that cannot be read is reported as `index_corrupt` by the spec tools and\
  left untouched. Before, it read as empty, and the next `serial.spec.register` replaced it, losing every other\
  registration.
- In `SERIAL_MCP_MIRROR=rw` mode, input from the mirror terminal no longer stalls receiving. The mirror's reader thread\
  wrote that input to the port itself, so a slow write, or an MCP write holding the port, delayed device output and\
  could let the kernel buffer overflow. Each connection now has one writer thread that runs all writes in order.
- Errors while forwarding mirror input to the serial port are now logged instead of silently dropped.
- With `SERIAL_MCP_TOOL_SEPARATOR` set, tool descriptions, property descriptions, result hints, and error messages now\
  name the tools by their renamed names, such as `serial_spec_list`. Before, only the tool names changed, so the text\
  pointed agents at tools that did not exist.
- A cancelled `serial.open` always releases the port before the request ends. Before, a cancellation that arrived while\
  the port was opening left the port to garbage collection, and one that arrived during the cleanup of a failed open\
  could skip closing it.

## 0.1.3 - 2026-03-07

### Fixed

- Raise minimum `mcp` SDK dependency to >=1.23.0 to exclude versions with known CVEs (CVE-2025-53366, CVE-2025-53365,\
  CVE-2025-66416). These affect HTTP/SSE transport only — stdio servers were never vulnerable — but the wider range\
  allowed scanners to flag the package.

## 0.1.2 - 2026-03-04

### Added

- VS Code / Copilot setup instructions in README (`.vscode/mcp.json`)
- Cursor setup instructions in README (`.cursor/mcp.json`)
- `SERIAL_MCP_TOOL_SEPARATOR` env var — configurable separator for tool names (default `.`). Set to `_` for MCP clients\
  that reject dots in tool names (e.g. Cursor).

## 0.1.1 - 2026-02-25

### Fixed

- Accept string-typed numeric parameters in tool schemas (`"9600"` instead of `9600`). Some MCP clients serialize all\
  tool arguments as strings, which caused JSON Schema validation errors on `integer` and `number` fields. Affected\
  fields: `baudrate`, `bytesize`, `stopbits`, `timeout_ms`, `write_timeout_ms`, `nbytes`, `max_bytes`, `duration_ms`,\
  `k`, `n`.

## 0.1.0 - 2026-02-17

Initial release.

### Serial Core

- List available serial ports with device metadata (VID, PID, manufacturer, serial number)
- Open connections with configurable baud rate, byte size, parity, stop bits, timeout, and encoding
- Close connections, query connection status
- Read data with configurable byte count and timeout override
- Write data in text, hex, or base64 format, with optional newline append
- Line-oriented I/O: `serial.readline` and `serial.read_until` with custom delimiters
- Flush input/output buffers (or both)
- Control lines: set and pulse DTR/RTS (useful for hardware reset and boot mode entry)
- Duplicate port detection (rejects opening the same port twice)
- Graceful shutdown (closes all serial ports on exit)

### PTY Mirror

- Virtual clone ports via pseudo-terminals (`SERIAL_MCP_MIRROR=ro` or `rw`)
- External tools (screen, picocom, etc.) can attach to the same serial session
- Default symlink at `/tmp/serial-mcp0`, configurable via `SERIAL_MCP_MIRROR_LINK`
- macOS and Linux only

### Introspection

- `serial.connections.list` for recovering connection IDs and inspecting state

### Protocol Specs

- Markdown specs with YAML front-matter (`kind: serial-protocol`, `name`)
- Template generation, registration, indexing
- Attach specs to connections for agent reference
- Full-text search over spec content

### Tracing

- JSONL tracing of every tool call (in-memory ring buffer + file sink)
- Configurable payload logging with truncation
- `serial.trace.status` and `serial.trace.tail` for inspection

### Plugins

- User plugins in `.serial_mcp/plugins/` (single files or packages)
- Plugin contract: `TOOLS`, `HANDLERS`, optional `META` for device matching
- `SERIAL_MCP_PLUGINS` env var: `all` or comma-separated allowlist
- `serial.plugin.template` for generating plugin skeletons
- `serial.plugin.list` with metadata, `serial.plugin.load`, `serial.plugin.reload`
- Hot-reload without server restart

### Security

- Plugin path containment: `serial.plugin.load` rejects paths outside `.serial_mcp/plugins/`
- Spec path containment: `serial.spec.register` rejects paths outside the project directory
- Trace file always writes to `.serial_mcp/traces/trace.jsonl` (no configurable path)
- Symlink check on trace file path
- Input validation for hex/base64 write payloads

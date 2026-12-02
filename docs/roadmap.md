# Roadmap

This file lists unfinished work: defects, deferred features, accepted limits worth revisiting, and test gaps. Each\
item says what is missing and why it matters. When a plan takes an item up, link its implementation ledger here.\
Remove the item when its verified fix lands and the CHANGELOG records it. Add new follow-ups here rather than in a\
plan's execution record.

Sections are in priority order, and so are the items within each section: defects that users can hit come first, then\
security and operations, then features, test gaps, platforms, and internal structure and tooling. Place a new item by\
the same rule.

Most items were collected from the archived\
[pacing, logging, and script plan](plans/archive/pacing-logging-scripts-implementation-plan.md) and\
[script runner design](plans/archive/script-runner-design.md) on 10 October 2026. An item with another source names it.

## Fix list after the documentation overhaul

These items are queued for the work that follows the documentation overhaul, in this order. Each links to its entry\
below, which says what is wrong and why it matters; remove a line when its entry goes.

01. [Long command lines overwrite the mirrored terminal](#long-command-lines-overwrite-the-mirrored-terminal)
02. [Large read results](#large-read-results)
03. [Review the script support](#review-the-script-support)
04. [Terminal control sequences in the text log](#terminal-control-sequences-in-the-text-log)
05. [The command-line runner and server-only variables](#the-command-line-runner-and-server-only-variables)
06. [Demo plugin replies out of step](#demo-plugin-replies-out-of-step)
07. [Default write pacing](#default-write-pacing)
08. [Stable port names](#stable-port-names)
09. [Server version for the agent](#server-version-for-the-agent)
10. [Demo device end-to-end check](#demo-device-end-to-end-check)
11. [Limits scattered across modules](#limits-scattered-across-modules)
12. [Generate the tools reference](#generate-the-tools-reference)

## Defects

### Intermittent mirror transmit-log mismatch

One local integration run logged 4,303 mirror-input bytes where the harness expected 4,304. Received output matched\
the expected device replies, log formats agreed on received bytes, and no admission loss was reported. Earlier runs\
and the evidence-retaining recheck logged all expected input. The failed run's temporary files were removed, so the\
missing byte and cause remain unknown. Retain failed harness artifacts and locate the first transmit-byte mismatch\
before deciding whether input transport or log accounting needs a fix.

### Long command lines overwrite the mirrored terminal

The user reports that long command lines overwrite the current row through the mirror while direct serial access works.\
The symptom disappeared after the serial device rebooted, with no Minicom changes. The cause remains unconfirmed.\
The [open investigation](investigations/mirror-long-line-overwrite.md) records the working terminal state, local\
reproduction, hypotheses, and evidence needed on recurrence. Further hardware access requires fresh permission.

### An unbounded join in the script-run cleanup

When starting a run's watcher thread fails, the cleanup in `serial.script.run` waits for the runner without a limit.\
Bounding it needs a decision on releasing the connection's claim while the runner may still be running. From the\
[package layout plan](plans/archive/package-layout-implementation-plan.md).

### Shutdown limit and worker threads

`SHUTDOWN_LIMIT_SECONDS` (0.25 s) in `mcp/server.py` abandons `stop_connections` when it runs long, but AnyIO worker\
threads are not daemon threads, so the interpreter may still wait for it at exit. Not verified end to end. From the\
code comment review.

### Script termination still waits for blocking I/O

Script runtime checks can stop queued jobs and pacing pauses, but an active serial write or flush must settle before\
the run releases its connection. Synchronous file reads also finish before runtime checks resume. The run deadline\
therefore does not bound these operations. Investigate bounded I/O or safe interruption without releasing ownership\
while a writer can still touch the port.

### File-send counts after unexpected transport errors

A script file send records `bytes_written=0` on generic transport exceptions, even if earlier segments were accepted.\
Cooperative aborts retain their partial count. Preserve accepted-byte progress when a serial write or flush fails\
unexpectedly, so file-send events do not underreport completed work.

## Security and Operations

### Terminal control sequences in the text log

The `text` and `lines` log formats write device output as decoded text, control characters included. A getty or\
systemd can send terminal queries, such as `ESC[6n` and DCS `+q` requests, and printing such a log with `cat` makes the\
reader's terminal answer them into its own input; in the field report the terminal had to be killed. Tool results are\
JSON and safe. A sanitizing option for the text formats, which escapes control sequences visibly, would make the log\
safe to print.

### Log and result rotation

The server never deletes port logs or script result files, and a log never rotates, so a long-lived deployment fills\
its log directory; operators clean it by hand today. A design should set size caps per file and per directory and prune\
old files. It should also decide whether an operator can make the environment authoritative, because an agent can\
enable logging and choose formats on its own, and `jsonl` is about four times the size of the raw bytes. The\
collision-free names stop after 1,000 files with the same timestamp prefix.

### Spec registration reads any project file

`serial.spec.register` reads any file under the project root that has valid front matter and returns its content. If\
the agent should read nothing outside the data directories, this channel needs its own review.

### Default data directory

The default log directory, `<spec root>/logs/`, can sit inside another project's tree, where `.gitignore` does not\
cover it. A per-user state directory would avoid that.

### Directory modes

Creating a log directory sets mode `0700` only on the last directory it creates and never tightens an existing one.\
File contents stay private, because files are created `0600`.

## Features That Need a Design

### MCP Python SDK 2

`pyproject.toml` caps `mcp` below 2, and the SDK's own guidance recommends that cap for projects not yet ported.\
Version 2 (July 2026) removes the low-level server's `list_tools` and `call_tool` decorators and\
`server.request_context`, so `mcp/server.py` needs a port to the `on_list_tools` and `on_call_tool` constructor\
handlers. A handler exception no longer becomes an error result the agent sees, and model fields are snake_case for\
attribute access. Under protocol revision 2026-07-28, a `tools/list_changed` notification reaches only clients that\
subscribed, which changes how `serial.plugin.load` tells the client. `plugin_api` re-exports `Tool` and\
`ToolAnnotations`, so their snake_case attributes are a breaking change for plugins and need a minor release. Version 1\
receives only critical and security fixes, and only in its newest release.

### Review the script support

The script language, its runner, and `serial_mcp_script` have not been reviewed as a whole since they landed, and it is\
not settled that their design serves the repeatable-sessions goal in [goals](goals.md) well. A review should judge the\
language, the runner's ownership of the connection, the limits listed under Defects, and the limitations that [the\
script reference](reference/scripts.md#limitations) states, then decide what to keep, change, or drop. One trap to\
weigh: with `@prompt` enabled, the wait after a command consumes its output, so the obvious script `@prompt "> "`,\
`ping`, `@expect pong` times out, and checking output needs prompt waits off.

A field report from two months of U-Boot and Linux console work (September to November 2026) adds these traps. Quotes\
are syntax in `@expect` but literal text in `@send` and `@sendline`, so `@sendline "help"` sends the quotes; on a\
U-Boot hush shell a stray quote opens a continuation prompt, and every later expect times out. The reference states\
the rule, but the inconsistency still costs runs; one quoting rule for every directive, or a parse error for a quoted\
`@send` argument, would remove it. `@sendline` with no argument is an error, though a bare newline is the usual way to\
wake a prompt. An `@expect` after a command can match the command's echo, and the workaround of splitting the marker\
(`echo CHK""-DONE`) is boilerplate that a `@run` directive, which sends a line and skips its echo, could replace.\
`wait_ms` stops at 60 s, so a longer script needs `serial.script.status` polling.

### Large read results

A read that drains a boot log returns everything up to `max_bytes` (at most 1 MiB) as one string. In the field report,\
`serial.read_until` with the delimiter `login:` returned 57,000 to 110,000 characters fifteen times, the client\
refused each result as too large, and the agent needed only the last few hundred bytes. After a reboot the whole boot\
output also sits in the buffer ahead of the next command, so draining it runs into the same limit. `serial.flush`\
discards the input buffer, but it reports no byte count, and the read tools' descriptions do not point to it. A\
design should decide on a tail-only or discard mode for the reads, which keeps the full stream in the port log, and\
whether each result should report its position in the port log so the caller can read the range from there.

### Default write pacing

Pacing is off by default. On a target whose UART overruns, a long unpaced line loses characters, and the field report\
saw lines of 198 to 217 bytes lose characters until `inter_char_delay_ms: 8` was set. A conservative default, or\
pacing remembered per port or per spec, would prevent the loss at the cost of slower writes to devices that need none.

### Stable port names

A USB adapter can come back under another name, such as `/dev/ttyACM1` after `/dev/ttyACM0`, and the field report\
opened the wrong port twice. `serial.open` accepts a `/dev/serial/by-id/` path, but `serial.list_ports` does not show\
it next to each port. Listing that path, or letting `serial.open` match a USB serial number, would avoid the mix-up.

### Server version for the agent

A client keeps the tool list of the server version it started, and nothing the agent sees tells it the installed\
server is newer. The version reaches the client only in the MCP handshake. Reporting it in a tool result, such as\
`serial.connections.list` or `serial.open`, would let the agent notice the mismatch and ask for a restart.

### Network serial ports

`serial.open` takes only local device paths, so a port served over the network, such as one exported by ser2net with\
RFC 2217 or as a raw `socket://` stream, cannot be used. pyserial opens these through `serial_for_url`. A design should\
decide how the mirror, control lines, and `exclusive` behave on such a port, and how the agent is kept to the hosts the\
operator allows.

### The command-line runner and server-only variables

`serial_mcp_script` validates every `SERIAL_MCP_*` variable but uses only the data, file, log-format, and script\
settings (`cli.py`). An invalid server-only value, such as `SERIAL_MCP_MIRROR`, stops it with exit status 2,\
`SERIAL_MCP_LOG_LEVEL` has no effect on it, and it records a port log whatever `SERIAL_MCP_LOG` says. Decide which\
variables the command honours, and validate only those.

### Demo plugin replies out of step

The demo plugin reads up to the first `> ` prompt, so the boot banner left in the buffer answers the first command, and\
a failed read leaves a reply that the next command then receives. Clearing the buffer before each command would fix the\
reference example; whether plugins need a helper for it is the design question. The demo plugin and the example in\
[Use plugins](how-to/use-plugins.md) also read `reply["data"]` without checking `ok`, so a failed read surfaces as a\
confusing `not_found`.

### A cleanup block for scripts

A failed run leaves the device where the failure happened. A `@finally` section would run cleanup steps on every exit;\
until then, a CI job can run a separate reset script.

### Mirror input in script results

Operator input through a read/write mirror reaches the device mid-run and can change the outcome. The port log records\
it with source `mirror`, but the result does not flag it.

### Encoding checks at parse time

Text that the connection's encoding cannot encode is found only when its step runs, because the parser takes no\
encoding.

## Test Coverage

### Demo device end-to-end check

No automated check shows that the demo device's spec and plugin work together against\
`examples/demo-device/pty_server.py`, which is the success signal of the device-knowledge goal in\
[goals](goals.md). An integration scenario should register and attach the spec, load the plugin, and run its tools.

### Path confinement layers

On Linux, the later `/proc` check and the check on the open handle repeat the earlier refusals with the same message,\
so removing one protection does not fail a test. Tests should isolate each layer.

### Wall-clock bounds

No test bounds the shutdown time (0.25 s), the `serial.send_file` delay, the file-mode check under a restrictive umask,\
or the runner's one-wake polling.

### Behavior pinned only indirectly

The final conformance review of the script work listed behavior that no test pins directly: the five-second held-cancel\
wait and claim release, the plugin path through `handle_write`, consumption at runner level, `window_overflow` in the\
result, the end-of-stream branch inside a wait, `O_NOFOLLOW` and `O_EXCL` in `open_exclusive` (masked by the\
symbolic-link pre-check), a strictly increasing `t` in the log, the 500 ms idle default, the top-level fields of\
`serial.script.status`, repeated `--var`, exit status 2 for a run that ends cancelled without an interrupt, a flush\
that cancels a running paced job, `serial.close` during a paced write at handler level, and signalling every thread\
before joining.

## Platform Support

### Windows

The suite has never run on Windows, and CI does not test it. The `serial.send_file` confinement checks rely on stable\
inodes and `/proc`, so they are weaker there and untested.

## Internal Structure and Tooling

### Limits scattered across modules

Fixed limits and defaults, such as the 1 MiB read cap in `mcp/tools/io.py`, the mirror's output limit in\
`port/mirror.py`, the port log's admission limits in `portlog/log.py`, and the pulse cap in `mcp/tools/lines.py`, are\
module constants spread across the package rather than kept in one place. The documentation repeats many of them by\
hand and has drifted from several. Collecting them in one module would let one reference page list them and a test\
keep that page true.

### Generate the tools reference

[The tools reference](reference/tools.md) restates every tool's schema by hand, and drifted from the code in several\
places before the documentation overhaul. Generating its argument tables from the `Tool(...)` definitions, or a test\
that compares them, would keep it true. The existing tests check only that the variable and directive names match.

### Write jobs below the MCP layer

`run_write_job` and the write-duration check live in `mcp/`. A non-MCP caller, such as the command-line runner, would\
need them moved down; nothing needs that today. From the\
[package layout plan](plans/archive/package-layout-implementation-plan.md).

### Hook and Ruff updates

Dependabot updates `uv.lock` only within the ranges in `pyproject.toml` (`versioning-strategy: lockfile-only`), so it\
never moves the exact `ruff==0.17.0` pin, and the hook revisions in `.pre-commit-config.yaml` are outside its reach.\
Ruff and the hooks therefore stay where they are until someone updates them. A monthly scheduled workflow could run\
`pre-commit autoupdate` and open a pull request; when it moves ruff-pre-commit, the same change must raise the `ruff`\
pin in the `dev` group and relock. Until then, run `pre-commit autoupdate` by hand now and then, keeping betterleaks on\
its stable major as its comment says.

# Script Runner Design

The script runner executes a text file of device input and output checks against an open serial connection and reports\
pass or fail. This document explains why the engine in `serial_mcp_server/script/` works as it does. [The script\
reference](../reference/scripts.md) owns the language, the result keys, and the exit statuses, and\
[Internals](internals.md) places the engine among the package layers.

## 1. Introduction and Goals

### 1.1 Purpose and scope

A test author writes a plain text file that drives a device's serial console: lines to send, output to wait for, and\
output that means failure. The runner executes that file against an open connection and reports pass or fail, with the\
step that failed and the output around it. An agent starts, checks, and cancels runs through MCP tools. A CI job runs\
the same file without an agent through the `serial_mcp_script` command, whose exit status reports the outcome. This\
serves the project goal of [repeatable sessions](../goals.md).

Scripts are linear console sessions: boot-loader checks, shell smoke tests, and flashing sequences with expected\
messages. Branching, loops, includes, and multi-port scripts are out of scope. The agent and the device plugins already\
cover logic that needs them.

### 1.2 Quality goals

| Priority | Quality | Scenario |
| -- | -- | -- |
| 1 | Reproducible result | The same script against a device that answers the same way yields the same outcome and the same failing line. |
| 2 | Safe to hand over | A script cannot run shell commands, read files outside one directory, or send anything before it parses completely. |
| 3 | Diagnosable failure | A failed run names the script line, the reason, and the device output that preceded the failure. |
| 4 | Same engine twice | The MCP tools and the command-line runner execute a script through the same code and report the same result structure. |
| 5 | Server stays live | A running script never blocks other tool calls, including reads, status, cancel, and other connections. |

## 2. Architecture Constraints

| Constraint | Implication |
| -- | -- |
| Only `config.py` reads the environment. | Script limits and directories are `Settings` fields. The command loads only the fields a run needs, so a server-only variable cannot stop it. |
| Imports follow the package layers. | `script/` and `cli.py` import nothing from `mcp/`, so the command runs without the server. |
| Tests never open a real serial device. | The engine depends on the `PortSession` protocol, which a test can implement with a fake. |
| A serial port has one owner at a time. | The command and the MCP server cannot run against the same port at once (see [Deployment View](#7-deployment-view)). |
| Writes go through the connection's `SerialWriter`, and received bytes pass `ReaderThread._deliver`. | The runner writes through the writer and reads through a subscription on the reader. |
| Patterns use the `regex` package, a runtime dependency. | Pattern searches have a time limit (see [Matching model](#82-matching-model)). |

## 3. Context and Scope

```mermaid
flowchart LR
    Agent[Agent via MCP client] -->|serial.script.run, status, cancel| Server[Serial MCP server]
    CI[CI job] -->|serial_mcp_script command| CLI[Command-line runner]
    Server --> Engine[Script engine]
    CLI --> Engine
    Engine <-->|bytes| Device[(Device on serial port)]
    Engine -->|reads| Scripts[(Scripts directory)]
    Engine -->|reads| Files[(Files directory)]
    Engine -->|writes| Results[(Result files and port logs)]
    Operator[Operator in mirror terminal] -.->|rw mirror input| Device
```

| Participant | Exchange |
| -- | -- |
| Agent | Starts a run from a script path or inline source, polls status, cancels, and lists scripts. |
| CI job | Runs the command with a port, a script, and variables, then reads the exit status and the result file. |
| Device | Receives sent lines and control-line changes. Its output is matched and logged. |
| Scripts directory | `SERIAL_MCP_SCRIPTS_DIR`. The only place the MCP tools load scripts from. |
| Files directory | `SERIAL_MCP_FILES_DIR`. `@send_file` resolves paths inside it. |
| Result files and port logs | Written to `SERIAL_MCP_LOG_DIR`. |
| Operator | May type into a read/write mirror during a run. That input reaches the device and the port log. |

The [configuration reference](../reference/configuration.md) gives the defaults and the data directory they sit under.

## 4. Solution Strategy

| Goal | Approach |
| -- | -- |
| Reproducible result | Linear scripts with explicit timeouts. An expect consumes output through its match, so one occurrence satisfies one wait. |
| Safe to hand over | The parser validates the whole script before a byte is sent. The language has no shell, no include, and confined directories. |
| Diagnosable failure | Each step records its outcome. A failure keeps the line, the reason, and the newest unconsumed output. |
| Same engine twice | The engine depends on `PortSession`, and one adapter, `ConnectionSession`, serves both callers. |
| Server stays live | Each run executes on its own daemon thread. Tools only start, inspect, and signal it. |

## 5. Building Block View

### 5.1 Overall structure

```mermaid
flowchart TB
    subgraph engine [serial_mcp_server/script]
        Parser[parse and DIRECTIVES]
        Runner[ScriptRunner]
        Matcher[OutputMatcher]
        Results[RunResult and result file]
        Session[PortSession protocol]
        ConnSession[ConnectionSession]
    end
    Tools[mcp/tools/script.py] --> Parser
    Tools --> Jobs[ScriptJobs in mcp/state.py]
    Jobs --> Runner
    CLI[cli.py] --> Parser
    CLI --> Runner
    Runner --> Matcher
    Runner --> Session
    Runner --> Results
    ConnSession -.implements.-> Session
    ConnSession --> Writer[SerialWriter]
    ConnSession --> LogSlot[PortLogSlot]
    Reader[ReaderThread] -->|received bytes| Matcher
```

The engine package has no MCP import. The MCP layer adds the job registry and the tools. The command adds argument\
handling, progress lines, and exit statuses. Both callers adapt a connection with the same `ConnectionSession`.\
`serial.open` and the command both build the port's writer, reader, and log slot with `open_port_stack` in\
`port/stack.py`.

| Component | Responsibility |
| -- | -- |
| `parse` and `DIRECTIVES` | `parse` turns source text, variables, the files directory, and the connection's encoding into a `Script` of validated steps, or raises `ScriptSyntaxError` with every error and its line. `DIRECTIVES` is the one list of directives: the parser dispatches on it, and `serial.script.template` renders it. |
| `ScriptRunner` | Executes the steps in order on its own thread, enforces timeouts, fail patterns, and the run limit, honors cancel, and calls a completion callback. `snapshot()` reports status without waiting. |
| `OutputMatcher` | Holds the decoded device output a run has received. The reader thread feeds it, and the runner thread searches it. |
| `PortSession` | The engine's only route to a port (see [Port session interface](#52-port-session-interface)). |
| `ConnectionSession` | Adapts a managed `SerialConnection` to `PortSession`. It never imports `mcp`. |
| `RunResult` and `results.py` | Hold the run's outcome, step records, and failure detail, and create and write the result file. |
| `ScriptJobs` | Tracks each connection's claim, the active runs, and the finished runs the server still reports. |
| Script tools | The `serial.script.*` handlers in `mcp/tools/script.py`. [The tools reference](../reference/tools.md#scripts) owns their schemas. |
| `cli.py` | The `serial_mcp_script` command: opens a port, runs one script, writes the result, and exits. |

### 5.2 Port session interface

`PortSession` offers `write` and `send_file`, which submit to the connection's `SerialWriter` and block until the job\
ends. It also offers `set_line` for DTR and RTS, `log_event`, which does nothing when no port log is active, and\
`subscribe`, which registers a matcher with the reader and returns the function that removes it. The `newline` and\
`encoding` attributes hold the connection's values when the run was built.

Both write calls take a `check_runtime` callback. While a write waits, the adapter calls it every 50 ms on the runner's\
thread. The callback does not raise: it latches a failure by setting the run's stop event. The adapter then removes a\
queued job, or sets a running job's cancel event so the writer stops between segments or during a pacing pause. It\
returns only after the writer job has settled, so the run holds its claim until no serial call is active.

## 6. Runtime View

### 6.1 A run started by the agent

```mermaid
sequenceDiagram
    participant A as Agent
    participant T as Script tools
    participant J as ScriptJobs
    participant R as ScriptRunner
    participant M as OutputMatcher
    participant S as ConnectionSession
    A->>T: serial.script.run(path, vars)
    T->>T: parse (errors return here, nothing sent)
    T->>J: claim connection
    T->>T: start port log if requested and none is active
    T->>J: start(run, cleanup)
    J->>R: start thread with a completion callback
    T-->>A: run_id, state running
    R->>S: subscribe(M), log_event(script_start)
    loop each step
        R->>S: write line
        R->>M: wait for prompt or pattern
    end
    R->>S: log_event(script_end), unsubscribe
    R->>R: write result file
    R->>J: callback: close the log this run started, release claim, keep result
    A->>T: serial.script.status(run_id)
    T-->>A: state, result, log paths
```

1. The tool loads the script from inline `source` or from a file confined to the scripts directory, then parses it with\
   the variables, the files directory, and the connection's encoding. A syntax error, an undefined variable, an\
   unencodable text, or an unresolvable `@send_file` path returns `invalid_params` with every error and its line.\
   Nothing is sent.
2. `ScriptJobs.claim` gives the run its connection, or the tool returns `script_running`. From here the write tools\
   return `script_running` too (see [Safety boundaries](#84-safety-boundaries)).
3. When `log` is true, the default, and the connection has no port log, the tool starts one and closes it when the run\
   ends. A log that was already active keeps running.
4. `ScriptJobs.start` starts the runner thread with a callback. If anything fails before that, such as the log not\
   starting or the connection closing, the tool releases the claim without a run.
5. The runner subscribes its matcher and writes a `script_start` event with the script name and its SHA-256. Output\
   that arrived before the subscription is not visible to the run.
6. Each step runs in order. After the last, the runner writes `script_end`, removes the subscription, and writes the\
   result file.
7. The runner's own thread then calls the callback, even when the run raised. It closes the port log the run started,\
   releases the claim, and keeps the result.

With `wait_ms`, the tool waits up to that long for the runner and its callback, and answers with the full status.\
`serial.script.status` waits up to five seconds when it finds a run whose runner has finished but whose callback has\
not, so a status call after the end carries the result and the log paths.

### 6.2 A failing expect

For `@expect "Bytes transferred" --timeout 60s`, the runner waits on the matcher and searches its window after each\
wake. When sixty seconds pass without a match, the step's outcome becomes `timeout`, the run's state becomes `failed`,\
and the failure records the line, the step text, the reason, and the newest unconsumed output. The remaining steps do\
not run, and teardown proceeds as in [a run started by the agent](#61-a-run-started-by-the-agent).

A fail pattern that matches ends the run the same way with the reason `fail_pattern` and the matched text. The runner\
checks fail patterns on every wake, between steps, and during write waits. A failed run leaves the device where the\
failure happened. The roadmap tracks [a cleanup block](../roadmap.md#a-cleanup-block-for-scripts).

### 6.3 Cancel

A run has one stop cause and one stop event. The first cause recorded wins, whether it is a cancel, a fail pattern, or\
a pattern timeout. `serial.script.cancel` calls `ScriptRunner.cancel()`, which records the cause, sets the event, and\
interrupts the matcher to wake any waiter. The tool then waits, off the event loop, for the runner thread to finish.\
[The fixed limits](../reference/configuration.md#fixed-limits) give the wait.

Every wait in the runner ends when the stop event is set. Expect and `@sleep` wait on the matcher's condition. A queued\
write is removed, and a running write stops between segments or during a pacing pause. A serial call already blocked in\
the operating system must return first. The roadmap tracks [that\
limit](../roadmap.md#script-termination-still-waits-for-blocking-io). A pattern search in flight cannot be interrupted\
either, but it ends within its time limit, and a cancel that arrived during the search outranks the search's timeout.

If the runner is still alive when the wait ends, the tool answers with `cancel_requested: true`. The run keeps its\
claim until the runner thread returns, then ends `cancelled` and releases it.

### 6.4 Connection closed or device lost

`serial.close` cancels an active run as in [Cancel](#63-cancel) and waits for it, bounded, before it stops the\
connection. If the runner outlives the wait, the stopped writer makes its next write fail with `WriterClosed`, and the\
run ends `cancelled` with the reason `writer_closed`. A write that fails with a serial error ends the run `errored`\
with the cause.

When the reader thread stops after repeated errors, it closes each subscriber. The matcher records the end of the\
stream and wakes the runner, which ends the run `errored` with the reason `end_of_stream`. A subscriber that raises\
inside `feed` is removed and closed with its error, which ends its run the same way instead of letting it time out with\
a misleading reason.

Server shutdown cancels every active run without waiting for it, then stops the connections. [Stopping connections and\
exiting](internals.md#stopping-connections-and-exiting) describes the stop and how a run finishes on its runner's\
thread.

### 6.5 A CI run

```bash
serial_mcp_script tests/uboot-smoke.serial --port /dev/ttyUSB0 --baud 115200 \
  --var SERVER_IP=192.0.2.1 --var IMAGE=fitImage --result build/uboot-smoke.json
```

The command loads its settings, then reads and parses the script before it opens the port, so a script error never\
touches the device. It opens the port with an exclusive lock, builds the stack with `open_port_stack`, adapts it with\
`ConnectionSession`, and starts the runner. The main thread prints the current step to standard error until the run\
ends. It then prints a summary, releases the port, and exits.

Exit status 1 means only that the script failed: an expect timed out, a fail pattern matched, or the run reached its\
time limit. A usage error, a parse error, a port that cannot be opened, an existing `--result` file, an errored run,\
and an unexpected exception all give 2, so a CI job can tell a failing test from a broken setup. Ctrl-C cancels the\
run, waits for it, bounded, releases the port, and exits 130. SIGTERM takes the same path and exits 143, unless the\
command inherited SIGTERM as ignored. [The exit status table](../reference/scripts.md#exit-status) lists every case.

## 7. Deployment View

The engine runs inside whichever process owns the port. In the MCP server, each run adds one daemon thread beside the\
connection's reader and writer threads. The command is a separate process with the same threads for one connection.

Because a serial port has one owner, a CI job must not run the command against a port the MCP server holds open. The\
command opens the port with an exclusive lock, so the open fails, and the command exits 2, when the other holder also\
took an exclusive lock. The operating system lets a plain open share the port, so the lock cannot stop a holder that\
did not ask for one.

## 8. Crosscutting Concepts

### 8.1 Script language

A script is UTF-8 text, read line by line. The reference lists the [lines and\
directives](../reference/scripts.md#lines). These choices shape them.

A line that is not blank, a comment, or a directive is a bare line, and the runner sends it exactly as written, leading\
whitespace included. A directive needs `@` in column zero, so an indented `@expect` is sent as text, and `@@text` sends\
`@text`.

Directives split into two kinds by what their argument is. `@send`, `@sendline`, `@sendhex`, `@newline`, and `@mark`\
take the rest of the line as one argument, because that text goes to the device or the log and quoting would change it.\
The others split their arguments with `shlex` in POSIX mode, so quotes group words. In all of them but `@sendhex`, a\
pair of matching quotes that wraps the whole text is removed when the quote character appears nowhere else in it.

Variables are written `{{NAME}}`. The parser substitutes them after splitting arguments, so a value with spaces or\
quotes stays one argument. Text directives decode escapes before substitution, so a backslash in a value stays literal.\
Inside a pattern, the value is inserted with `regex.escape`, so it matches literally. An undefined name is a parse\
error, and `${...}` is left alone because U-Boot and shells use it themselves.

A duration is a number with a unit. A bare number is a syntax error because a missing unit is ambiguous. The settings\
`@pacing`, `@newline`, `@timeout`, `@prompt`, `@echo`, and `@fail_on` last until the run ends and never change the\
connection's configuration.

The parser checks everything it can without the device: syntax, variables, pattern compilation, durations, pacing\
ranges, whether the connection's encoding can encode the text to send, and whether each `@send_file` path resolves to a\
file inside the files directory. The first comment line is the script's description in `serial.script.list`.

### 8.2 Matching model

The matcher holds the device output received since the run subscribed. It decodes the bytes with the connection's\
encoding through an incremental decoder with `errors="replace"`, so a character split between two chunks is held until\
it completes. A cursor marks the start of unconsumed output. `@expect` and the prompt wait search from the cursor, and\
a match moves the cursor past its end, so the same output cannot satisfy two waits. This follows pexpect, where a match\
keeps only the output after it buffered for the next `expect()` ([pexpect 4.9\
`expect.py`](https://raw.githubusercontent.com/pexpect/pexpect/4.9/pexpect/expect.py)).

Patterns are [`regex`](https://pypi.org/project/regex/) patterns in its default mode, which accepts `re` syntax.\
Authors set flags inline, as in `(?i)`. The parser compiles each pattern with the same engine, so a pattern that parses\
also compiles in the runner.

A prompt wait removes only the prompt. The command's output before it stays at the start of the window, so an `@expect`\
after the command finds it. The runner drops that held output the next time it sends, so a later expect cannot match an\
earlier command's reply.

With `@echo on`, each bare line and `@sendline` first waits, with the current timeout, for the echo of the sent text\
and consumes it. The `@expect` that follows then sees only the reply. A missing echo fails the run with the reason\
`timeout` and a detail that names the line.

`OutputMatcher.feed` runs on the reader thread, so it only decodes, appends, and notifies. It never evaluates a\
pattern. The runner thread checks fail patterns whenever it wakes, over the output received since its last check plus\
the 256 characters before it, so a pattern split across two chunks still matches. A match longer than that overlap that\
straddles two checks can be missed. Fail patterns see all output, consumed or not, and a new pattern sees only output\
that arrives after its directive. A slow pattern can therefore delay only its own run, never receiving or the mirror.

Every search calls `search(text, timeout=limit, concurrent=True)`. The limit is `SERIAL_MCP_SCRIPT_PATTERN_SECONDS`,\
two seconds by default. When it passes, the engine stops the match and the run ends `errored` with the reason\
`regex_timeout`. The failure detail names the line of the pattern and not the pattern, because a pattern holds expanded\
variable values and a result must not repeat them. `concurrent=True` releases the interpreter lock during the match, so\
a slow search does not freeze the event loop, the readers, or a cancel. It cannot be interrupted, so a cancel can wait\
up to the limit.

The window keeps at most 1 048 576 characters of unconsumed text. Past that, the oldest text is dropped, which can\
lose an earlier match, and the result records the count as `window_overflow`. The limit keeps a long silent expect\
from growing memory.

### 8.3 Run states and results

```mermaid
stateDiagram-v2
    [*] --> running: parsed and claimed
    running --> passed: last step done
    running --> failed: timeout, fail pattern, or max duration
    running --> errored: regex timeout, end of stream, serial or file error
    running --> cancelled: cancel, close, or writer closed
    passed --> [*]
    failed --> [*]
    errored --> [*]
    cancelled --> [*]
```

A parse error never creates a run, and the first failure ends a run. [How a run\
ends](../reference/scripts.md#how-a-run-ends) lists each state's reasons.

A run that lasts longer than `SERIAL_MCP_SCRIPT_MAX_SECONDS` fails with the reason `max_duration`. The runner checks\
the limit between steps, while it waits on the matcher, and every 50 ms while it waits for a write. Because the limit\
bounds a script's writes, they skip the separate estimate cap that `serial.write` has.

The result file is `serial-mcp-script-<YYYYMMDD>-<HHMM>[-n].json`, created with mode `0600` in the log directory and\
numbered like port logs. The command's `--result` path replaces that name, and the file is created exclusively, so an\
existing result is never overwritten. [The run result](../reference/scripts.md#run-result) lists its keys.\
`serial.script.status` returns the same structure while the server still holds the run, and the failure carries the\
newest unconsumed output, at most 2048 characters. The server keeps a bounded number of finished runs, and [the fixed\
limits](../reference/configuration.md#fixed-limits) give it.

Step text in results and status is the script's source text before substitution, so it shows `{{SERVER_IP}}` and not\
the address, and variable values never appear in the variable list. Device output is recorded as received. When the\
device echoes or prints a value, the output tail and the matched text contain it, as the port log does.

### 8.4 Safety boundaries

The language has no shell escape, no include, and no file access except `@send_file` from the files directory. The MCP\
tools load scripts only from the scripts directory or from inline `source`. A script file and a `@send_file` file go\
through the confined-file checks, so a path or a symbolic link cannot leave its directory. An inline script can do\
nothing that a sequence of `serial.write` calls could not.

The command runs with the operator's authority and accepts any script path, but `@send_file` still resolves inside the\
files directory, `--files-dir` or `SERIAL_MCP_FILES_DIR`. Variable values reach the device and the port log, which is\
created with mode `0600`.

While a run is active, the connection rejects `serial.write`, `serial.send_file`, `serial.configure`, `serial.flush`,\
`serial.set_dtr`, `serial.set_rts`, `serial.pulse_dtr`, `serial.pulse_rts`, `serial.log.start`, and `serial.log.stop`\
with the error code `script_running`, whose message names the run. Reads, `serial.connection_status`,\
`serial.log.mark`, and `serial.log.status` still work, and a second `serial.script.run` on the connection returns\
`script_running`. The mirror forwards operator input without checking for a run, so input typed during a run reaches\
the device and can change the outcome. The port log marks it with the source `mirror`, and the roadmap tracks [flagging\
it in the result](../roadmap.md#mirror-input-in-script-results).

Port logs and result files accumulate until an operator removes them. The roadmap tracks\
[rotation](../roadmap.md#log-and-result-rotation).

## 9. Architecture Decisions

### Bare lines are sent, and directives start with `@`

Writing a session as the console shows it keeps scripts readable. Explicit directives only would need `sendline` on\
every sent line, which buries the session. YAML steps are noisy to write and to diff for console sessions.

### A pair of quotes wrapping a text is removed

A rest-of-line text such as `@sendline "help"` sends `help`. Sending the quotes as written was rejected because a stray\
quote opened a continuation prompt in U-Boot's shell, and every later step then timed out. Quotes that do not wrap the\
whole text, as in `echo "hi"`, are still sent as written.

### Variables are `{{NAME}}`, and undefined names fail parsing

`${NAME}` was rejected because U-Boot and shells use it, so `tftpboot ${loadaddr}` would be rewritten before it reached\
the device.

### Everything checkable is checked before the first byte

The parser also rejects text the connection's encoding cannot encode. Checking it when the step runs was rejected\
because that stopped a run midway, after earlier steps had reached the device.

### The matcher subscribes at the reader's delivery point and keeps its own window

Matching on the connection's `SerialBuffer` was rejected because agent reads would steal output from a running expect,\
and the outcome would depend on timing.

### A prompt wait keeps the command's output

Consuming the reply together with the prompt was rejected because the obvious script, `@prompt "> "`, `ping`,\
`@expect pong`, then timed out.

### Echo consumption is opt-in with `@echo on`

Consuming the echo on every send was rejected because a device that does not echo, or that rewrites the line as it\
echoes it, as a shell does when it wraps a long line, would fail every send. Without `@echo`, an expect can match the\
echo of its own command, so authors anchor expects on output the echo cannot contain.

### Patterns use `regex`, and each search has a time limit and releases the interpreter lock

A `re` match holds the interpreter lock for its whole length and has no timeout, so one pattern that backtracks without\
end would freeze the server. A signal-based limit was rejected because Python runs signal handlers only on the main\
thread, and the runner is never on it. A child process per run that is killed at the limit was rejected because it adds\
a process lifecycle, a wire protocol, and orphan handling for what the library already does. Screening for nested\
quantifiers was rejected because it misses ambiguous alternations.

### Patterns match decoded text

Byte patterns were rejected because they are harder to write for console output. Binary protocols belong in plugins,\
and `@sendhex` covers raw sends.

### Scripts are linear

Branches, loops, labels, and includes were rejected. minicom's runscript offers `goto`, `gosub`, and `if`\
([runscript(1)](https://manpages.debian.org/unstable/minicom/runscript.1.en.html)), and control flow makes results\
harder to reproduce and review. The agent and the plugins hold the logic.

### A run executes in the background and the agent polls

One blocking tool call was rejected because client request timeouts end long runs. MCP tasks were rejected because\
revision 2026-07-28 of the protocol moved the experimental feature out of the core into the\
`io.modelcontextprotocol/tasks` extension\
([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)). Progress notifications alone were\
rejected because they still need a blocking call and a client token. The agent polls `serial.script.status`, with an\
optional `wait_ms`.

### A run owns its connection's writes and control lines

Reads and the mirror stay open. Letting agent writes interleave was rejected because the agent could break a test\
mid-run.

### A run starts a port log unless it passes `log: false`

Following `SERIAL_MCP_LOG` was rejected because a failed test would often have no device output to read.

### The engine is an MCP-independent library with its own command

An MCP-only runner was rejected because CI would then need an agent to run tests.

### A run finishes on its runner's thread

`ScriptRunner.start(on_finish=...)` calls the callback that closes the run's log and releases its claim, from the\
runner's own thread. A separate watcher thread was rejected because it could fail to start, and its cleanup then waited\
for the runner without a limit. Releasing the claim before the runner stops was rejected because a second run could\
then write to the device while the first still does.

## 12. Glossary

| Term | Meaning |
| -- | -- |
| Script | A text file or inline source in the language described under Script language. |
| Bare line | A script line that is not blank, a comment, or a directive. The runner sends it to the device. |
| Directive | A script line starting with `@` that the runner interprets. |
| Step | One bare line or directive, executed in order and recorded in the result. |
| Run | One execution of a script on one connection, identified by `run_id`. |
| Matcher window | The device output a run has received and not yet consumed. |
| Cursor | The start of unconsumed output in the matcher window. |
| Held output | The command output a prompt wait leaves at the start of the window until the next send. |
| Fail pattern | A pattern that fails the run whenever it appears in output. |
| Claim | A run's exclusive hold on its connection's writes and control lines. |

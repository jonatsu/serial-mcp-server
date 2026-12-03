# Server Shutdown Design

This document covers how the MCP server (`serial_mcp` or `python -m serial_mcp_server`) ends: what ends it, and how\
each path reaches a clean exit. How the connections stop once the exit begins is in\
[Internals](internals.md#stopping-connections-and-exiting).

## 1. Introduction and Goals

An MCP client ends the server in one of two ways. It closes the server's stdin, or the operator presses Ctrl-C, which\
sends SIGINT (the interrupt signal). Both paths end the server cleanly: serving stops, in-flight tool calls are\
cancelled, the connections stop, the trace file closes, and the process exits with status 0 and no traceback.

One SIGINT must be enough, even while the client keeps stdin open. An operator should not have to close stdin or send\
a second signal to end an idle server.

## 2. Architecture Constraints

- Async code uses AnyIO. A blocking call chooses what cancellation does to it, as\
  [Internals](internals.md#blocking-calls-and-cancellation) describes.
- Exit must not depend on the client. A thread blocked reading stdin cannot be cancelled, so the server's exit must\
  never wait for that thread.
- The server keeps the SDK's stdio transport. Only the transport's stdin object is replaced.
- The server keeps the SIGINT disposition it inherits. Its one handler of its own forwards SIGTERM to the runner's\
  SIGINT handler, as section 9 describes.

## 3. Context and Scope

The table lists every event that ends the server and what each does. The `serial_mcp_script` command handles Ctrl-C\
itself; see [Script runner](script-runner.md).

| Event | What happens |
| -- | -- |
| The client closes stdin | Serving ends. The shutdown runs and the process exits with status 0. |
| Reading stdin fails, such as with EIO when the terminal goes away | The same as a closed stdin: serving ends and the process exits with status 0. A partial line still unread is dropped. |
| The first SIGINT, with the Python default handler in place | The runner cancels serving. The shutdown runs and the process exits with status 0. |
| SIGINT, when the process inherited it as ignored | Nothing happens. The server keeps serving. |
| Stopping the connections outlasts the exit deadline | When the deadline passes, the process ends at once with status 1. |
| A second SIGINT while the connections stop | It interrupts the shutdown, and the exit deadline keeps running. A stop that finishes in time exits with status 0; a stuck one ends at the deadline with status 1. |
| SIGTERM | The same as SIGINT: the first one runs the shutdown and the process exits with status 0. A SIGTERM inherited as ignored stays ignored. When SIGINT was inherited as ignored, SIGTERM ends the process at once. |
| Any other signal, such as SIGHUP | The default action ends the process at once. The shutdown does not run. |

## 4. Solution Strategy

The two paths meet in one place. Closing stdin makes `server.run` return, and SIGINT cancels the task that runs it.\
Either way, control reaches the `finally` block of `_run` in `serial_mcp_server/mcp/server.py`, which stops the\
connections and closes the trace file.

A cancellation only reaches code that waits on AnyIO. The one wait that does not is the read of stdin, so it runs in a\
daemon thread and the event loop waits on a memory stream instead. The connection stop is the opposite case: it must\
finish, so the server waits for it, shielded from cancellation.

## 5. Building Block View

| Component | Responsibility in shutdown |
| -- | -- |
| `main` | Loads settings, runs `_run` under `anyio.run`, and treats `KeyboardInterrupt` and closed-stream errors as a normal exit. |
| AnyIO runner | On the first SIGINT, cancels the task that runs `_run`, then raises `KeyboardInterrupt` once the cancellation finishes. |
| `_run` | Serves over stdio, and in its `finally` block shuts down the state and closes the trace file. |
| MCP protocol server | Runs each request in a task group, and cancels the in-flight requests when its input ends or it is cancelled. |
| SDK stdio transport | Moves lines from the stdin object to the protocol server, and responses to stdout. |
| `StdinLines` | Reads stdin in a daemon thread and hands complete lines to the event loop through a memory stream. |
| `SerialState.shutdown` | Cancels the script runs without waiting for them, then stops every connection in a worker thread. |
| `exit_deadline` | Ends the process with `os._exit` if the shutdown overruns `EXIT_DEADLINE_SECONDS`. |

The diagram shows both paths. The client's lines flow from stdin to the protocol server, SIGINT enters through the\
runner, and both end in the `finally` block of `_run`.

```mermaid
flowchart TD
    Stdin[Client stdin] --> Pump[StdinLines daemon thread]
    Pump -->|lines, then end of stream| Transport[SDK stdio transport]
    Transport <--> Serving[MCP protocol server]
    Signal[First SIGINT] --> Runner[AnyIO runner]
    Runner -->|cancels| Run[_run]
    Run --- Serving
    Serving -->|returns or is cancelled| Finally[_run finally block]
    Finally --> Deadline[exit_deadline]
    Deadline --> Shutdown[SerialState.shutdown]
    Shutdown --> Stop[stop_connections in a worker thread]
    Finally --> Trace[Close the trace file]
    Finally --> Exit[main returns and the process exits]
```

## 6. Runtime View

### 6.1 The Client Closes Stdin

At end of file the stdin thread sends a final line that has no newline, if one is pending, and closes its stream.\
`StdinLines` then stops iterating, so the transport's reader closes the protocol server's input. The protocol server\
cancels its in-flight requests and `server.run` returns.

`_run` leaves the `async with` block and runs its `finally` block. The shutdown completes, and `main` returns with\
status 0. A broken pipe or a closed stream along the way counts as the same normal end.

### 6.2 Ctrl-C While Stdin Stays Open

When `main` calls `anyio.run`, SIGINT still has Python's default handler, so the runner installs its own. The first\
SIGINT cancels the task running `_run` and wakes the event loop.

The cancellation unwinds the protocol server, the transport tasks, and the wait inside `StdinLines.__anext__`. All of\
them wait on memory streams, so they stop at once. Requests that were running unwind through their cancel scopes, and\
their blocking calls follow the cancellation rules in Internals.

The stdin thread stays blocked in `os.read`. It is a daemon thread and holds no lock, so the interpreter does not wait\
for it. If the client writes afterwards, the thread finds the event loop gone and ends.

The `finally` block of `_run` then calls `SerialState.shutdown` inside `exit_deadline`. The shutdown cancels the script\
runs, empties the connection registry, and waits for `stop_connections` in a worker thread. The wait is shielded, so\
the pending cancellation does not skip it. A failure in the shutdown or in closing the trace file does not stop the\
exit.

When the cancellation leaves `_run`, the runner turns it into `KeyboardInterrupt`. `main` treats that as normal, and\
the process exits with status 0 without waiting for the client to close stdin.

### 6.3 SIGINT Is Ignored

The runner installs its handler only while SIGINT has Python's default handler. A process that inherits SIGINT as\
ignored, as a background job started by a non-interactive shell does, gets no handler. SIGINT never reaches the\
server, and it keeps serving until stdin closes or the process is killed.

### 6.4 An Unexpected Exception

An exception that is not a normal end propagates out of `_run` after its `finally` block has run. `main` re-raises it,\
so the process ends with a traceback and a nonzero status, and the connections have stopped first.

## 8. Crosscutting Concepts

### 8.1 Cancellation and Threads

A cancellation bounds an async wait only when the awaited operation can be cancelled. Abandoning the await on a worker\
thread does not stop the thread, and AnyIO's worker threads are not daemon threads, so Python waits for them at exit\
anyway. That is why the stdin read is a daemon thread of its own, and why the shutdown waits for the connection stop\
instead of abandoning it.

### 8.2 Reading Stdin

`StdinLines` reads the descriptor with `os.read`, not through `sys.stdin`. A daemon thread blocked inside a buffered\
file holds that file's lock, and the interpreter aborts at exit when it cannot take the lock. The stream between the\
thread and the event loop has no buffer, so the thread stops reading while the server is still working on a line.

### 8.3 What Counts as a Normal End

`_run` ignores end of file, a broken pipe, and closed or broken AnyIO streams. On Python 3.11 and later AnyIO wraps\
these errors in an exception group, so `_run` also ignores a group made only of them. `main` additionally ignores\
`KeyboardInterrupt` and `ConnectionError`. Every other exception propagates, so a failure never turns into exit\
status 0.

## 9. Architecture Decisions

SIGINT is handled by the runner that `anyio.run` uses, and the server adds no handler. A process that inherits SIGINT\
as ignored keeps ignoring it. Restoring the default handler in the production entry point would override the launcher's\
choice and change how background jobs behave, which the Ctrl-C defect never needed.

SIGTERM, which service managers and `timeout` send, gets a handler that calls whatever handler SIGINT has at that\
moment. Inside `anyio.run` that is the runner's, so SIGTERM cancels serving exactly as Ctrl-C does and goes through the\
same shutdown and exit deadline. Raising `KeyboardInterrupt` from the SIGTERM handler instead would land in whichever\
task the event loop was running, and it would escape as an unhandled exception group with a traceback.

`main` installs the SIGTERM handler only while SIGTERM has the default action and SIGINT has Python's default handler.\
A launcher that ignores SIGTERM keeps that choice. When SIGINT was inherited as ignored, the runner has no handler to\
borrow, so SIGTERM keeps its default action and ends the process at once, without the shutdown.

Stdin is read by the daemon thread in `StdinLines`. The SDK's own reader waits for each line in an AnyIO worker thread.\
That thread cannot be interrupted and is not a daemon thread, so after Ctrl-C both the cancellation and the exit would\
wait until the client sent a line or closed stdin. Reading through `sys.stdin` in a daemon thread would fail at exit,\
because the thread holds the buffered file's lock, as section 8.2 describes.

`SerialState.shutdown` waits for the connections to stop, shielded from cancellation. Giving up the wait after a short\
time limit would not end the process sooner, because Python still waits for the worker thread at exit. The bound on\
the stop lives in `stop_connections` and `exit_deadline`, which Internals describes.

## 10. Quality Requirements

The regression test\
[`test_the_server_exits_on_sigint_while_its_client_keeps_stdin_open`](../../tests/mcp/test_stdin.py) starts the real\
entry point in a child process with `runpy.run_module('serial_mcp_server', run_name='__main__', alter_sys=True)`. It\
sends an `initialize` request, waits for the response, sends one SIGINT with stdin still open, and requires exit\
within five seconds, status 0, and no `Traceback` on stderr. That limit is the test's own tolerance, not a bound the\
server promises.

The child's bootstrap first restores `signal.default_int_handler`, because the runner installs its handler only when\
SIGINT has the default one. A second variant starts the child under a launcher that ignores SIGINT before it execs the\
interpreter, as a background job would. That variant shows the bootstrap works under an ignored SIGINT, and it leaves\
the test runner's own signals alone. The CLI tests restore the default handler in the same way.

The child runs with `-X faulthandler`. On a timeout the test sends SIGABRT, so every thread's stack goes to stderr and\
into the failure message. The test bounds its startup read, and it kills and reaps the child in every outcome.

The other tests in [`test_stdin.py`](../../tests/mcp/test_stdin.py) cover what the shutdown paths rely on in\
`StdinLines`: lines arrive in order, end of file ends the iteration, a cancelled wait ends while stdin stays open, and\
a line split inside a multibyte character arrives whole. CI also runs the suite against the lowest dependency versions\
`pyproject.toml` allows, because cancellation and signal handling come from AnyIO and the MCP SDK.

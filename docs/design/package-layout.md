# Package Layout and Configuration Design

How `serial_mcp_server/` divides into packages, which way they may import each other, and how configuration reaches the\
code. [Internals](internals.md) is the short overview for someone about to change the code; this document holds the\
reasoning behind it.

## 1. Introduction and Goals

The package groups its modules by the capability each one owns, in layers that import only downward, and one module\
reads all configuration. A contributor can find where a concern lives, change a setting in one place, and rely on a\
check instead of a review to keep the layers apart.

| Priority | Goal | Meaning |
| -- | -- | -- |
| 1 | Findability | A reader finds a concern from its package and file name, without reading imports. |
| 2 | Configurability | Every setting, its default, and its validation are in `config.py`, and an invalid value is reported once, by variable name. |
| 3 | Enforced layering | An import against the layer direction fails `lint-imports`, which `just check` and CI run. |

## 2. Architecture Constraints

| Constraint | Source | Implication |
| -- | -- | -- |
| The import package is `serial_mcp_server`, directly under the repository root. | My decision | No `src/` level. Subpackages and modules sit directly under the package. |
| No needless nesting. | My decision | No package holds a single module, and no module repeats its package's name, as `port/port.py` would. |
| Environment variable names are stable. | Operators' existing setups | `SERIAL_MCP_SPEC_ROOT` keeps its name although it sets the data root. |
| `python -m serial_mcp_server`, `serial_mcp`, and `serial_mcp_script` are the entry points. | README, `pyproject.toml` | `__main__.py` and `serial_mcp_server.mcp.server:main` start the server, and `serial_mcp_server.cli:main` runs the command. |
| The script engine imports nothing from `serial_mcp_server.mcp`. | [Script runner design](script-runner.md) | The engine sits below the MCP layer, so the server and the command share it. |
| Tests never open a real serial device. | [Goals](../goals.md) | Tests and the integration harness use pseudo-terminals. |

## 4. Solution Strategy

Modules are grouped by the capability they own, and the groups form layers that depend only downward. The process reads\
its configuration once, at start, into one immutable `Settings` object. The MCP layer and the command hand that object,\
or values taken from it, to the code that needs them, so no other module reads the environment. Plugins have one public\
module to import from.

## 5. Building Block View

### 5.1 Overall Structure

```text
serial_mcp_server/
├── __init__.py          # __version__, read once from the installed package's metadata
├── __main__.py          # python -m serial_mcp_server
├── config.py            # Settings: every SERIAL_MCP_* variable, read and validated once
├── confined_files.py    # read a file only inside an operator-chosen directory
├── private_files.py     # create owner-only files exclusively, with collision-free names
├── cli.py               # the serial_mcp_script command
├── plugin_api.py        # the public surface for plugins
├── port/                # one open serial port and its threads
│   ├── connection.py    # SerialConnection, stop_connections, exit_deadline, and the stop limits
│   ├── stack.py         # open_port_stack, conn_config
│   ├── buffer.py        # SerialBuffer
│   ├── reader.py        # ReaderThread and its subscriber fan-out
│   ├── mirror.py        # MirrorSession, and create_reader, which picks it or a plain reader
│   ├── pacing.py        # Pacing, NO_PACING, wire-time estimates
│   └── writer.py        # SerialWriter and write jobs
├── portlog/             # recording of the bytes on the wire
│   ├── log.py           # PortLog, PortLogSlot
│   ├── request.py       # LogRequest, built from arguments and Settings
│   ├── formats.py       # entries and file formats
│   └── admission.py     # bounded snapshots of the metadata the log keeps
├── script/              # the script engine
│   ├── model.py, expand.py, directives.py, parser.py, matcher.py, session.py
│   ├── runner.py        # execution
│   ├── results.py       # run states, results, and result files
│   └── connection_session.py  # adapts a SerialConnection to PortSession
├── specs/               # protocol spec store
│   ├── frontmatter.py   # parse and validate front matter, spec ids
│   └── store.py         # index, register, list, read, search, template
└── mcp/                 # the MCP server
    ├── server.py        # build_server, main
    ├── state.py         # SerialState, ScriptJobs, ScriptRun
    ├── responses.py     # response builders, argument coercion, script_running_error
    ├── writes.py        # run_write_job and the write-duration check
    ├── threads.py       # run_to_completion: a blocking cleanup that a cancellation cannot skip
    ├── stdin.py         # the client's messages from stdin, read on a daemon thread so Ctrl-C can end the server
    ├── plugins.py       # plugin discovery, loading, and the manager
    ├── trace.py         # tool-call tracing
    └── tools/           # one module per tool group; schemas.py holds property schemas that several tools share
```

`tests/` mirrors this tree, so the tests of `port/writer.py` are in `tests/port/test_writer.py`.

Some placements follow from the layers. `create_reader` lives in `port/mirror.py` because it builds `MirrorSession`,\
which subclasses `ReaderThread`, so `reader.py` cannot import it. `script/results.py` holds the run states, the result\
types, and the result file, so `runner.py` holds only execution. `run_write_job` and the duration check are in `mcp/`\
because only the MCP tools run write jobs; the roadmap tracks [moving them\
down](../roadmap.md#write-jobs-below-the-mcp-layer) for a caller outside `mcp/`.

### 5.2 Layers

```mermaid
flowchart TB
    api[plugin_api.py] --> boundary
    subgraph boundary [Boundary]
        mcp[mcp/]
        cli[cli.py]
    end
    subgraph engine [Engine]
        script[script/]
        specs[specs/]
    end
    port[port/]
    portlog[portlog/]
    subgraph foundation [Foundation]
        config[config.py]
        confined[confined_files.py]
        private[private_files.py]
    end
    boundary --> engine
    engine --> port
    port --> portlog
    portlog --> foundation
    engine --> foundation
    port --> foundation
```

A module may import from its own layer and from any layer below it, never from a layer above. The `[tool.importlinter]`\
contracts in `pyproject.toml` state this order, and `lint-imports` fails on a violation. A test in\
`tests/test_import_contracts.py` checks that every module a contract names exists, because import-linter keeps a\
contract whose modules are missing and a rename would otherwise turn it into a check of nothing.

The order follows what each part has to know about the others:

- The foundation modules import nothing else from the package, so every layer can use them. The port log and the script\
  runner both create their files through `private_files.py`, and `config.py` holds the defaults that the engine and the\
  trace use.
- `portlog/` imports only the foundation. `port/` sits above it because the reader and the writer record into the log,\
  and the log knows nothing about a port.
- `script/` drives a port, so it imports `port/` and `portlog/`. It imports nothing from `mcp/`, so one engine serves\
  `serial.script.run` and the command.
- `specs/` imports nothing else from the package and nothing from `mcp/`. It shares the engine layer with `script/`,\
  and the MCP tools above it call it.
- `mcp/` and `cli.py` are the two callers of the engine. A separate contract forbids `cli.py` from importing `mcp/`, so\
  a script run from the command line needs none of the server's connection state.
- `plugin_api.py` is on top because it re-exports the MCP layer's response builders, state type, and handlers. A\
  contract keeps it and `cli.py` from importing each other.

## 6. Runtime View

### 6.1 Server Start

`mcp.server.main` calls `config.load()`, which reads the environment once and returns a frozen `Settings`, or raises\
`ConfigError` that names every invalid variable with its value and the reason. `main` prints that message to stderr and\
exits with status 2 before the MCP transport starts. On success, it configures logging from `Settings.log_level` and\
runs the server with the settings. `SerialState` holds them, so every tool handler reads `state.settings` rather than\
the environment.

### 6.2 Command-Line Run

`cli.main` parses its arguments and calls `config.load` with the settings a script run uses, so a server-only variable\
such as `SERIAL_MCP_MIRROR` cannot stop it. It then replaces `files_dir` with `--files-dir` and `log_dir` with\
`--log-dir` through `model_copy`. `--log-format` goes to `build_log_request` with those settings, and `--no-log` drops\
the log request. A `ConfigError` exits with status 2.

The engine and the port stack take plain values, not `Settings`. The command passes the log request and its port\
arguments to `open_port_stack` with the mirror off, `settings.script_pattern_seconds` and `settings.script_max_seconds`\
to `ScriptRunner`, and `settings.log_dir` as the result directory. `portlog/request.py` is the one module below the\
boundary that takes `Settings`, because it builds a log request from tool arguments and the configured defaults.

## 8. Crosscutting Concepts

### 8.1 Configuration Model

`Settings` is a frozen `pydantic-settings` model with one field per variable. A field is named for its variable without\
the `SERIAL_MCP_` prefix and in lower case, except `data_root` for `SERIAL_MCP_SPEC_ROOT`, `log_enabled` for\
`SERIAL_MCP_LOG`, and `trace_enabled` for `SERIAL_MCP_TRACE`. [The configuration\
reference](../reference/configuration.md) lists each variable with its type and default, and a test fails if it lists\
a different set than `Settings` reads.

`config.load(environ=os.environ, *, fields=None)` takes the `SERIAL_MCP_*` entries of a mapping, drops blank values,\
and builds the model from them. The model reads no other source, so tests call `config.load({...})` with a mapping\
instead of changing the process environment. An unset or blank variable means its default.

Validation reports every failure at once. `load` turns a pydantic validation error into `ConfigError`, which names each\
failing variable rather than its field, so one start reports every mistake. Choice values such as `SERIAL_MCP_MIRROR`\
match in any case, and booleans accept the forms the configuration reference lists.

The model also settles values that depend on the surroundings. The three directories default to `files`, `scripts`, and\
`logs` under the data root. The data root defaults to the first `.serial_mcp/` found from the working directory upward,\
else a `.serial_mcp/` next to the nearest `.git` (a directory or a file, because a Git worktree has a file), else one\
in the working directory. The mirror link defaults to `/tmp/serial-mcp` when the mirror is on, and on Windows the model\
turns the mirror off with a warning.

`fields` limits `load` to the variables of the named settings; every other setting keeps its default. The command uses\
it because loading everything would let an invalid server-only value stop a script run that never reads it.\
`SERIAL_MCP_LOG` is outside the command's set, because the command records a port log unless `--no-log` is given.

No module outside `config.py` reads `os.environ`; a test searches the package for `os.environ` and `getenv` and fails\
on a match. The defaults that the engine and the trace share, such as `DEFAULT_SCRIPT_MAX_SECONDS`, are constants in\
`config.py`, which they import. `config.py` is the lowest layer, so it cannot import the port log's names for log\
formats and timestamp modes. It lists them itself, and a test keeps the two lists equal.

### 8.2 Plugin Interface

`plugin_api.py` re-exports what a plugin may use, and `__all__` lists it. That is the `ok` and `err` response builders,\
the `SerialState` type, the MCP `Tool` and `ToolAnnotations` types, and the `handle_write`, `handle_read`,\
`handle_readline`, and `handle_read_until` handlers. A plugin calls the handlers instead of touching the port, because\
the reader thread owns reads and the writer thread queues and paces every write.\
Plugin modules define `TOOLS`, `HANDLERS`, and handlers that take `(state, args)`. The template that\
`serial.plugin.template` returns, the demo plugin, and the plugin documentation import from `plugin_api` only. A name\
in `__all__` changes only with a CHANGELOG entry. [The plugin API reference](../reference/plugin-api.md) describes the\
interface for plugin authors.

### 8.3 Async Code on AnyIO

The server's async code uses `anyio`, the library the MCP SDK runs on, and the package uses no `asyncio` directly.\
`anyio` is a declared dependency, because the server imports it. The tests run on the pytest plugin that AnyIO ships,\
on the asyncio backend the server also runs on.

The reader, the writer, the port log, and the script runner are threads, and only the async boundary uses AnyIO.\
`run_to_completion` in `mcp/threads.py` runs a cleanup call in a shielded cancel scope. A bare\
`anyio.to_thread.run_sync` starts with a checkpoint that raises a pending cancellation before the thread starts, so the\
cleanup would never run.\
[Internals](internals.md#blocking-calls-and-cancellation) says which of the three forms a blocking call takes.

## 9. Architecture Decisions

- The package is divided into subpackages by capability: `port`, `portlog`, `script`, `specs`, and `mcp`. A flat layout\
  hides where a concern lives. Packages by kind, such as `models/` and `utils/`, collect unrelated code.
- The package has no `src/` level. A `src/` layout adds a directory level, and its one benefit, testing the installed\
  package, would come cheaper from a CI job that builds the wheel and runs the tests against it. CI runs no such job\
  today; its `build` job only builds the wheel.
- One `config.py` holds a frozen `pydantic-settings` model, read once at start and passed down. Accessor functions that\
  read the environment on each call would leave every consumer dependent on process state, and an invalid value would\
  still surface late, at the call that uses it. A hand-written dataclass parser would duplicate the validation that\
  `pydantic-settings`, already a dependency, provides.
- An invalid configuration stops the start with one message that lists every invalid variable. Warning and falling back\
  would let an operator's typo silently change behavior, such as a misspelled log level quietly using the default.
- `plugin_api.py` is the only supported plugin import, and the modules at the old paths are gone. Compatibility modules\
  there would recreate the flat top level this layout removes, in a package below 1.0, where CHANGELOG treats a minor\
  release as breaking.
- An `import-linter` `layers` contract enforces section 5.2. Review alone would let a violation through, because the\
  interpreter and the type checker accept it.
- `cli.py` and `plugin_api.py` are modules at the top level, not packages. A `cli/` or `plugins/` package would hold\
  one module each.
- Async code uses `anyio`. Raw `asyncio` would add a second set of cancellation rules beside the SDK's, with no\
  shielded scopes or structured timeouts.

## 12. Glossary

| Term | Meaning |
| -- | -- |
| Data root | The `.serial_mcp/` directory that holds files, scripts, logs, plugins, specs, and traces; `SERIAL_MCP_SPEC_ROOT` overrides it. |
| Settings | The immutable configuration object that `config.load` builds once per process. |
| Layer | A group of packages that may import only from itself and the layers below it (section 5.2). |

# Contributing

## Dev setup

```bash
# Clone and install the project, its test extra, and the development tools from uv.lock
git clone https://github.com/jonatsu/serial-mcp-server.git
cd serial-mcp-server
uv sync --extra test

# Run tests (no serial hardware needed)
uv run --extra test python -m pytest tests -q
```

`uv.lock` is committed, and the development tools (Ruff, basedpyright, import-linter, pre-commit, pip-audit, twine) are\
the `dev` dependency group in `pyproject.toml`, so `just`, CI, and every contributor run the same versions. After\
changing a dependency, run `uv lock` and commit the lock with it; CI installs with `--locked` and fails on a stale\
lock. Ruff is pinned twice, in the `dev` group and as the ruff-pre-commit `rev`; change both together.

## Documentation

Each kind of text has one home, so a reader knows where to look and a fact is written once:

| Where | Holds |
| -- | -- |
| `README.md` | What the server is and whether it fits, installation, and where to go next. |
| `docs/README.md` | The index of every document, by what the reader wants to do. |
| `docs/goals.md` | The project's purpose, ranked goals, constraints, and scope. |
| `docs/getting-started.md` | The tutorial: a first session with the demo device. |
| `docs/how-to/` | One task each, such as setting up a client or sharing a port. |
| `docs/reference/` | Lookup material: tools, configuration, the script language, and the plugin interface. |
| `docs/explanation/` | How the parts work and why: concepts for users, internals for contributors. |
| `docs/roadmap.md` | Known work that no plan covers yet. |
| `docs/plans/` | Designs and implementation plans; finished ones move to `docs/plans/archive/`. |
| `docs/investigations/` | Open investigations of problems whose cause is not yet known. |
| `CHANGELOG.md` | User-visible changes per release. |
| `SECURITY.md` | How to report a vulnerability privately, and what counts as one. |
| `CONTRIBUTING.md` | Development: setup, checks, tests, and releases. |
| `AGENTS.md` (`CLAUDE.md` imports it) | The few rules a coding agent must not miss, pointing here for the rest. |

Keep user documents short: explain enough to understand and use a feature, and link to the reference rather than repeat\
it. A behavior change updates the document that owns the behavior in the same commit, alongside the tool text (see\
[Adding a new tool](#adding-a-new-tool)).

## Pre-commit hooks

```bash
pre-commit install                    # run the hooks on every commit
pre-commit run --files <changed files>
```

The hooks check generic hygiene (whitespace, final newlines, merge markers, large files, private keys), scan the staged\
diff for secrets, and check EditorConfig compliance. Ruff formats Python, and mdformat formats Markdown.\
markdownlint-cli2 only reports. Each tool reads its own configuration file (`pyproject.toml`, `.mdformat.toml`,\
`.markdownlint-cli2.jsonc`, `.editorconfig`), so editors with the matching extensions apply the same rules.

In Markdown, keep prose lines at most 120 characters; code blocks, tables, and frontmatter are exempt. mdformat keeps\
line breaks as written, so wrap long lines yourself. Write a hard line break as a trailing backslash (`\`), not two\
trailing spaces.

## Checks and type checking

`just check` runs Ruff, the formatting check, the import-layer contracts, and basedpyright, the type checker. Run it\
with the tests before every commit.

CI (`.github/workflows/cicd.yml`) runs every pre-commit hook on all files, the import-layer contracts, basedpyright,\
the tests on each supported Python version, the tests again against the lowest dependency versions `pyproject.toml`\
allows, the integration harness, the package build, and pip-audit on the locked runtime dependencies. A release tag\
needs all of them to pass, including pip-audit, which elsewhere only reports. CodeQL (`.github/workflows/codeql.yml`)\
analyzes the Python code and the workflows for security flaws; its findings appear in the repository's code scanning\
alerts. Dependabot keeps the actions, which are pinned to commit SHAs, and `uv.lock` current.

basedpyright runs in `standard` mode, configured in `[tool.basedpyright]` in `pyproject.toml`, which the basedpyright\
editor extension reads as well. It checks types and control flow, such as a name that may be unbound or a value that\
may be `None`, without asking for annotations everywhere. Treat a report as a question about the code: fix it when the\
code is wrong, and when the checker misreads correct code, adjust the configuration or add one\
`# pyright: ignore[<rule>]` with a comment that says why. Do not rewrite working code only to satisfy the checker.

In `tests/`, three rules warn instead of failing, for patterns the checker cannot follow there: reading fields off the\
MCP SDK's result unions and off Optional values without narrowing them first, and names assigned inside\
`async with anyio.create_task_group()`, which AnyIO's types make look possibly unbound. Tighten them as the tests gain\
narrowing. The checker assumes Linux, the platform CI runs on.

## Changing the code

[Internals](docs/explanation/internals.md) explains the package layers, how a tool call reaches its handler, how\
blocking calls meet cancellation, where configuration comes from, and how plugins load. Read it before changing any of\
them.

## Adding a new tool

1. Add the `Tool(...)` definition to the appropriate `mcp/tools/*.py` `TOOLS` list
2. Write the handler function with the signature\
   [Internals](docs/explanation/internals.md#how-a-tool-call-reaches-its-handler) gives
3. Add the mapping to the `HANDLERS` dict
4. Add tests in the corresponding `test_*.py`
5. Keep the text the MCP client sees in step with the behavior: the tool `description` and each property `description`\
   in the `Tool(...)` definition. Change them in the same commit as any change to what a tool does, accepts, returns,\
   or fails with. Write them as instructions for the agent: lead with the trigger ("Use it when the user asks to ..."),\
   state each fact once, phrase the target behavior positively, and share a schema between tools rather than copying\
   it.

Tool names follow the convention `serial.<action>` for core tools (e.g., `serial.read`, `serial.open`) and\
`serial.<category>.<action>` for subsystems (e.g., `serial.spec.read`, `serial.plugin.reload`).

## Adding a configuration variable

1. Add a field to `Settings` in `serial_mcp_server/config.py`, with its default and validation.
2. Add its row to the variable table of `docs/reference/configuration.md`; a test fails without it.
3. Pass the value to the code that uses it, as a parameter; handlers read `state.settings`.
4. In tests, build settings with `config.load({...})`, or change one value of a test's state with\
   `tests.helpers.reconfigure`, instead of setting environment variables.

## Roadmap

[docs/roadmap.md](docs/roadmap.md) lists the known work no plan covers yet: deferred features, accepted limits, and\
test gaps. Record a new follow-up there, not in a plan's execution record, and remove an item when a plan takes it up\
or the change lands.

## Tests

All tests run without serial hardware. They use `MagicMock` for pyserial objects, real pseudo-terminals where a test\
needs a port the operating system sees, and `tmp_path` fixtures for filesystem isolation.

```bash
# Run all tests
uv run --extra test python -m pytest tests -q

# Run a specific test file
uv run --extra test python -m pytest tests/mcp/test_plugins.py -v

# Run a specific test
uv run --extra test python -m pytest tests/mcp/test_plugins.py::TestPluginManager::test_load_adds_tools_and_handlers -v
```

### Integration harness

`tests/integration/` holds a slow end-to-end harness. It drives real processes: the demo device\
(`examples/demo-device/pty_server.py`), the MCP server over stdio, the `serial_mcp_script` CLI, and real\
pseudo-terminals. It checks that:

- a 4 KiB paste into a mirror terminal at 8 ms per character does not delay device output in `serial.read`, also with a\
  burst paste while the writer is busy with a paced write;
- the jsonl, text, lines, and raw port logs agree on the received bytes and line boundaries;
- `serial.send_file` with chunk pacing shows up as paced tx segments between start and end events;
- a script passes through `serial.script.run`, and the same script passes through `serial_mcp_script` with result files\
  of the same structure;
- a script with a wrong expected answer fails at that line, and the port log holds the device's output;
- a server started without the logging variables creates no log files outside script runs;
- a script with a catastrophic regular expression ends the run `errored` at the pattern time limit, through the server\
  and through `serial_mcp_script`, while the server keeps answering.

Run it from the repository root:

```bash
just integration
```

It takes about 90 seconds and exits 0 only when every scenario passes. It needs Linux, because it reads `/proc` to find\
its processes, and it uses pseudo-terminals. It starts real processes, and it removes its temporary files and processes\
when it ends (`--keep-work` keeps the files). It is not part of `pytest`; CI runs it on every push.

### Calling tools by hand

The [MCP Inspector](https://github.com/modelcontextprotocol/inspector) lets you call the server's tools with no agent:

```bash
npx @modelcontextprotocol/inspector python -m serial_mcp_server
```

Open the URL with the auth token printed in the terminal. Use the **Tools** tab to call any tool interactively.

`tools/serial_cli.py` does the same from a terminal: it starts the server over stdio and gives you a prompt for calling\
its tools.

## Versions and releases

Versions follow [Semantic Versioning](https://semver.org/). The public interface that a version number speaks for is\
the MCP tools (names, arguments, results, and error codes), the `SERIAL_MCP_*` variables,\
`serial_mcp_server.plugin_api`, the script language and its result files, and the exit statuses of `serial_mcp_script`.\
While the version is below 1.0, a release that breaks any of these raises the minor number (0.1.3 to 0.2.0), and a\
release of fixes alone raises the patch number (0.2.0 to 0.2.1). Additions that break nothing, such as a new tool or a\
new name in `plugin_api`, also raise only the patch number below 1.0, so a minor bump always means something broke.\
From 1.0 on, a break raises the major number and an addition the minor number.

The version comes from the Git tag: hatch-vcs derives it when the package is built, so no file holds a version number\
to edit. Releases are published as GitHub releases on this repository, with the wheel and source archive attached.\
Nothing is published to PyPI or the MCP registry from here, because the `serial-mcp-server` package on PyPI and the\
`io.github.es617/serial-mcp-server` registry entry belong to the upstream project.

To release, on an up-to-date `main` with CI green:

1. Rename the CHANGELOG's `## Unreleased` heading to `## X.Y.Z`, add a new empty `## Unreleased` above it, and commit.
2. Optionally tag a release candidate, `vX.Y.Zrc1`, and push the tag. CI builds it and creates a pre-release with\
   generated notes.
3. Tag `vX.Y.Z` on the commit on `main` that holds the final CHANGELOG section, and push the tag. CI runs the checks,\
   builds the package, and creates the release with the CHANGELOG section as its notes. It fails when the CHANGELOG has\
   no `## X.Y.Z` section.

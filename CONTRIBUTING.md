# Contributing

Send a change as a pull request against `main` on [GitHub](https://github.com/jonatsu/serial-mcp-server). The\
[project goals](docs/goals.md) decide what fits: they list what is out of scope, such as HTTP or other multi-client\
transports and devices that are not serial ports, and I decide changes to the goals, constraints, and scope.\
[Sending a change](#sending-a-change) says what to run first and how to write the commit subject.

## Dev setup

You need [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/), and [just](https://just.systems/). Develop on\
Linux, the platform CI tests: `just integration` needs it, and the type checker assumes it.

```bash
# Clone and install the project, its test extra, and the development tools from uv.lock
git clone https://github.com/jonatsu/serial-mcp-server.git
cd serial-mcp-server
uv sync --extra test

# Run tests (no serial hardware needed)
just test
```

`uv.lock` is committed, and the development tools (Ruff, basedpyright, import-linter, pre-commit, pip-audit, twine) are\
the `dev` dependency group in `pyproject.toml`, so `just`, CI, and every contributor run the same versions. After\
changing a dependency in `pyproject.toml`, run `uv lock` and commit the lock with it; CI installs with `--locked` and\
fails on a stale lock. `uv lock` keeps every locked version it can, so to move a dependency to its newest allowed\
version, run `uv lock --upgrade-package <name>`, or `uv lock --upgrade` for all of them. Then run `just check`,\
`just test`, and `just audit`, and commit `uv.lock` alone. Raising a lower bound in `pyproject.toml` changes what the\
CI job `test-lowest` installs, because it tests the lowest version each bound allows. Ruff is pinned twice, in the\
`dev` group and as the ruff-pre-commit `rev`; change both together.

## Pre-commit hooks

```bash
uv run pre-commit install                    # run the hooks on every commit
uv run pre-commit run --files <changed files>
just pre-commit                              # every hook on every file, as CI runs them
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
with `just test` before every commit.

CI (`.github/workflows/cicd.yml`) runs on every push to `main` and every pull request against it, and covers more than\
those two recipes. It runs every pre-commit hook on every file, as `just pre-commit` does, so Markdown and secret-scan\
failures in files a commit did not touch fail it too. It runs the tests on each supported Python version, 3.11 to 3.14,\
and again against the lowest dependency versions `pyproject.toml` allows. It also runs `just integration`, builds the\
package, and runs pip-audit on the locked runtime dependencies, as `just audit` does. A release tag needs all of them\
to pass; elsewhere pip-audit only reports. CodeQL (`.github/workflows/codeql.yml`) analyzes the Python code and the\
workflows for security flaws; its findings appear in the repository's code scanning alerts. Dependabot keeps the\
actions, which are pinned to commit SHAs, and `uv.lock` current.

basedpyright runs in `standard` mode, configured in `[tool.basedpyright]` in `pyproject.toml`, which the basedpyright\
editor extension reads as well. It checks types and control flow, such as a name that may be unbound or a value that\
may be `None`, without asking for annotations everywhere. Treat a report as a question about the code: fix it when the\
code is wrong, and when the checker misreads correct code, adjust the configuration or add one\
`# pyright: ignore[<rule>]` with a comment that says why. Do not rewrite working code only to satisfy the checker.

In `tests/`, three rules warn instead of failing, for patterns the checker cannot follow there: reading fields off the\
MCP SDK's result unions and off Optional values without narrowing them first, and names assigned inside\
`async with anyio.create_task_group()`, which AnyIO's types make look possibly unbound. Leave those warnings alone\
unless you are already changing that code. The checker assumes Linux, the platform CI runs on.

## Sending a change

Run `just check` and `just test` before you open a pull request, and `just integration` after changing `port/`,\
`portlog/`, `script/`, or the server's stdio handling. [Checks and type checking](#checks-and-type-checking) lists what\
CI runs beyond them. The history uses\
[Conventional Commits](https://www.conventionalcommits.org/) subjects, `type(scope): summary`, so write yours the same\
way. Put `!` after the type or scope for a breaking change, as in `feat(open)!: lock the port by default`. Record a\
user-visible change under `## Unreleased` in `CHANGELOG.md`, and see [Documentation](#documentation) for where each\
kind of text goes.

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
| `docs/explanation/` | How the parts work and why, for users. |
| `docs/design/` | How the code is built and why, kept true to the code: the internals overview and one design per subsystem. Read before changing a layer, a handler, cancellation, configuration, or plugin loading. |
| `docs/roadmap.md` | Known work that no plan covers yet. |
| `docs/plans/` | Implementation plans; finished ones move to `docs/plans/archive/`. A plan's design lives in `docs/design/` for good. |
| `docs/investigations/` | Open investigations of problems whose cause is not yet known. |
| `docs/reviews/` | Dated reviews of the whole project, kept as written. Their follow-up work goes to the roadmap. |
| `CHANGELOG.md` | User-visible changes per release. |
| `SECURITY.md` | How to report a vulnerability privately, and what counts as one. |
| `CONTRIBUTING.md` | Development: setup, checks, tests, and releases. |
| `AGENTS.md` (`CLAUDE.md` imports it) | What a coding agent needs in every session: the project, its goals and limits, where things are, the tooling, and the rules it must not miss, pointing here for the rest. |

Keep user documents short: explain enough to understand and use a feature, and link to the reference rather than repeat\
it. A behavior change updates the document that owns the behavior in the same commit, alongside the tool text (see\
[Adding a new tool](#adding-a-new-tool)).

## Changing the code

[Internals](docs/design/internals.md) explains the package layers, how a tool call reaches its handler, how\
blocking calls meet cancellation, where configuration comes from, and how plugins load. Read it before changing any of\
them.

### Calling tools by hand

The [MCP Inspector](https://github.com/modelcontextprotocol/inspector) lets you call the server's tools with no agent:

```bash
npx @modelcontextprotocol/inspector python -m serial_mcp_server
```

Open the URL with the auth token printed in the terminal. Use the **Tools** tab to call any tool interactively.

`tools/serial_cli.py` does the same from a terminal: it starts the server over stdio and gives you a prompt for calling\
its tools.

## Adding a new tool

1. Add the `Tool(...)` definition to the appropriate `mcp/tools/*.py` `TOOLS` list
2. Write the handler function with the signature\
   [Internals](docs/design/internals.md#how-a-tool-call-reaches-its-handler) gives
3. Add the mapping to the `HANDLERS` dict. A new module under `mcp/tools/` also needs its `TOOLS` and `HANDLERS`\
   added to `build_server` in `serial_mcp_server/mcp/server.py`.
4. Add the tool's annotations to `EXPECTED_TOOL_HINTS` in `tests/mcp/test_server.py`; three tests there fail until you\
   do.
5. Add tests in the corresponding `test_*.py`.
6. If an argument can carry device input or credentials, name it `data`, `source`, or `vars`, or add its name to\
   `_PAYLOAD_KEYS` in `serial_mcp_server/mcp/trace.py`. The trace leaves out only those arguments.
7. Keep the text the MCP client sees in step with the behavior: the tool `description` and each property `description`\
   in the `Tool(...)` definition. Change them in the same commit as any change to what a tool does, accepts, returns,\
   or fails with. Write them as instructions for the agent: lead with the trigger ("Use it when the user asks to ..."),\
   state each fact once, phrase the target behavior positively, and share a schema between tools rather than copying\
   it.
8. Add the tool to the index and to its section in `docs/reference/tools.md`, and add a CHANGELOG entry. No test checks\
   either.

Tool names follow the convention `serial.<action>` for core tools (e.g., `serial.read`, `serial.open`) and\
`serial.<category>.<action>` for subsystems (e.g., `serial.spec.read`, `serial.plugin.reload`).

## Adding a configuration variable

1. Add a field to `Settings` in `serial_mcp_server/config.py`, with its default and validation.
2. Add its row to the variable table of `docs/reference/configuration.md`; a test fails without it.
3. Pass the value to the code that uses it, as a parameter; handlers read `state.settings`.
4. If `serial_mcp_script` uses the setting too, add the field's name to `_RUN_SETTINGS` in `serial_mcp_server/cli.py`,\
   and say so in the table's "Used by" column. The command reads and validates only the settings listed there, and no\
   test checks the list.
5. In tests, build settings with `config.load({...})`, or change one value of a test's state with\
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
just test

# Run a specific test file
just test tests/mcp/test_plugins.py -v

# Run a specific test
just test tests/mcp/test_plugins.py::TestPluginManager::test_load_adds_tools_and_handlers -v
```

`tests/test_demo_plugin.py` tests the demo device's plugin against a mocked port, with the `connected_entry` and\
`mock_serial` fixtures from `tests/conftest.py`. Copy it to test a plugin of your own.

### Integration harness

`tests/integration/` holds a slow end-to-end harness. It drives real processes: the demo device\
(`examples/demo-device/pty_server.py`), the MCP server over stdio, the `serial_mcp_script` CLI, and real\
pseudo-terminals. Its scenarios cover the mirror, the port logs, file sending, scripts run through the server and\
through `serial_mcp_script`, and the demo device's spec and plugin; the `check_*` functions in\
`tests/integration/run.py` are the full list.

Run it from the repository root:

```bash
just integration
```

It takes about 90 seconds and exits 0 only when every scenario passes. It needs Linux, because it reads `/proc` to find\
its processes, and it uses pseudo-terminals. It starts real processes, and it removes its temporary files and processes\
when it ends (`--keep-work` keeps the files). It is not part of `pytest`; CI runs it on every push.

## Versions and releases

Versions follow [Semantic Versioning](https://semver.org/). The public interface that a version number speaks for is\
the MCP tools (names, arguments, results, and error codes), the `SERIAL_MCP_*` variables,\
`serial_mcp_server.plugin_api`, the script language and its result files, and the exit statuses of `serial_mcp_script`.\
While the version is below 1.0, a release that breaks any of these raises the minor number (0.1.3 to 0.2.0), and a\
release of fixes alone raises the patch number (0.2.0 to 0.2.1). Additions that break nothing, such as a new tool or a\
new name in `plugin_api`, also raise only the patch number below 1.0, so a minor bump always means something broke.\
From 1.0 on, a break raises the major number and an addition the minor number.

The version comes from the Git tag: hatch-vcs derives it when the package is built, so no file holds a version number\
to edit.

## Making a release

I make the releases, so a contributor can skip this section.

Releases are published as GitHub releases on this repository, with the wheel and source archive attached. Nothing is\
published to PyPI or the MCP registry from here, because the `serial-mcp-server` package on PyPI and the\
`io.github.es617/serial-mcp-server` registry entry belong to the upstream project.

Two GitHub settings guard a release. The "Release tags" ruleset lets only the repository admin create, move, or delete\
a `v*` tag. The release job runs in the `release` environment, which admits only `v*` tags.

To release, on an up-to-date `main` with CI green:

1. Rename the CHANGELOG's `## Unreleased` heading to `## X.Y.Z - YYYY-MM-DD` with the release day's date, add a new\
   empty `## Unreleased` above it, and commit.
2. Update the tag in the install and clone commands to `vX.Y.Z`. Find them with\
   `rg -n 'v[0-9]+\.[0-9]+\.[0-9]+' README.md docs --glob '!docs/plans/archive/**' --glob '!docs/reviews/**'`, and\
   commit the change. The search also lists versions that are not this project's release, such as the demo device's\
   firmware version and the release an investigation was recorded after; leave those as they are. In the same commit,\
   set the example replies' `server_version` to `X.Y.Z`; find them with `rg -n '"server_version"' docs`.
3. Optionally tag a release candidate, `vX.Y.Zrc1`, and push the tag. CI builds it and creates a pre-release with\
   generated notes.
4. Tag `vX.Y.Z` on the commit on `main` that holds the final CHANGELOG section, and push the tag. CI runs the checks,\
   builds the package, and creates the release with the CHANGELOG section as its notes. It fails when the CHANGELOG has\
   no section for `X.Y.Z`.

Run `just audit` before you push the tag. On a tag, a known vulnerability in a runtime dependency fails the audit job,\
which elsewhere only reports.

If a job fails on the tag, CI creates no release, because the release job runs only after every other job passes and\
checks the CHANGELOG before it creates anything. Fix the cause on `main`, then move the tag to the fixed commit and\
push it again:

```bash
git tag -d vX.Y.Z
git push origin :refs/tags/vX.Y.Z
git tag vX.Y.Z
git push origin vX.Y.Z
```

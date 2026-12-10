# Agent Instructions

serial-mcp-server is a stdio MCP server that lets AI agents open, read, and write serial ports. Around the port it adds\
a PTY mirror so a person can watch or type, port logs of the wire, scripts that also run without an agent through\
`serial_mcp_script`, protocol specs, plugins, and a trace of every tool call. It is tested on Linux and released on\
GitHub only.

## Goals and limits

[docs/goals.md](docs/goals.md) owns the purpose, the ranked goals, the constraints, and the scope. The user decides\
changes to them. Stop and ask before work that would break one. When goals conflict, the higher one wins:

1. Reliable access: no lost, reordered, or stalled bytes on the server's own path.
2. Repeatable sessions: a person can rerun what an agent did, without an agent.
3. Device knowledge that builds up: specs and plugins carry a device's protocol to later sessions.

Every change keeps these limits:

- Linux is the only tested platform; Windows is unsupported until CI tests it. Python 3.11 or newer.
- The agent using the server is untrusted: plugins stay opt-in, file access stays inside the data directories, and\
  every tool call is traceable.
- Releases go to GitHub only. Never publish to PyPI or the MCP registry.
- Never open a real serial device. Tests and the harness use pseudo-terminals, and a device attached to this machine\
  may be in use.

## Before you edit

Read each `.agents/rules/` rule whose `paths` matches the file: CHANGELOG entries, tests, plans and the roadmap, and\
code comments. Claude Code loads them itself through `.claude/rules`.

## Where things are

- `serial_mcp_server/` is the package, in layers, top first: `plugin_api`; `mcp` (the server and its tools) beside\
  `cli` (`serial_mcp_script`); `script` beside `specs`; `port` (connections, reader, writer, mirror); `portlog`; then\
  `config`, `confined_files`, and `private_files`. A module imports only from its own layer and those below;\
  `[tool.importlinter]` in `pyproject.toml` enforces it.
- `tests/` follows the package's subpackages; `tests/integration/` is the end-to-end harness.
- `examples/demo-device/` holds the simulated device, its spec, and its plugin.
- `tools/serial_cli.py` calls the server's tools by hand; CONTRIBUTING's "Calling tools by hand" shows how.
- [CONTRIBUTING.md](CONTRIBUTING.md) holds the development conventions this file leaves out: setup, checks, tests,\
  and releases.
- Read when you need any user or contributor document: [docs/README.md](docs/README.md) indexes them by task.\
  CONTRIBUTING's "Documentation" section says which file owns which kind of text.

## Languages and tooling

The code is Python; documents are Markdown; CI (GitHub Actions) and pre-commit are configured in YAML.

- uv manages the Python environment, the dependencies, and the development tools, pinned in the committed `uv.lock`.\
  Run Python through `uv run`. After changing a dependency, run `uv lock` and commit the lock with it.
- just runs the checks; `just --list` shows the recipes. Use a recipe rather than calling a tool by hand.
- Ruff lints and formats. It is pinned twice, in the `dev` group and as the ruff-pre-commit `rev`; change both together.
- pytest runs the tests, with AnyIO's plugin in `auto` mode, so async tests need no marker.
- pre-commit runs on every commit: file hygiene checks, the betterleaks secret scan, editorconfig, Ruff, mdformat, and\
  markdownlint.

## Before you commit

- Run `just check` (Ruff, formatting, import layers, basedpyright) and `just test`. Both must pass. CI also runs every\
  hook on every file, as `just pre-commit` does, and the tests on each supported Python.
- Run `just integration` after changing `port/`, `portlog/`, `script/`, or the server's stdio handling. It drives real\
  processes on pseudo-terminals for about 90 seconds and needs Linux.

## Type checking

basedpyright runs in `standard` mode (`[tool.basedpyright]` in `pyproject.toml`). Fix what it reports when the report\
is real. When the checker misreads correct code, configure it or add one `# pyright: ignore[<rule>]` with a comment\
saying why; never contort working code to satisfy it. In `tests/`, three rules are warnings on purpose; leave those\
warnings alone unless you are already changing that code.

## Code rules

- Async code uses AnyIO, never `asyncio` directly; choose the cancellation behavior of every blocking call as\
  [Internals](docs/design/internals.md#blocking-calls-and-cancellation) describes.
- Only `serial_mcp_server/config.py` reads the environment. A new `SERIAL_MCP_*` variable needs a row in\
  `docs/reference/configuration.md`; a test fails without it.
- Imports follow the package layers in `pyproject.toml`; `lint-imports` fails on a violation.
- When a tool's behavior changes, change its description and property descriptions in the same commit, written for\
  agents: lead with when to use the tool.
- Plugins import only from `serial_mcp_server.plugin_api`; its `__all__` changes only with a CHANGELOG entry.

## Documents

- Record follow-up work in `docs/roadmap.md`, and user-visible changes under `## Unreleased` in `CHANGELOG.md`.
- Markdown prose stops at 120 characters, and a multi-line paragraph ends each line but the last with a `\` hard break.\
  mdformat and markdownlint run in pre-commit. Rewrap long prose with the maintainer's rewrap script; ask for it rather\
  than rewrapping by hand.

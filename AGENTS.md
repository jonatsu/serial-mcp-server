# Agent Instructions

serial-mcp-server is a stdio MCP server that lets AI agents open, read, and write serial ports.

If your change makes a fact in this project's instruction files wrong or missing, correct it in the same commit. Ask\
before you change a rule.

## Goals and limits

[docs/goals.md](docs/goals.md) owns the purpose, the ranked goals, the constraints, and the scope. The user decides\
changes to them. Stop and ask before work that would break one. When goals conflict, the higher one wins:

1. Reliable access: no lost, reordered, or stalled bytes on the server's own path.
2. Repeatable sessions: a person can rerun what an agent did, without an agent.
3. Device knowledge that builds up: specs and plugins carry a device's protocol to later sessions.

Every change keeps these limits:

- Linux is the only tested platform; Windows is unsupported until CI tests it. Python 3.11 or newer.
- The agent using the server is untrusted: plugins stay opt-in, file access stays inside the data directories, and\
  every tool call is traceable. Specs are the one exception: the agent can register and read a spec file from anywhere\
  in the project directory.
- Releases go to GitHub only. Never publish to PyPI or the MCP registry.
- Never open a real serial device. Tests and the harness use pseudo-terminals, and a device attached to this machine\
  may be in use.

## Read before you work

Open the matching file yourself before you work on a file there, including a review. Claude Code loads the rules in\
`.agents/rules/` itself, through `.claude/rules`; other agents may not.

| Before work on | Read | Because |
| -- | -- | -- |
| `CHANGELOG.md` | [changelog.md](.agents/rules/changelog.md) | what an entry compares with, and what it leaves out |
| `tests/` | [tests.md](.agents/rules/tests.md) | how to prove a regression test, and a mock that proves nothing |
| `docs/plans/`, `docs/design/`, `docs/roadmap.md` | [plans.md](.agents/rules/plans.md) | how to close a plan, and why a design is never archived |
| Python files in `serial_mcp_server/` | [code-comments.md](.agents/rules/code-comments.md) | what a comment on a limit or hidden behavior must say |
| the package's layers, a tool handler, cancellation, configuration loading, or plugin loading | [Internals](docs/design/internals.md) | how they work and why |
| a new tool or configuration variable | [CONTRIBUTING.md](CONTRIBUTING.md#adding-a-new-tool) | the places to update, some of which no test checks |
| a release or a dependency | [CONTRIBUTING.md](CONTRIBUTING.md) | the steps, and which checks to run |
| a new document, or moving text between documents | [CONTRIBUTING.md](CONTRIBUTING.md#documentation) | which file owns which kind of text |

[docs/README.md](docs/README.md) indexes every document by task. To call the server's tools by hand, use\
`tools/serial_cli.py`.

## Tooling

- Run Python through `uv run`. After changing a dependency, run `uv lock` and commit the lock with it.
- Use a `just` recipe rather than calling a tool by hand; `just --list` shows them.
- Ruff is pinned twice, in the `dev` group and as the ruff-pre-commit `rev`; change both together.
- pytest runs with AnyIO's plugin in `auto` mode, so async tests need no marker.

## Before you commit

- Run `just check` (Ruff, formatting, import layers, basedpyright) and `just test`. Both must pass. CI also runs every\
  hook on every file, as `just pre-commit` does, and the tests on each supported Python.
- Run `just integration` after changing `serial_mcp_server/port/`, `serial_mcp_server/portlog/`,\
  `serial_mcp_server/script/`, or the server's stdio handling. It drives real processes on pseudo-terminals for about\
  90 seconds and needs Linux.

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
- A module imports only from its own package layer and those below. `[tool.importlinter]` in `pyproject.toml` lists the\
  layers, and `just lint-imports` fails on a violation.
- When a tool's behavior changes, change its description and property descriptions in the same commit, written for\
  agents: lead with when to use the tool.
- Plugins import only from `serial_mcp_server.plugin_api`; its `__all__` changes only with a CHANGELOG entry.

## Documents

- Record follow-up work in `docs/roadmap.md`, and user-visible changes under `## Unreleased` in `CHANGELOG.md`.
- Markdown prose stops at 120 characters, and a multi-line paragraph ends each line but the last with a `\` hard break.\
  Rewrap long prose with the maintainer's rewrap script; ask for it rather than rewrapping by hand.

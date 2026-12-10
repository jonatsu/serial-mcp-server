# Project quality review, 11 December 2026

A review of the whole project against two questions: can a new user get a working session from the published docs, and\
can a new contributor make and check a change from CONTRIBUTING and AGENTS.md alone. It ran on `main` at `329f175`\
(v0.3.2 plus a docs commit). The roadmap and the fixing commits own the follow-up work; this record keeps the evidence\
behind it.

## Verdict

Ready after changes. Users and contributors can use, adapt, and maintain the project. Two paths were broken for a\
newcomer: the tutorial installed an older release than the rest of the docs, and a fresh checkout could not run its\
pre-commit hooks. The rest is friction and gaps in the docs.

## Scope

The people the review judged for:

- Users: Linux developers who register the server with their MCP client and have an agent work with a device over its\
  serial console. Typical task: connect, send commands, and save the session as a script for CI.
- Contributors: the maintainer and occasional contributors, coding agents included, who add a tool, a configuration\
  variable, or a script feature.

Each scenario ran in a throwaway clone, against the demo device on a pseudo-terminal. No real serial device was opened,\
and `tools/serial_cli.py` stood in for the MCP client.

| Scenario or quality | State |
| -- | -- |
| First use: README, Getting started, and the how-tos | Passed on the current code. Failed on the tutorial's version pin (F1) and the mirror check (F2). |
| First contribution: setup, checks, a new configuration variable | Passed once the hooks were fixed (F12). The config tests failed with `TMPDIR` inside a checkout (F6). |
| Extension: a new tool and a new plugin | Passed, with steps missing from CONTRIBUTING (F5). |
| Maintainer: a release and a dependency update | Failed on the release step's search for install tags (F1). Dependency updates were undocumented (F9). |
| Organized, Changeable, Adaptable | Passed. `lint-imports` enforces the layers, and tests hold the configuration and limits references to the code. |
| Extensible | Passed with friction (F5). |
| Usable | Failed (F2). |
| Documented | Failed (F1, F3, F4). |

On a fresh clone with network access, `uv sync --extra test` took 51 s and `just check` passed with 117 warnings, all\
in `tests/` as configured. pytest passed 1,039 tests in 49 s. `just integration` passed its nine scenarios in 91 s, run\
on a copy of the development environment under Python 3.13.

## Findings

### Must fix

- F1. `docs/getting-started.md` cloned `--branch v0.3.0` while the README and the client guide installed v0.3.2, so\
  tutorial readers got the demo plugin that 0.3.1 fixed: with the v0.3.0 plugin, `demo.status` returned leftover reboot\
  output. The release step searched for install tags with `rg '@v…'`, which cannot match `--branch v…`, so the release\
  commit missed it.
- F12. `pre-commit run` failed on a machine without a system Node: nodeenv 1.11.0 resolved the markdownlint hook's Node\
  to the newest release, `v27.0.0-alpha.0.3.0`, and could not parse it. Every commit failed with it. CI passed because\
  its runner has a system Node.

### Should fix

- F2. `docs/how-to/share-a-port.md` says typing `ping` in an `rw` mirror reaches the demo device. The device holds a\
  carriage return at the end of its buffer until another byte arrives, and Enter in `screen` or `minicom` sends a\
  carriage return alone, so the check got no reply.
- F3. The README says the server can save a session as a script, but no guide showed the agent drafting one; the\
  tutorial has the reader type the file.
- F4. The README installed with `pip install git+…`, which an externally managed system Python refuses (PEP 668), while\
  the tutorial used `uv tool install`.
- F5. CONTRIBUTING's "Adding a new tool" left out `EXPECTED_TOOL_HINTS` in `tests/mcp/test_server.py`, the tools\
  reference, the CHANGELOG, and the registration in `mcp/server.py` that a new tools module needs.
- F6. Four `TestDataRoot` tests in `tests/test_config.py` failed when pytest's temporary directory lay inside a Git\
  checkout, because the data-directory search walked up to the outer `.git`.
- F7. CONTRIBUTING said CI runs the same checks as `just check` and the tests. CI also runs every pre-commit hook on\
  all files, the tests on Python 3.11 to 3.14, and the tests against the lowest allowed dependency versions. The\
  justfile had no recipe for the tests or the hooks.
- F8. When `tests/test_config.py` found a variable missing from the configuration reference, its failure message named\
  the last variable in sorted order instead of the missing one.
- F9. Upgrading a dependency needs `uv lock --upgrade-package`, which no doc said. Recovering from a failed release tag\
  was undocumented. "Adding a configuration variable" left out `_RUN_SETTINGS` in `cli.py` for a setting the script\
  command also reads.
- F10. The script reference listed only a missing `@send_file` file as the cause of `file_error`. A run also ends with\
  `file_error` when its log paths cannot be read or its result file cannot be written.
- F11. The roadmap said the tests check only names against the references, which predated `tests/test_fixed_limits.py`.\
  Two items under "Behavior pinned only indirectly" had tests in `tests/mcp/tools/test_script.py`.

### Consider

- Log and result files are named with the date as day, month, year (`serial-mcp-log-11122026-0039.txt`), so they do not\
  sort by date.
- `serial.spec.read` returns the spec twice, as `body` and as `content`.
- `serial_mcp --help` prints nothing and waits on standard input.
- Tools ignore unknown arguments, so `serial.trace.tail` with `limit` instead of `n` returns the default 50 events.
- No document points plugin authors to `tests/test_demo_plugin.py` as a model for testing a plugin.

Five smaller findings were left out, such as the `server_version` example in the tools reference naming 0.3.0.

## Unverified

- The setup guide's paths and keys for clients other than Claude Code. Claude Code runs the server in daily use, from a\
  project `.mcp.json` in the guide's `uvx --from …@v0.3.2` form.
- `screen` and `minicom` against the mirror, including the display fixes in the share-a-port guide.

## What holds

The documentation index in `docs/README.md` routes readers by task, CONTRIBUTING's Documentation table gives each kind\
of text one home, and tests hold the configuration and limits references to the code. Keep these through any revision.

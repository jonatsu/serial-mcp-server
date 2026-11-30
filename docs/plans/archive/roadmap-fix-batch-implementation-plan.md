# Roadmap fix batch implementation plan

Status: implemented, 30 November 2026. All five units and the final gate are done; the\
[Execution record](#execution-record) holds the results. Basis: `main` at `41f76f8`.

## Outcome and design basis

Fix the small defects at the top of the [roadmap's fix\
list](../../roadmap.md#fix-list-after-the-documentation-overhaul) whose correct behavior the code and the documentation\
already settle, so each lands as a patch-level fix with no public-interface break. The basis is the current\
implementation and the corrected references in `docs/reference/`, which state the intended behavior; no separate design\
is needed, because no unit changes an interface. The work serves the reliable-access goal and the untrusted-agent\
constraint in [the project goals](../../goals.md).

Four fix-list items are not in this plan, because each needs a decision or evidence first:

- Ports open shared by default (since changed, see the [CHANGELOG](../../../CHANGELOG.md)) and [Newline reported as a\
  Python repr](../../roadmap.md#newline-reported-as-a-python-repr) change public results, so they need the user's\
  decision and a minor release.
- [Plugin load paths resolve against the working\
  directory](../../roadmap.md#plugin-load-paths-resolve-against-the-working-directory) needs a decision on what a\
  relative path is relative to, because the documented `.serial_mcp/plugins/name.py` form must keep working or be\
  replaced.
- [Long command lines overwrite the mirrored\
  terminal](../../roadmap.md#long-command-lines-overwrite-the-mirrored-terminal) has no confirmed cause; it waits for\
  the evidence its investigation lists.

The units are independent of one another and touch disjoint code, so they can land in any order. Each is one commit\
with its test, its documentation change, and its CHANGELOG entry under `## Unreleased`.

## Preflight

Every unit applies these, and names only its additions:

- **Rules.** Read `AGENTS.md` and each `.agents/rules/` rule whose `paths` match the files touched: tests, code\
  comments, CHANGELOG, plans and the roadmap. Load the `python-style` and `python-testing` skills before editing code\
  or tests, and `python-async-patterns` for code that awaits.
- **Test first.** Write the regression test, watch it fail against the current code, then fix, as the tests rule\
  describes.
- **Checks.** `just check` and `uv run --extra test python -m pytest tests -q` pass before each commit.
- **Documents.** Change the reference that states the behavior in the same commit, and remove the roadmap entry and its\
  fix-list line in the commit that lands the fix.
- **Review.** Each unit gets a self-review of its diff. The batch gets one independent code review and one conformance\
  review at the final gate, because every unit is small and local.

## Units

### 1. A refused open no longer touches the port

`serial.open` opens the port and builds its threads before `SerialState.add_connection` checks\
`SERIAL_MCP_MAX_CONNECTIONS`, so an open past the limit can toggle DTR and RTS and reset the device. Check the limit\
before `pyserial.Serial` runs, and hold a reservation while the open is in flight, so two concurrent opens at the limit\
cannot both proceed. Keep the check in `add_connection` as the final guard. Touches `mcp/tools/connection.py` and\
`mcp/state.py`.

Verification: a test with `max_connections=1` and one open connection shows that a second `serial.open` returns\
`limit_reached` and never constructs a serial port; a second test runs two opens concurrently at the limit and shows\
only one constructs a port. CHANGELOG: Fixed.

### 2. The data directory is found in Git worktrees and submodules

`config.py` accepts the `.git` marker only when it is a directory, but a worktree or submodule has a `.git` file.\
Accept either. Touches `config.py` and the data-directory text in `docs/reference/configuration.md`, which now states\
the limitation.

Verification: a test with a `.git` file in a temporary project places the data directory beside it. CHANGELOG: Fixed.

### 3. The write estimate counts the real frame size

`wire_seconds` in `port/pacing.py` assumes ten bits per byte. Count one start bit, the data bits, one parity bit unless\
parity is `N`, and the stop bits, and pass the connection's settings from its two callers (`port/pacing.py` and\
`mcp/tools/file.py`). Update the `SERIAL_MCP_MAX_WRITE_SECONDS` row and the wire-time row of the fixed limits in\
`docs/reference/configuration.md`, and the tool text of `serial.write` and `serial.send_file` if it states ten bits.

Verification: unit tests of the estimate for 8N1, 7E1, and 8E2; a test that a paced write just under the cap at 8N1 is\
rejected at 8E2. Because this touches `port/`, run `just integration`. CHANGELOG: Fixed.

### 4. Plugin reload reports a disabled policy

`serial.plugin.reload` looks the plugin up before checking the policy, so with plugins disabled it returns `not_found`.\
Check the policy first and return `plugins_disabled`. Touches `mcp/tools/plugin.py`; `docs/reference/tools.md` already\
documents `plugins_disabled`.

Verification: a test with plugins disabled shows `plugins_disabled`. CHANGELOG: Fixed.

### 5. Unknown tool calls end their trace

A call to an unknown tool records `tool_call_start` and no `tool_call_end`. Record the end event with `ok: false` and\
`error_code: unknown_tool`, like any other failed call. Touches `mcp/server.py` and the trace text in\
`docs/reference/tools.md` if it describes the gap.

Verification: a test calls an unknown tool and finds both events in the trace with matching fields. CHANGELOG: Fixed.

## Final gate

1. `just check`, the full test suite, and `just integration` pass on the branch head.
2. An independent code review of the branch diff, by a `code-reviewer` lane given the base and head revisions and this\
   plan, finds no open blocking issue.
3. A separate conformance review, by a fresh lane given this plan, the roadmap entries, the references, and the base\
   and head revisions, reports no material mismatch.
4. The roadmap has no entry or fix-list line for a landed unit, and the CHANGELOG has an entry for each.
5. Then the branch merges into `main`, this plan's status line is set, and the plan moves to `docs/plans/archive/`.

## Execution record

| Unit | Commit | Evidence | Notes |
| -- | -- | -- | -- |
| 1 | `2b48027`, `c734886` | `TestConnectionLimit` (no port opened past the limit; two concurrent opens at the limit open one port), red before the fix; `test_an_open_past_the_connection_limit_returns_limit_reached` through the server | The test through the server came from the conformance review. |
| 2 | `29a66cd` | `test_walk_up_git_file_of_a_worktree`, red before the fix |  |
| 3 | `a9f30af`, `c734886` | `TestWireTime` frame-bit cases; `send_file` and paced `serial.write` rejected at 8E2 under a cap that 8N1 fits, both red before the fix; `just integration` passed | pyserial on POSIX sends 2 stop bits for `stopbits=1.5` with 6 to 8 data bits, so the estimate runs 0.5 bit a byte short there. It is a cap estimate, so this was left as is. |
| 4 | `02a6d47`, `c734886` | `test_reload_with_plugins_disabled_reports_the_policy`, red before the fix | The error-code table and the plugin policy table now name reload too. |
| 5 | `c140722` | `test_unknown_tool_call_ends_its_trace`, red before the fix |  |
| Final gate | `c734886` | `just check` clean at 117 warnings; 922 tests passed; `just integration` passed on `2b48027` (the later commit changes only tests and docs); the code review found no defect; the conformance review's two documentation lines and two missing tests were fixed in `c734886`; lychee clean | Merged into `main` by fast-forward. |

# Project goals

serial-mcp-server lets any MCP-capable AI agent use serial ports, for whatever the person running it needs: device\
bring-up, debugging, test automation, or exploring an unknown device. It is a public tool, tested on Linux, and\
supported on a best-effort basis.

## Goals, in priority order

When two goals conflict, the higher one wins.

1. **Reliable access.** An agent opens, reads, and writes serial ports without losing, reordering, or stalling bytes.\
   The promise covers the server's own path: a device too slow to take bytes at full speed needs the write pacing the\
   agent sets. Signal: `just integration` passes, including its byte-exact mirror and port-log scenarios.
2. **Repeatable sessions.** A person can rerun what an agent did without an agent: scripts run through\
   `serial.script.run` and `serial_mcp_script` alike, and the port log records the wire. Signal: the integration\
   harness runs the same script both ways and gets result files of the same structure.
3. **Device knowledge that builds up.** Specs and plugins let later sessions start out knowing a device's protocol.\
   Signal: the demo device's spec and plugin work end to end against `examples/demo-device/pty_server.py`; an automated\
   check for this is tracked in the [roadmap](roadmap.md#demo-device-end-to-end-check).

## Constraints

| Constraint | Check | Source |
| -- | -- | -- |
| While the server holds a port, a person can watch it (`ro`) or type into it (`rw`) through the PTY mirror on Linux, with the bytes unchanged. | The mirror scenarios of `just integration`. | My requirement |
| The agent is not trusted: plugins stay opt-in, file access stays inside the data directories, and every tool call is traceable. Specs are the exception: the agent can register and read one from anywhere in the project directory, as the [roadmap](roadmap.md#spec-registration-reads-any-project-file) records. | `tests/test_confined_files.py`, `tests/mcp/test_plugins.py`, `tests/test_config.py`. | My decision; [SECURITY](../SECURITY.md) defines what breaks it |
| Linux is the tested platform. Windows is unsupported until CI tests it. | CI runs on Ubuntu. | My decision |
| Python 3.11 or newer. | CI tests every supported Python version and the lowest allowed dependency versions. | `pyproject.toml` |
| The public interface follows Semantic Versioning, as CONTRIBUTING's "Versions and releases" defines it. | Review at each release. | My decision |
| Releases go to GitHub only, never PyPI or the MCP registry. | The release workflow. | Upstream, which owns the PyPI name and the registry entry |
| Tests never open a real serial device. | Tests and the harness use pseudo-terminals. | My decision: devices on the host may be in use |
| Code follows AGENTS.md and CONTRIBUTING: AnyIO, one module reads the environment, layered imports, type-checked. | `just check` and the test suite. | My decision |

## Scope

In scope: one stdio MCP server per client, with serial I/O, control lines, the PTY mirror, the port log, scripts and\
`serial_mcp_script`, protocol specs, plugins, and tracing.

Undecided: network serial ports (RFC 2217 and `socket://`), which the [roadmap](roadmap.md#network-serial-ports)\
tracks.

Out of scope: HTTP or other multi-client transports, devices that are not serial ports (BLE, USB HID, CAN), and\
publishing to PyPI or the MCP registry. The server does not make a device safe from the agent. It makes the agent's\
actions visible and limitable, and the MCP client's approval prompts stay the control over writes.

## Who decides

I decide changes to these goals, their constraints, and the scope.

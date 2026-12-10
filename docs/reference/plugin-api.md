# Plugin Interface Reference

A plugin is a Python module that the server loads from the plugins directory of its data directory. This page states\
what the module must define, what it may import, how the server names and loads it, and what happens when a load fails.\
The [plugin guide](../how-to/use-plugins.md) shows how to enable, install, and write one.

The interface is the `serial_mcp_server.plugin_api` module. A name in its `__all__` changes only with a CHANGELOG\
entry, so a plugin that imports only from that module keeps working when the server's other modules move.

## Module contract

A plugin module defines these names at the top level of `<name>.py`, or of `<name>/__init__.py` for a package.

| Name | Required | Type | Meaning |
| -- | -- | -- | -- |
| `TOOLS` | yes | list of `Tool` | The MCP tool definitions the plugin adds. |
| `HANDLERS` | yes | dict | Maps each tool name to its handler. |
| `META` | no | dict | Free-form metadata that `serial.plugin.list` returns, such as `description` and `device_name_contains`. The server ignores a `META` that is not a dict. |

The set of names in `TOOLS` must equal the set of keys in `HANDLERS`. A tool without a handler, or a handler without a\
tool, makes the load fail with `plugin_error`.

Declare every argument a handler reads under `properties` in the tool's `inputSchema`. The server rejects a call with\
an argument the schema does not name, with `invalid_params`, before the handler runs. A schema that sets\
`additionalProperties`, or has no `properties`, takes any arguments, and the handler then checks them itself.

A handler is an `async` function with this signature:

```python
async def handler(state: SerialState, args: dict) -> dict: ...
```

`state` is the server's shared state, and `args` holds the arguments of the call. The handler returns a dict, normally\
built with `ok` or `err`. The server serializes it to JSON and falls back to `str()` for values JSON cannot hold.

The four handlers return an error result for most failures, for example `script_running` while a script owns the\
connection. Check `ok` in the result before reading its other keys. They raise for an unknown `connection_id`, and\
[Errors from a handler](#errors-from-a-handler) maps the exception.

## What the module exports

| Name | What it is |
| -- | -- |
| `ok(**fields)` | Returns `{"ok": True, **fields}`. |
| `err(code, message)` | Returns `{"ok": False, "error": {"code": code, "message": message}}`. |
| `SerialState` | The type of the first handler argument. |
| `Tool`, `ToolAnnotations` | The MCP types for a tool definition and its hints, such as `readOnlyHint`. The server passes the annotations to the client unchanged. |
| `handle_write` | The handler of `serial.write`. It takes that tool's arguments and returns that tool's result. |
| `handle_read` | The handler of `serial.read`, with the same rule. |
| `handle_readline` | The handler of `serial.readline`, with the same rule. |
| `handle_read_until` | The handler of `serial.read_until`, with the same rule. |

Reach the device through the four handlers, never through the port object. The server's reader thread owns reads, and\
its writer thread queues and paces every write, which keeps the port log, the PTY mirror, and a running script\
consistent. A plugin that reads the port object directly gets the port's fixed 200 ms read timeout, not the\
connection's `timeout_ms`, which sets only the handlers' default wait.

## Example

This handler serves a `demo.version` tool that sends `version` and returns the reply up to the `> ` prompt. It first\
discards output still buffered from earlier, because a read up to a prompt stops at the first prompt it finds, and a\
boot banner or an earlier reply can hold one. The module\
also needs a `TOOLS` entry for the tool, as [Module contract](#module-contract) requires.

```python
from serial_mcp_server.plugin_api import SerialState, handle_read, handle_read_until, handle_write, ok


async def version(state: SerialState, args: dict) -> dict:
    connection_id = args["connection_id"]
    # Drop output left from before, such as a boot banner, so the read below finds this command's prompt.
    await handle_read(state, {"connection_id": connection_id, "nbytes": 1_048_576, "timeout_ms": 0, "tail_bytes": 0})
    written = await handle_write(state, {"connection_id": connection_id, "data": "version", "append_newline": True})
    if not written["ok"]:
        return written
    reply = await handle_read_until(state, {"connection_id": connection_id, "delimiter": "> "})
    if not reply["ok"]:
        return reply
    return ok(version=reply["data"].removesuffix("> ").strip())


HANDLERS = {"demo.version": version}
```

A plugin does nothing with `state` except pass it to the four handlers, which find the connection from `connection_id`.\
A read that times out still returns `ok` with whatever arrived, so a plugin that needs the prompt checks that `data`\
ends with the delimiter.

## Errors from a handler

An exception that a handler raises becomes an error result, as the table maps it. The same mapping applies to every\
tool. See [Errors](tools.md#errors) for the full list of codes.

| Exception | Code |
| -- | -- |
| `KeyError` | `not_found` |
| `ValueError`, `TypeError` | `invalid_params` |
| `serial.SerialException` | `io_error` |
| `ConnectionError` | `disconnected` |
| `TimeoutError` | `timeout` |
| Any other exception, `RuntimeError` included | `internal`, with the details in the server log |

Return `err("your_code", "message")` to choose the code.

Changed in 0.3.0: a `RuntimeError` returns `internal`, and only the connection limit returns `limit_reached`. See the\
[0.3.0 changelog](../../CHANGELOG.md#030---2026-12-03).

## Names and collisions

The plugin's name is the file name without `.py`, or the package directory's name. The name `all` is reserved and\
cannot name a plugin.

A tool name must not equal the name of a built-in tool or of a tool of another loaded plugin. A load that would collide\
fails with `plugin_error`. Name tools `<device>.<action>`, with a short device name as the prefix, as in\
`demo.version`. The prefix need not match the plugin's name: the demo device's plugin is `demo_device_plugin`.

Write the dotted names in `TOOLS` and `HANDLERS`. When `SERIAL_MCP_TOOL_SEPARATOR` is set, the server replaces each dot\
in a plugin's tool names and handler keys with that separator as it loads the plugin. The agent then sees\
`demo_version`, for example.

## Plugin policy

`SERIAL_MCP_PLUGINS` sets which plugins may load. The server reads it once, at startup.

| Value | Effect |
| -- | -- |
| Unset, blank, or only commas and spaces | Plugins are disabled. Nothing loads, and `serial.plugin.load` and `serial.plugin.reload` return `plugins_disabled`. |
| `all` or `*` | Every plugin may load. |
| `name1,name2` | Only the named plugins may load. Spaces around a name are ignored. |

Matching is case-sensitive and exact. `ALL` is not `all`: it is a list with one plugin name, `ALL`. A list that\
contains `all` does not allow every plugin, because `all` is a reserved name.

The policy check runs before any plugin code does. `serial.plugin.list` reports the policy as `disabled`, `*`, or the\
allowed names as a sorted, comma-separated list. A plugin outside the list never loads. At startup, the server logs\
each discovered plugin that the list excludes at error level, and the other plugins still load.

## Discovery and loading

At startup, with plugins enabled, the server loads every allowed plugin that it finds in the plugins directory. It\
takes each `.py` file except `__init__.py`, and each subdirectory that holds an `__init__.py`, in name order. It\
ignores names that start with a dot and `__pycache__`. A plugin that fails to load is logged at error level and\
skipped, and the others still load.

`serial.plugin.load` loads one plugin while the server runs. Its `path` must lead to a file or directory inside the\
plugins directory. A relative path is looked up in the plugins directory, then in the project root, then in the\
server's working directory, so `gps.py` and `.serial_mcp/plugins/gps.py` both work wherever the server runs. The load\
imports the module and runs its top-level code, so any exception there returns `plugin_error`.

A load fails with `plugin_error` when:

- the path is outside the plugins directory, or it is neither a `.py` file nor a directory with `__init__.py`;
- the name is reserved;
- the module raises while it is imported;
- `TOOLS` is not a list, `HANDLERS` is not a dict, or their names do not match;
- a tool name collides.

## Reload and failed loads

`serial.plugin.reload` takes the name of a loaded plugin. It unloads the plugin, removes its tools, and loads the file\
again.

If that load fails, the plugin stays unloaded and its tools stay gone until a later load succeeds. `serial.plugin.list`\
no longer shows it, and a second `serial.plugin.reload` returns `not_found`. Correct the file, then call\
`serial.plugin.load` with its path.

`serial.plugin.load` on a name that is already loaded replaces the loaded plugin. If the new module fails to import or\
fails validation, the old version stays loaded. If it passes validation but one of its tool names collides, the old\
version is already unloaded, so the plugin is gone.

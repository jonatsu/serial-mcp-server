# Use plugins

A plugin is a Python module that adds device-specific tools to the server. The built-in tools speak bytes: open a port,\
write, read. A plugin turns a device's protocol into named operations, such as `demo.status` or `gps.get_position`, so\
the agent calls one tool instead of composing writes and reads, and gets parsed results back. The agent sees plugin\
tools exactly like the built-in ones, in the same tool list.

Plugins are optional. Without them the agent still reaches every device through the built-in tools, and a [protocol\
spec](../explanation/concepts.md#specs-carry-knowledge-plugins-carry-shortcuts) is often enough to teach it a\
protocol. Write a plugin when the same operations come up again and again, when a reply needs parsing, or when a\
multi-step exchange should always run the same way.

This page covers the tasks. The [plugin interface reference](../reference/plugin-api.md) states the module contract,\
the naming rules, and the policy values.

## Enabling plugins

Plugins are off by default. `SERIAL_MCP_PLUGINS` turns them on when the server starts. Set it to a comma-separated\
list of names, such as `gps,demo_device_plugin`, to allow only those. The broader option is `all`, which allows every\
plugin in the plugins directory. Names are case-sensitive.

Caution: enable only plugins you have read or trust, and prefer a name list to `all` when the directory holds code you\
have not reviewed. A plugin runs as code inside the server process, with the server's permissions: it can read and\
write files, open network connections, and drive any open port.

Set the variable where the MCP client starts the server. This example allows the demo device's plugin:

```bash
claude mcp add serial -e SERIAL_MCP_PLUGINS=demo_device_plugin -- serial_mcp
```

## Installing a plugin

Plugins live in the `plugins` directory of the data root, `.serial_mcp/plugins/` by default (`SERIAL_MCP_SPEC_ROOT`\
moves the data root). A plugin is either one file, `.serial_mcp/plugins/<name>.py`, or a package directory,\
`.serial_mcp/plugins/<name>/__init__.py`. The file or directory name is the plugin's name, which `SERIAL_MCP_PLUGINS`\
lists.

When the server starts, it loads every allowed plugin in the directory. A plugin that fails to load is logged and\
skipped, and the others still load. A plugin that the name list excludes is logged at error level and skipped. In both\
cases the plugin's tools are missing from the agent's tool list. The server writes the log to standard error, which\
most clients show in their MCP logs; [If the client cannot start the\
server](set-up-clients.md#if-the-client-cannot-start-the-server) says more. While the server runs:

- `serial.plugin.list` shows the loaded plugins, their tools, the plugins directory, and whether plugins are enabled.
- `serial.plugin.load` loads a new plugin from the plugins directory. Paths outside it are refused.
- `serial.plugin.reload` re-imports a loaded plugin after its file changes.

A relative `path` for `serial.plugin.load` is looked up in the plugins directory first, then in the project root, then\
in the server's working directory, so `gps.py` and `.serial_mcp/plugins/gps.py` both work wherever the server runs.

If a reload fails, for example on a syntax error, the plugin stays unloaded and its tools disappear. Fix the file, then\
call `serial.plugin.load` with its path. `serial.plugin.reload` returns `not_found` for a plugin that is not loaded.

The server tells the client when its tool list changes, but some clients read the list only once per session. If newly\
loaded tools do not appear, restart the client. Editing an already-loaded plugin and reloading it works without a\
restart.

To try one, copy the demo device's plugin and load it:

```bash
mkdir -p .serial_mcp/plugins
cp examples/demo-device/demo_device_plugin.py .serial_mcp/plugins/
```

Then start the server with `SERIAL_MCP_PLUGINS=demo_device_plugin` and ask the agent to open the demo device; see [the\
demo device](../../examples/demo-device/README.md).

## Writing a plugin

A plugin module defines `TOOLS`, `HANDLERS`, and optionally `META`:

```python
from serial_mcp_server.plugin_api import (
    SerialState,
    Tool,
    ToolAnnotations,
    handle_read,
    handle_read_until,
    handle_write,
    ok,
)

META = {"description": "MyDevice plugin", "device_name_contains": "MyDevice"}  # optional

TOOLS = [
    Tool(
        name="mydevice.version",
        description="Use to read the MyDevice firmware version.",
        annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True),
        inputSchema={
            "type": "object",
            "properties": {"connection_id": {"type": "string"}},
            "required": ["connection_id"],
        },
    ),
]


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


HANDLERS = {"mydevice.version": version}
```

To use this plugin, save it as `.serial_mcp/plugins/mydevice.py`, so its name is `mydevice`. Add `mydevice` to\
`SERIAL_MCP_PLUGINS` and restart the server. If the server already runs with `mydevice` allowed, call\
`serial.plugin.load` with the path `mydevice.py` instead. Then call `serial.plugin.list`: `mydevice` and its tool\
`mydevice.version` should appear in the result.

Each tool in `TOOLS` needs one handler in `HANDLERS` under the same name. Prefix each tool with a short device name, as\
in `demo.status`; the prefix need not match the plugin's file name. Keep each name unique among the built-in tools and\
the other plugins. Import only from `serial_mcp_server.plugin_api`, and reach\
the device through its `handle_*` functions rather than the port object, so the port log, the mirror, and a running\
script stay consistent. The reference lists the exports and the rules.

Write tool descriptions for the agent: say when to use the tool, what it returns, and what it changes on the device.\
Add MCP `annotations`, such as `readOnlyHint`, where they apply.

A handler can return `err("code", "message")` for a failure it expects. An exception it raises becomes an error result\
with a code the exception type picks, such as `invalid_params` for a `ValueError` and `internal` for an exception the\
reference does not list. The reference maps every type.

## Letting the agent write plugins

The agent can draft a plugin itself. After it has learned a device's protocol, from a spec or by exploring,\
`serial.plugin.template` gives it a skeleton and a path to save it at. It fills in the tools, and `serial.plugin.load`\
makes them available. Because the plugin then runs inside the server, read the code before you let the agent load it.

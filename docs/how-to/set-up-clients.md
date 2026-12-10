# Set up MCP clients

Register the server with your MCP client, so its agent gets the serial tools. Every client does the same thing\
underneath: it starts the `serial_mcp` command and talks to it over stdin and stdout, and it passes any `SERIAL_MCP_*`\
settings as environment variables. Only where the client keeps that setting differs.

Before you start, install the server so that `serial_mcp` is on your `PATH`, as the [README](../../README.md)\
describes, or use the `uvx` form under [Run without installing](#run-without-installing).

## Claude Code

Register the server from the directory of the project you work in:

```bash
claude mcp add serial -- serial_mcp
```

Pass settings with `-e` after the name, one per variable:

```bash
claude mcp add serial -e SERIAL_MCP_MIRROR=ro -e SERIAL_MCP_LOG_LEVEL=DEBUG -- serial_mcp
```

Plugins are off until you allow them with `SERIAL_MCP_PLUGINS`, which you set the same way. [Use\
plugins](use-plugins.md#enabling-plugins) says which value to choose and what a plugin can do.

To share the setup with everyone who works in a project, put it in `.mcp.json` in the project root instead, in the\
`mcpServers` shape below. Claude Code asks each person to approve a project's servers the first time it starts them.\
The [Claude Code MCP documentation](https://code.claude.com/docs/en/mcp) covers scopes and the other options.

## Clients that read an `mcpServers` file

Claude Desktop, Cursor, Gemini CLI, and a Claude Code project's `.mcp.json` all take the server in this shape:

```json
{
  "mcpServers": {
    "serial": {
      "command": "serial_mcp",
      "args": [],
      "env": {
        "SERIAL_MCP_MIRROR": "ro"
      }
    }
  }
}
```

The `env` block is optional. Its entries are `SERIAL_MCP_*` settings; this one turns on the read-only mirror.

| Client | File |
| -- | -- |
| Claude Desktop | `claude_desktop_config.json`, which Settings > Developer > Edit Config opens. It lives in `~/Library/Application Support/Claude/` on macOS, `%APPDATA%\Claude\` on Windows, and `~/.config/Claude/` on Linux. |
| Cursor | `.cursor/mcp.json` in the project, or `~/.cursor/mcp.json` for every project. |
| Gemini CLI | `.gemini/settings.json` in the project, or `~/.gemini/settings.json` for every project. |
| Claude Code | `.mcp.json` in the project root. |

Restart the client, or its MCP servers, after editing the file. Each client's own documentation has the details:\
[Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers),\
[Cursor](https://cursor.com/docs/mcp), and [Gemini\
CLI](https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md).

## VS Code with GitHub Copilot

VS Code reads `.mcp.json` in the workspace root, or `~/.copilot/mcp-config.json` for every workspace. It uses the\
`mcpServers` shape and needs `"type": "stdio"` in the server's entry:

```json
{
  "mcpServers": {
    "serial": {
      "type": "stdio",
      "command": "serial_mcp",
      "args": [],
      "env": {
        "SERIAL_MCP_MIRROR": "ro"
      }
    }
  }
}
```

Older setups keep servers in `.vscode/mcp.json` under a top-level `servers` key. That format belongs to VS Code's Local\
harness, which VS Code has deprecated and plans to remove in February 2027. Its [MCP configuration\
reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration) describes both formats.

## Codex CLI

Codex reads `~/.codex/config.toml`, or `.codex/config.toml` in a project you have marked as trusted:

```toml
[mcp_servers.serial]
command = "serial_mcp"
args = []

[mcp_servers.serial.env]
SERIAL_MCP_MIRROR = "ro"
```

The [Codex MCP documentation](https://developers.openai.com/codex/mcp) covers the other keys.

## Run without installing

[uv](https://docs.astral.sh/uv/) can fetch and run the server each time the client starts it, so nothing needs\
installing beforehand. Replace the `serial_mcp` command with `uvx` and these arguments:

```bash
claude mcp add serial -- uvx --from git+https://github.com/jonatsu/serial-mcp-server@v0.4.0 serial_mcp
```

```json
{
  "mcpServers": {
    "serial": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/jonatsu/serial-mcp-server@v0.4.0",
        "serial_mcp"
      ],
      "env": {}
    }
  }
}
```

The first start takes longer while uv downloads the server. The `@v0.4.0` at the end of the URL pins the release these\
docs describe. Without it, uv runs the repository's default branch, which can be newer than the docs. To run another\
release, replace the tag with one from the [releases page](https://github.com/jonatsu/serial-mcp-server/releases).\
Use this repository's URL: the `serial-mcp-server` package on PyPI is the upstream project, which lacks this fork's\
features.

## Update to a new release

Install the new release the way you installed the current one, with the new tag, or change the tag in the `uvx`\
`--from` argument. Then restart the MCP client, or its MCP servers: a running server keeps the version it started with,\
and the client keeps that version's tool list. To check which version answers, ask the agent to list the open\
connections; `serial.connections.list` reports `server_version`.

## Check that it works

`serial_mcp --version` prints the installed version, which shows that the command is on your `PATH`. Run by hand\
without an option, the server prints nothing and waits for a client on standard input; press Ctrl-C to end it.

Then ask the agent to list the serial ports. It calls `serial.list_ports` and shows the ports it found, or an empty\
list on a machine with none. With Claude Code, `claude mcp list` also shows whether the server connected.

## If the client cannot start the server

- **The client cannot find `serial_mcp`.** A client started from a desktop launcher often runs with a smaller\
  environment than your shell, without the directory that holds `serial_mcp` on its `PATH`. Give the full path that\
  `command -v serial_mcp` prints as the command, or use the `uvx` form, which needs only `uvx` on that `PATH`.
- **The client warns about or rejects the tool names.** The tools are named with dots, such as `serial.open`. For a\
  client that objects to dots, set `SERIAL_MCP_TOOL_SEPARATOR` to `_` in `env`, which names them `serial_open` and so\
  on.
- **The server starts and stops at once.** An invalid `SERIAL_MCP_*` value stops it with a message on standard error\
  that names every invalid variable. Most clients show that output in their MCP logs. The [configuration\
  reference](../reference/configuration.md) lists the accepted values.

## If the port will not open

If `serial.open` returns `io_error` and its message contains `Permission denied`, your user may not open the device. On\
Linux, a user opens a serial device only as a member of the group that owns the device file. The group name varies:\
`dialout` on Debian and Ubuntu, `uucp` on Arch. `ls -l` on the port you tried, such as `/dev/ttyUSB0`, prints the owner\
and then the group, as in `crw-rw---- 1 root dialout`.

Add your user to that group, replacing `<group>` with the name `ls -l` printed:

```bash
sudo usermod -aG <group> "$USER"
```

Group membership applies to new login sessions only. Log out and back in, or restart the MCP client from a new login\
session. Then `id -nG` should list the group.

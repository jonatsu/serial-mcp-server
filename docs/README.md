# Documentation

Every user and contributor document about serial-mcp-server, by what you want to do. New here? Start with [Getting\
started](getting-started.md). The [project README](../README.md) says what the server is and whether it fits your\
needs.

## Use the server

- Read when you are new and want a first working session: [Getting started](getting-started.md) connects an agent to\
  the simulated demo device, step by step.
- Read when you register the server with Claude Code, Claude Desktop, Cursor, Gemini CLI, VS Code, or Codex, or the\
  client cannot start it: [Set up MCP clients](how-to/set-up-clients.md), including fixes for a command the client\
  cannot find and for tool names it rejects.
- Read when you install a new release or the agent's tools look out of date: [Update to a new\
  release](how-to/set-up-clients.md#update-to-a-new-release).
- Read when you want to watch or type into a port in `screen` or `minicom` while the agent holds it: [Share a port with\
  the agent](how-to/share-a-port.md), including fixes for line endings and wrapping.
- Read when you want a device session to run the same way every time, from an agent or in CI:\
  [Run a serial script](how-to/run-scripts.md).
- Read when you want to understand how the server, the mirror, the port log, scripts, specs, and plugins fit\
  together: [Concepts](explanation/concepts.md).

## Look something up

- Read when you need a tool's arguments, results, or error codes: [Tools reference](reference/tools.md).
- Read when you set a `SERIAL_MCP_*` variable or hit a fixed limit:\
  [Configuration reference](reference/configuration.md).
- Read when you write or debug a script, or need `serial_mcp_script`'s options and exit statuses: [Script\
  reference](reference/scripts.md), with the language's limitations.

## Extend the server

- Read when you enable, install, or write a plugin, or let the agent draft one: [Use plugins](how-to/use-plugins.md).
- Read when you write plugin code and need what `serial_mcp_server.plugin_api` exports:\
  [Plugin API reference](reference/plugin-api.md).

## Contribute

- Read before your first change: [CONTRIBUTING](../CONTRIBUTING.md) covers setup, checks, tests, and releases.
- Read before you change the package's layers, a tool handler, cancellation, configuration loading, or the plugin\
  loader: [Internals](design/internals.md).
- Read when you want the plan behind a finished change: the [archived plans](plans/archive/).
- Read when you run the simulated demo device itself, on a PTY or a real UART, or want its spec and plugin: [Demo\
  device](../examples/demo-device/README.md).

## The project

- Read before work that could change what the project is for or what it will not do: [Project goals](goals.md), with\
  the constraints every change keeps.
- Read when you look for known defects, planned work, or the fix list: [Roadmap](roadmap.md).
- Read when long command lines overwrite the current row in a mirrored terminal: [Mirror long-line\
  investigation](investigations/mirror-long-line-overwrite.md) holds the evidence so far and what to capture.
- Read when you want the evidence behind a round of fixes to the docs and tooling: the [project reviews](reviews/).
- Read when you need what changed between releases: [CHANGELOG](../CHANGELOG.md).
- Read when you found a possible security problem: [SECURITY](../SECURITY.md) says how to report it privately.

"""Serial port MCP server for AI agents and developer tooling."""

from importlib.metadata import version

# Read once, at import: the version of the code this process runs, which stays the same when a newer release is
# installed while the server runs.
__version__ = version("serial-mcp-server")

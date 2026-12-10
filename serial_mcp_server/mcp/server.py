"""Serial MCP server – stdio transport, stateful serial tools via pyserial."""

from __future__ import annotations

import argparse
import copy
import logging
import re
import signal
import sys
import time
from collections.abc import Callable
from types import FrameType
from typing import Any, cast

import anyio
import serial as pyserial
from mcp.server import NotificationOptions, Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from serial_mcp_server import __version__, config
from serial_mcp_server.config import ConfigError, Settings
from serial_mcp_server.mcp.plugins import PluginManager
from serial_mcp_server.mcp.responses import _err, _result_text
from serial_mcp_server.mcp.state import ConnectionLimitReached, SerialState
from serial_mcp_server.mcp.stdin import StdinLines
from serial_mcp_server.mcp.tools import connection as connection_tools
from serial_mcp_server.mcp.tools import file as file_tools
from serial_mcp_server.mcp.tools import introspection as introspection_tools
from serial_mcp_server.mcp.tools import io as io_tools
from serial_mcp_server.mcp.tools import lines as lines_tools
from serial_mcp_server.mcp.tools import log as log_tools
from serial_mcp_server.mcp.tools import plugin as plugin_tools
from serial_mcp_server.mcp.tools import script as script_tools
from serial_mcp_server.mcp.tools import spec as spec_tools
from serial_mcp_server.mcp.tools import trace as trace_tools
from serial_mcp_server.mcp.trace import get_trace_buffer, init_trace
from serial_mcp_server.port.connection import exit_deadline

logger = logging.getLogger("serial_mcp_server")

# ---------------------------------------------------------------------------
# Server construction
# ---------------------------------------------------------------------------


def _apply_tool_separator(tools: list[Tool], handlers: dict[str, Any], sep: str) -> Callable[[str], str]:
    """Replace '.' with *sep* in every tool name and handler key, and in the tool names the descriptions mention.

    The tools are replaced by renamed copies, because the module-level ``TOOLS`` lists are shared by every server
    built in the process. Returns the function that renames the tool names a text mentions, for the hints and
    error messages that tool results carry.
    """
    if sep == ".":
        return str
    names = sorted((t.name for t in tools), key=len, reverse=True)
    mention = re.compile(r"(?<![\w.])(?:" + "|".join(map(re.escape, names)) + r")(?!\w)")

    def rename(text: str) -> str:
        return mention.sub(lambda m: m.group(0).replace(".", sep), text)

    tools[:] = [_renamed_tool(t, sep, rename) for t in tools]
    for old_key in list(handlers):
        new_key = old_key.replace(".", sep)
        if new_key != old_key:
            handlers[new_key] = handlers.pop(old_key)
    return rename


def _with_renamed_mentions(result: dict[str, Any], rename: Callable[[str], str]) -> dict[str, Any]:
    """Rename the tool names in a result's hint and error message; data from the device stays as it arrived."""
    if isinstance(result.get("hint"), str):
        result = {**result, "hint": rename(result["hint"])}
    error = result.get("error")
    if isinstance(error, dict) and isinstance(error.get("message"), str):
        result = {**result, "error": {**error, "message": rename(error["message"])}}
    return result


def _renamed_tool(tool: Tool, sep: str, rename: Callable[[str], str]) -> Tool:
    schema = copy.deepcopy(tool.inputSchema)
    for prop in schema.get("properties", {}).values():
        if isinstance(prop.get("description"), str):
            prop["description"] = rename(prop["description"])
    return tool.model_copy(
        update={
            "name": tool.name.replace(".", sep),
            "description": rename(tool.description) if tool.description else tool.description,
            "inputSchema": schema,
        }
    )


def _unknown_arguments_message(tool: Tool | None, arguments: dict[str, Any]) -> str | None:
    """Name the arguments *tool*'s input schema does not declare, and the ones it does, or None when all are known.

    A misspelled argument would otherwise run the tool as if it were absent. A schema that sets
    ``additionalProperties`` takes extra arguments as it says, and one without ``properties`` declares none to check
    against, so neither rejects anything.
    """
    if tool is None:
        return None
    properties = tool.inputSchema.get("properties")
    if properties is None or "additionalProperties" in tool.inputSchema:
        return None
    unknown = sorted(set(arguments) - set(properties))
    if not unknown:
        return None
    accepted = ", ".join(sorted(properties)) or "none"
    return f"{tool.name} has no argument {', '.join(unknown)}. Its arguments: {accepted}."


def build_server(settings: Settings) -> tuple[Server, SerialState]:
    state = SerialState(settings)
    # Without a version the SDK reports its own version to clients as the server's.
    server = Server("serial-mcp-server", version=__version__)

    tools: list[Tool] = (
        connection_tools.TOOLS
        + io_tools.TOOLS
        + lines_tools.TOOLS
        + introspection_tools.TOOLS
        + file_tools.TOOLS
        + log_tools.TOOLS
        + script_tools.TOOLS
        + spec_tools.TOOLS
        + trace_tools.TOOLS
        + plugin_tools.TOOLS
    )
    handlers: dict[str, Any] = {
        **connection_tools.HANDLERS,
        **io_tools.HANDLERS,
        **lines_tools.HANDLERS,
        **introspection_tools.HANDLERS,
        **file_tools.HANDLERS,
        **log_tools.HANDLERS,
        **script_tools.HANDLERS,
        **spec_tools.HANDLERS,
        **trace_tools.HANDLERS,
    }

    # --- Plugin system ---
    manager = PluginManager(
        settings.data_root / "plugins",
        tools,
        handlers,
        enabled=settings.plugins.enabled,
        allowlist=settings.plugins.allowlist,
        tool_separator=settings.tool_separator,
        project_root=settings.data_root.parent,
    )
    manager.load_all()
    handlers.update(plugin_tools.make_handlers(manager, server))

    # Rename tool names / handler keys for clients that reject dots.
    rename_mentions = _apply_tool_separator(tools, handlers, settings.tool_separator)

    @server.list_tools()
    async def _list_tools() -> list[Tool]:
        return tools

    async def _invoke(handler: Any, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Run *handler*, turning the exceptions handlers raise by convention into error responses."""
        try:
            return await handler(state, arguments)
        except KeyError as exc:
            return _err("not_found", str(exc))
        except (ValueError, TypeError) as exc:
            return _err("invalid_params", str(exc))
        except ConnectionLimitReached as exc:
            return _err("limit_reached", str(exc))
        except pyserial.SerialException as exc:
            return _err("io_error", str(exc))
        except ConnectionError as exc:
            return _err("disconnected", str(exc))
        except TimeoutError:
            return _err("timeout", "Serial operation timed out.")
        except Exception as exc:
            logger.error("Unhandled error in %s: %s", name, exc, exc_info=True)
            return _err("internal", f"Internal error in {name}. Check server logs for details.")

    @server.call_tool()
    async def _call_tool(name: str, arguments: dict[str, Any] | None) -> list[TextContent]:
        arguments = arguments or {}

        buf = get_trace_buffer()
        cid = arguments.get("connection_id")
        t0 = time.monotonic()
        if buf:
            safe_args = buf.sanitize(arguments)
            buf.emit({"event": "tool_call_start", "tool": name, "args": safe_args, "connection_id": cid})

        handler = handlers.get(name)
        unknown = _unknown_arguments_message(
            next((tool for tool in tools if tool.name == name), None), arguments
        )
        if handler is None:
            # Still falls through to the end event, so a trace reader never sees a call that did not end.
            result = _err("unknown_tool", f"No tool named {name}")
        elif unknown is not None:
            result = _err("invalid_params", unknown)
        else:
            result = _with_renamed_mentions(await _invoke(handler, name, arguments), rename_mentions)
            if result.get("ok") and "connection_id" in arguments:
                conn = state.connections.get(arguments["connection_id"])
                if conn:
                    conn.last_seen_ts = time.time()

        if buf:
            duration_ms = round((time.monotonic() - t0) * 1000, 1)
            buf.emit(
                {
                    "event": "tool_call_end",
                    "tool": name,
                    "ok": result.get("ok"),
                    "error_code": result.get("error", {}).get("code")
                    if isinstance(result.get("error"), dict)
                    else None,
                    "duration_ms": duration_ms,
                    "connection_id": cid,
                }
            )

        return _result_text(result)

    init_trace(settings)
    return server, state


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


async def _run(settings: Settings) -> None:
    server, state = build_server(settings)

    logger.info("Starting Serial MCP server (max_connections=%s)", settings.max_connections)

    _BENIGN_ASYNC = (EOFError, BrokenPipeError, anyio.ClosedResourceError, anyio.BrokenResourceError)

    try:
        # StdinLines provides the only part of AsyncFile that stdio_server uses: iteration over lines.
        stdin = cast("anyio.AsyncFile[str]", StdinLines())
        async with stdio_server(stdin=stdin) as (read_stream, write_stream):
            init_options = server.create_initialization_options(
                notification_options=NotificationOptions(tools_changed=True),
            )
            await server.run(read_stream, write_stream, init_options)
    except _BENIGN_ASYNC:
        # Normal termination — client closed stdin / streams broke.
        pass
    except BaseExceptionGroup as eg:
        # anyio wraps stream-closure errors in ExceptionGroup on Python 3.11+.
        if not all(isinstance(e, _BENIGN_ASYNC) for e in eg.exceptions):
            raise
    finally:
        with exit_deadline(FORCED_EXIT_STATUS):
            try:
                await state.shutdown()
            except Exception:
                pass
            buf = get_trace_buffer()
            if buf:
                try:
                    buf.close()
                except Exception:
                    pass


_BENIGN_SYNC = (
    KeyboardInterrupt,
    BrokenPipeError,
    EOFError,
    ConnectionError,
    anyio.ClosedResourceError,
    anyio.BrokenResourceError,
)


CONFIG_ERROR_EXIT_STATUS = 2
# The exit status when stopping the connections at exit overran ``EXIT_DEADLINE_SECONDS``.
FORCED_EXIT_STATUS = 1


def _forward_to_sigint_handler(signum: int, frame: FrameType | None) -> None:
    """Handle SIGTERM with whatever handler SIGINT has now.

    Inside ``anyio.run`` that is the asyncio runner's handler, which cancels the task running ``_run`` on the first
    signal and raises ``KeyboardInterrupt`` only on the second. Raising ``KeyboardInterrupt`` here directly would
    land in whatever task the event loop was running and escape as an unhandled exception group.
    """
    handler = signal.getsignal(signal.SIGINT)
    if callable(handler):
        handler(signal.SIGINT, frame)


def _end_on_sigterm() -> None:
    """Make SIGTERM end the server through the path Ctrl-C takes, so it exits with status 0 after the shutdown.

    Installs the forwarder only while SIGTERM has its default action and SIGINT has Python's default handler, the
    case in which the runner installs its own. A SIGTERM inherited as ignored stays ignored. When SIGINT was inherited
    as ignored, there is no runner handler to forward to, so SIGTERM keeps its default action and ends the process at
    once.
    """
    if (
        signal.getsignal(signal.SIGTERM) == signal.SIG_DFL
        and signal.getsignal(signal.SIGINT) is signal.default_int_handler
    ):
        signal.signal(signal.SIGTERM, _forward_to_sigint_handler)


def _answer_options(argv: list[str] | None) -> None:
    """Answer --help and --version, which exit, before anything waits for a client on standard input.

    Other arguments are ignored, as they always were, so a client configuration that passes some keeps working.
    """
    parser = argparse.ArgumentParser(
        prog="serial_mcp",
        description=(
            "The serial-mcp-server MCP server. It talks MCP over standard input and output, so an MCP client starts "
            "it; run by hand, it waits for a client. SERIAL_MCP_* environment variables configure it."
        ),
        epilog="Documentation: https://github.com/jonatsu/serial-mcp-server/blob/main/docs/README.md",
        # Without this, an unrelated argument such as --ver would be read as --version.
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.parse_known_args(argv)


def main(argv: list[str] | None = None) -> None:
    _answer_options(argv)
    try:
        settings = config.load()
    except ConfigError as exc:
        print(exc, file=sys.stderr)
        sys.exit(CONFIG_ERROR_EXIT_STATUS)
    logging.basicConfig(
        level=getattr(logging, settings.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stderr,
    )
    config.warn_unknown_variables()
    _end_on_sigterm()
    try:
        anyio.run(_run, settings)
    except _BENIGN_SYNC:
        pass
    except BaseExceptionGroup as eg:
        if not all(isinstance(e, _BENIGN_SYNC) for e in eg.exceptions):
            raise


if __name__ == "__main__":
    main()

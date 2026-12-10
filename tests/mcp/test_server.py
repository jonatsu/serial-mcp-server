"""Unit tests for server-level helpers and build_server wiring."""

import errno
import json
from unittest.mock import Mock

import pytest
from mcp.types import ListToolsRequest

from serial_mcp_server.mcp.responses import _err, _ok, _result_text

EXPECTED_TOOL_HINTS = {
    "serial.list_ports": {"readOnlyHint": True, "openWorldHint": True},
    "serial.open": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.close": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.connection_status": {"readOnlyHint": True, "openWorldHint": False},
    "serial.log.start": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    "serial.log.stop": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    "serial.log.status": {"readOnlyHint": True, "openWorldHint": False},
    "serial.log.mark": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    "serial.configure": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "serial.read": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.write": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.readline": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.read_until": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.flush": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.send_file": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.set_dtr": {
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": True,
        "openWorldHint": True,
    },
    "serial.set_rts": {
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": True,
        "openWorldHint": True,
    },
    "serial.pulse_dtr": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.pulse_rts": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.connections.list": {"readOnlyHint": True, "openWorldHint": False},
    "serial.spec.template": {"readOnlyHint": True, "openWorldHint": False},
    "serial.spec.register": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "serial.spec.list": {"readOnlyHint": True, "openWorldHint": False},
    "serial.spec.attach": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "serial.spec.get": {"readOnlyHint": True, "openWorldHint": False},
    "serial.spec.read": {"readOnlyHint": True, "openWorldHint": False},
    "serial.spec.search": {"readOnlyHint": True, "openWorldHint": False},
    "serial.trace.status": {"readOnlyHint": True, "openWorldHint": False},
    "serial.trace.tail": {"readOnlyHint": True, "openWorldHint": False},
    "serial.plugin.list": {"readOnlyHint": True, "openWorldHint": False},
    "serial.plugin.reload": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.plugin.template": {"readOnlyHint": True, "openWorldHint": False},
    "serial.plugin.load": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.script.run": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True},
    "serial.script.status": {"readOnlyHint": True, "openWorldHint": False},
    "serial.script.cancel": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
    "serial.script.list": {"readOnlyHint": True, "openWorldHint": False},
    "serial.script.template": {"readOnlyHint": True, "openWorldHint": False},
}

# ---------------------------------------------------------------------------
# Result format tests
# ---------------------------------------------------------------------------


class TestResultFormat:
    def test_ok_shape(self):
        r = _ok(foo="bar")
        assert r == {"ok": True, "foo": "bar"}

    def test_err_shape(self):
        r = _err("some_code", "some message")
        assert r == {"ok": False, "error": {"code": "some_code", "message": "some message"}}

    def test_result_text_is_json(self):
        payload = {"ok": True, "x": 1}
        texts = _result_text(payload)
        assert len(texts) == 1
        parsed = json.loads(texts[0].text)
        assert parsed == payload


# ---------------------------------------------------------------------------
# build_server wiring
# ---------------------------------------------------------------------------


class TestBuildServer:
    def test_the_server_reports_this_package_version(self, settings):
        from importlib.metadata import version

        from serial_mcp_server.mcp.server import build_server

        server, _state = build_server(settings)

        assert server.create_initialization_options().server_version == version("serial-mcp-server")

    def test_build_server_returns_server_and_state(self, settings):
        from serial_mcp_server.mcp.server import build_server

        server, state = build_server(settings)
        assert server is not None
        assert state is not None
        assert hasattr(state, "connections")

    async def test_client_visible_tools_have_expected_annotations(self, settings):
        from serial_mcp_server.mcp.server import build_server

        server, _state = build_server(settings)
        result = await server.request_handlers[ListToolsRequest](None)
        tools = {tool.name: tool for tool in result.root.tools}

        assert set(tools) == set(EXPECTED_TOOL_HINTS)
        for name, expected in EXPECTED_TOOL_HINTS.items():
            assert tools[name].annotations is not None
            actual = tools[name].annotations.model_dump(exclude_none=True)
            assert actual.items() >= expected.items()

    async def test_tool_annotations_are_serialized_for_mcp_clients(self, settings):
        from serial_mcp_server.mcp.server import build_server

        server, _state = build_server(settings)
        result = await server.request_handlers[ListToolsRequest](None)
        tools = {tool.name: tool for tool in result.root.tools}

        serialized = json.loads(tools["serial.write"].model_dump_json(exclude_none=True))

        assert serialized["annotations"]["readOnlyHint"] is False
        assert serialized["annotations"]["destructiveHint"] is True
        assert serialized["annotations"]["openWorldHint"] is True

    async def test_another_separator_renames_the_tools_their_text_names(self, settings):
        from serial_mcp_server.mcp.server import build_server

        server, _state = build_server(settings.model_copy(update={"tool_separator": "_"}))
        result = await server.request_handlers[ListToolsRequest](None)
        tools = result.root.tools
        dotted = {name for name in EXPECTED_TOOL_HINTS}

        assert {tool.name for tool in tools} == {name.replace(".", "_") for name in dotted}
        for tool in tools:
            texts = [tool.description or ""]
            texts += [prop.get("description", "") for prop in tool.inputSchema.get("properties", {}).values()]
            for text in texts:
                assert not [name for name in dotted if name in text], (tool.name, text)
        assert "serial_spec_list" in next(
            tool.description or "" for tool in tools if tool.name == "serial_open"
        )

    async def test_another_separator_leaves_the_default_tool_list_unchanged(self, settings):
        from serial_mcp_server.mcp.server import build_server

        build_server(settings.model_copy(update={"tool_separator": "_"}))
        server, _state = build_server(settings)
        result = await server.request_handlers[ListToolsRequest](None)

        assert {tool.name for tool in result.root.tools} == set(EXPECTED_TOOL_HINTS)
        assert "serial.spec.list" in next(
            tool.description or "" for tool in result.root.tools if tool.name == "serial.open"
        )

    async def test_another_separator_renames_the_tools_an_error_message_names(self, settings):
        from mcp.types import CallToolRequest, CallToolRequestParams

        from serial_mcp_server.mcp.server import build_server

        server, _state = build_server(settings.model_copy(update={"tool_separator": "_"}))
        request = CallToolRequest(
            method="tools/call",
            params=CallToolRequestParams(name="serial_close", arguments={"connection_id": "x"}),
        )
        result = await server.request_handlers[CallToolRequest](request)
        message = json.loads(result.root.content[0].text)["error"]["message"]

        assert "serial_connections_list" in message
        assert "serial.connections.list" not in message


async def test_unknown_tool_call_ends_its_trace(settings):
    from mcp.types import CallToolRequest, CallToolRequestParams, CallToolResult, TextContent

    from serial_mcp_server.mcp.server import build_server
    from serial_mcp_server.mcp.trace import get_trace_buffer

    server, _state = build_server(settings)
    buf = get_trace_buffer()
    assert buf is not None
    request = CallToolRequest(
        method="tools/call",
        params=CallToolRequestParams(name="serial.no_such_tool", arguments={"connection_id": "s1"}),
    )
    result = await server.request_handlers[CallToolRequest](request)
    assert isinstance(result.root, CallToolResult)
    content = result.root.content[0]
    assert isinstance(content, TextContent)

    assert json.loads(content.text)["error"]["code"] == "unknown_tool"
    start, end = buf.tail()
    assert start["event"] == "tool_call_start"
    assert end["event"] == "tool_call_end"
    assert end["tool"] == "serial.no_such_tool"
    assert end["ok"] is False
    assert end["error_code"] == "unknown_tool"
    assert end["connection_id"] == "s1"
    buf.close()


async def test_a_runtime_error_in_a_tool_is_internal_not_the_connection_limit(settings, monkeypatch):
    from mcp.types import CallToolRequest, CallToolRequestParams, CallToolResult, TextContent

    from serial_mcp_server.mcp.server import build_server
    from serial_mcp_server.mcp.tools import trace as trace_tools

    async def handler(_state, _args):
        raise RuntimeError("can't start new thread")

    monkeypatch.setitem(trace_tools.HANDLERS, "serial.trace.status", handler)
    server, _state = build_server(settings)
    request = CallToolRequest(
        method="tools/call", params=CallToolRequestParams(name="serial.trace.status", arguments={})
    )

    result = await server.request_handlers[CallToolRequest](request)

    assert isinstance(result.root, CallToolResult)
    content = result.root.content[0]
    assert isinstance(content, TextContent)
    assert json.loads(content.text)["error"]["code"] == "internal"


async def test_an_open_past_the_connection_limit_returns_limit_reached(settings, monkeypatch):
    from unittest.mock import MagicMock

    from mcp.types import CallToolRequest, CallToolRequestParams, CallToolResult, TextContent

    from serial_mcp_server.mcp.server import build_server
    from serial_mcp_server.mcp.tools import connection as connection_tools

    serial_class = MagicMock()
    monkeypatch.setattr(connection_tools.pyserial, "Serial", serial_class)
    server, state = build_server(settings.model_copy(update={"max_connections": 1}))
    state.connections["s1"] = MagicMock()
    request = CallToolRequest(
        method="tools/call",
        params=CallToolRequestParams(name="serial.open", arguments={"port": "/dev/ttyUSB0"}),
    )

    result = await server.request_handlers[CallToolRequest](request)

    assert isinstance(result.root, CallToolResult)
    content = result.root.content[0]
    assert isinstance(content, TextContent)
    assert json.loads(content.text)["error"]["code"] == "limit_reached"
    serial_class.assert_not_called()


@pytest.mark.parametrize("failure_event", ["tool_call_start", "tool_call_end"])
@pytest.mark.parametrize("handler_fails", [False, True])
async def test_trace_failure_preserves_handler_result(
    settings, monkeypatch, caplog, failure_event, handler_fails
):
    from mcp.types import CallToolRequest, CallToolRequestParams, CallToolResult, TextContent

    from serial_mcp_server.mcp.server import build_server
    from serial_mcp_server.mcp.tools import trace as trace_tools
    from serial_mcp_server.mcp.trace import get_trace_buffer

    calls = []

    async def handler(_state, _args):
        calls.append("called")
        if handler_fails:
            raise ValueError("handler rejected argument")
        return _ok(answer="handler result")

    monkeypatch.setitem(trace_tools.HANDLERS, "serial.trace.status", handler)
    server, _state = build_server(settings)
    buf = get_trace_buffer()
    assert buf is not None
    assert buf._fh is not None
    buf._fh.close()
    sink = Mock()

    def write(text):
        if json.loads(text)["event"] == failure_event:
            raise OSError(errno.ENOSPC, "private trace content")
        return len(text)

    sink.write.side_effect = write
    sink.close.side_effect = OSError(errno.EIO, "private cleanup content")
    buf._fh = sink
    request = CallToolRequest(
        method="tools/call", params=CallToolRequestParams(name="serial.trace.status", arguments={})
    )
    result = await server.request_handlers[CallToolRequest](request)
    assert isinstance(result.root, CallToolResult)
    assert isinstance(result.root.content[0], TextContent)
    payload = json.loads(result.root.content[0].text)

    assert calls == ["called"]
    if handler_fails:
        assert payload == _err("invalid_params", "handler rejected argument")
    else:
        assert payload == _ok(answer="handler result")
    assert [event["event"] for event in buf.tail()] == ["tool_call_start", "tool_call_end"]
    assert buf.status()["file_state"] == "failed"
    assert len(caplog.records) == 1
    assert "private" not in caplog.text
    buf.close()


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("count", [-1, "-1", "invalid"])
async def test_trace_tail_bad_count_becomes_invalid_params(settings, enabled, count):
    from mcp.types import CallToolRequest, CallToolRequestParams, CallToolResult, TextContent

    from serial_mcp_server.mcp.server import build_server

    server, _state = build_server(settings.model_copy(update={"trace_enabled": enabled}))
    request = CallToolRequest(
        method="tools/call",
        params=CallToolRequestParams(name="serial.trace.tail", arguments={"n": count}),
    )
    result = await server.request_handlers[CallToolRequest](request)
    assert isinstance(result.root, CallToolResult)
    assert isinstance(result.root.content[0], TextContent)
    payload = json.loads(result.root.content[0].text)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "invalid_params"


async def _call(server, name: str, arguments: dict) -> dict:
    from mcp.types import CallToolRequest, CallToolRequestParams, CallToolResult, TextContent

    request = CallToolRequest(
        method="tools/call", params=CallToolRequestParams(name=name, arguments=arguments)
    )
    result = await server.request_handlers[CallToolRequest](request)
    assert isinstance(result.root, CallToolResult)
    assert isinstance(result.root.content[0], TextContent)
    return json.loads(result.root.content[0].text)


async def test_an_undeclared_argument_is_rejected_with_the_accepted_ones(settings):
    from serial_mcp_server.mcp.server import build_server

    server, _state = build_server(settings)

    payload = await _call(server, "serial.trace.tail", {"limit": 3})

    assert payload["error"]["code"] == "invalid_params"
    assert "has no argument limit" in payload["error"]["message"]
    assert "Its arguments: n." in payload["error"]["message"]


async def test_declared_arguments_still_reach_the_tool(settings):
    from serial_mcp_server.mcp.server import build_server

    server, _state = build_server(settings)

    payload = await _call(server, "serial.trace.tail", {"n": 3})

    assert payload["ok"] is True


def test_a_schema_with_additional_properties_takes_extra_arguments():
    from mcp.types import Tool

    from serial_mcp_server.mcp.server import _unknown_arguments_message

    open_schema = Tool(
        name="plugin.any",
        inputSchema={"type": "object", "properties": {"a": {}}, "additionalProperties": True},
    )
    no_properties = Tool(name="plugin.bare", inputSchema={"type": "object"})

    assert _unknown_arguments_message(open_schema, {"a": 1, "b": 2}) is None
    assert _unknown_arguments_message(no_properties, {"b": 2}) is None

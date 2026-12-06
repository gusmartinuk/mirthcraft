"""MCP boundary: unknown filter keys must be rejected (allowlist / ADR-0012)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from jsonschema import Draft202012Validator  # type: ignore[import-untyped]

from mirthcraft.server import create_mcp_server


def _payload(result: Any) -> dict[str, Any]:
    structured = getattr(result, "structured_content", None) or getattr(
        result, "structuredContent", None
    )
    if isinstance(structured, dict):
        # Prefer rejection body from text when structured is a legacy list wrapper.
        if "ok" not in structured and hasattr(result, "content"):
            for block in result.content or []:
                text = getattr(block, "text", None)
                if text:
                    try:
                        data = json.loads(text)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(data, dict) and "ok" in data:
                        return data
        return structured
    if hasattr(result, "content"):
        for block in result.content or []:
            text = getattr(block, "text", None)
            if text:
                try:
                    data = json.loads(text)
                except json.JSONDecodeError:
                    continue
                if isinstance(data, dict):
                    return data
    return {"raw": str(result)}


def _output_schema(tool: Any) -> dict[str, Any]:
    meta = getattr(tool, "fn_metadata", None)
    if meta is not None:
        schema = getattr(meta, "output_schema", None)
        if isinstance(schema, dict):
            return schema
    schema = getattr(tool, "output_schema", None)
    return schema if isinstance(schema, dict) else {}


def _assert_structured_matches_schema(result: Any, tool: Any) -> None:
    """Mirror real MCP clients: structured_content must validate against output_schema."""
    schema = _output_schema(tool)
    if not schema:
        return
    structured = getattr(result, "structured_content", None) or getattr(
        result, "structuredContent", None
    )
    assert structured is not None, "expected structured_content on rejection"
    Draft202012Validator(schema).validate(structured)


def _server(settings_factory: Any, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    return create_mcp_server(settings_factory(target="dev"))


@pytest.mark.parametrize(
    "bad_key,hint",
    [
        ("start_date", "since"),
        ("from_date", "since"),
        ("date_from", "since"),
        ("beginDate", "since"),
        ("start", "since"),
        ("till", "until"),
        ("maxResults", "limit"),
    ],
)
def test_mcp_list_messages_rejects_unknown_keys(
    settings_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
    bad_key: str,
    hint: str,
) -> None:
    server = _server(settings_factory, monkeypatch)
    tool = server._tool_manager.get_tool("list_messages")
    assert tool is not None

    async def _call() -> Any:
        return await server.call_tool(
            "list_messages",
            {
                "channel_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                bad_key: "today",
                "limit": 3,
            },
        )

    result = asyncio.run(_call())
    assert getattr(result, "is_error", None) or getattr(result, "isError", None)
    _assert_structured_matches_schema(result, tool)
    body = _payload(result)
    assert body.get("ok") is False
    detail = str(body.get("detail") or "")
    assert bad_key in detail
    assert hint in detail


def test_mcp_count_messages_rejects_from_date(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _server(settings_factory, monkeypatch)
    tool = server._tool_manager.get_tool("count_messages")
    assert tool is not None

    async def _call() -> Any:
        return await server.call_tool(
            "count_messages",
            {
                "channel_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "from_date": "today",
            },
        )

    result = asyncio.run(_call())
    assert getattr(result, "is_error", None) or getattr(result, "isError", None)
    _assert_structured_matches_schema(result, tool)
    body = _payload(result)
    assert body.get("ok") is False
    assert "from_date" in str(body.get("detail"))


def test_mcp_search_error_messages_rejects_unknown(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Live 0.3.9 soak: rejection must satisfy output_schema (not bare list wrap)."""
    server = _server(settings_factory, monkeypatch)
    tool = server._tool_manager.get_tool("search_error_messages")
    assert tool is not None
    schema = _output_schema(tool)
    # Dict return: open object, not required=['result'] list wrapper.
    assert "result" not in (schema.get("required") or [])

    async def _call() -> Any:
        return await server.call_tool(
            "search_error_messages",
            {
                "channel_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "start_date": "today",
            },
        )

    result = asyncio.run(_call())
    assert getattr(result, "is_error", None) or getattr(result, "isError", None)
    _assert_structured_matches_schema(result, tool)
    body = _payload(result)
    assert body.get("ok") is False
    assert "start_date" in str(body.get("detail"))
    assert "since" in str(body.get("detail"))


def test_list_messages_schema_forbids_additional_properties(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _server(settings_factory, monkeypatch)
    tool = server._tool_manager.get_tool("list_messages")
    assert tool is not None
    schema = tool.parameters
    assert schema.get("additionalProperties") is False


def test_list_messages_schema_exposes_field_descriptions(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _server(settings_factory, monkeypatch)
    tool = server._tool_manager.get_tool("list_messages")
    assert tool is not None
    props = (tool.parameters or {}).get("properties") or {}
    since = props.get("since") or {}
    assert since.get("description")
    assert "today" in str(since.get("description"))


@pytest.mark.parametrize("tool_name", ["get_channel_stats", "list_channels"])
def test_mcp_allowlist_covers_non_message_tools(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch, tool_name: str
) -> None:
    """MC-130: unknown keys rejected on tools outside the message-query set."""
    server = _server(settings_factory, monkeypatch)
    tool = server._tool_manager.get_tool(tool_name)
    assert tool is not None
    assert (tool.parameters or {}).get("additionalProperties") is False

    args: dict[str, Any] = {"bogus_key": 1}
    if tool_name == "get_channel_stats":
        args["channel_id"] = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"

    async def _call() -> Any:
        return await server.call_tool(tool_name, args)

    result = asyncio.run(_call())
    assert getattr(result, "is_error", None) or getattr(result, "isError", None)
    _assert_structured_matches_schema(result, tool)
    body = _payload(result)
    assert body.get("ok") is False
    assert "bogus_key" in str(body.get("detail"))

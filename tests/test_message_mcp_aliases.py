"""MCP boundary: unknown filter keys must be rejected (allowlist / ADR-0012)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from mirthcraft.server import create_mcp_server


def _payload(result: Any) -> dict[str, Any]:
    structured = getattr(result, "structured_content", None) or getattr(
        result, "structuredContent", None
    )
    if isinstance(structured, dict):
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

    async def _call() -> Any:
        return await server.call_tool(
            "list_messages",
            {
                "channel_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                bad_key: "today",
                "limit": 3,
            },
        )

    body = _payload(asyncio.run(_call()))
    assert body.get("ok") is False
    detail = str(body.get("detail") or "")
    assert bad_key in detail
    assert hint in detail


def test_mcp_count_messages_rejects_from_date(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _server(settings_factory, monkeypatch)

    async def _call() -> Any:
        return await server.call_tool(
            "count_messages",
            {
                "channel_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "from_date": "today",
            },
        )

    body = _payload(asyncio.run(_call()))
    assert body.get("ok") is False
    assert "from_date" in str(body.get("detail"))


def test_mcp_search_error_messages_rejects_unknown(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _server(settings_factory, monkeypatch)

    async def _call() -> Any:
        return await server.call_tool(
            "search_error_messages",
            {
                "channel_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "start_date": "today",
            },
        )

    body = _payload(asyncio.run(_call()))
    assert body.get("ok") is False
    assert "start_date" in str(body.get("detail"))


def test_list_messages_schema_forbids_additional_properties(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _server(settings_factory, monkeypatch)
    tool = server._tool_manager.get_tool("list_messages")
    assert tool is not None
    schema = tool.parameters
    assert schema.get("additionalProperties") is False

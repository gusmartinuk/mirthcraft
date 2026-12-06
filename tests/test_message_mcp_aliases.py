"""MCP boundary: trap aliases must reach the tool body (not be silently stripped)."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from mirthcraft.server import create_mcp_server


def _text_payload(result: Any) -> str:
    # MCP CallToolResult may be structured or text content.
    if hasattr(result, "structuredContent") and result.structuredContent:
        return json.dumps(result.structuredContent)
    if hasattr(result, "content"):
        parts = []
        for block in result.content or []:
            text = getattr(block, "text", None)
            if text:
                parts.append(text)
        return "\n".join(parts)
    return str(result)


def test_mcp_list_messages_rejects_start_date(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    settings = settings_factory(target="dev")
    server = create_mcp_server(settings)

    async def _call() -> Any:
        return await server.call_tool(
            "list_messages",
            {
                "channel_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                "start_date": "2026-12-06",
                "limit": 3,
            },
        )

    result = asyncio.run(_call())
    blob = _text_payload(result)
    assert "start_date" in blob
    assert "since" in blob
    # Must not look like a successful filtered list.
    assert '"ok": false' in blob or '"ok":false' in blob or "Unsupported filter" in blob

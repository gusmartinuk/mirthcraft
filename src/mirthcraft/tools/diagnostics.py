"""Diagnostics MCP tool implementations with mandatory redaction."""

from __future__ import annotations

from typing import Any, cast

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.core.redactor import Redactor


async def get_channel_stats(client: MirthClient, channel_id: str) -> dict[str, Any]:
    return await client.get_channel_statistics(channel_id)


async def search_error_messages(
    client: MirthClient,
    redactor: Redactor,
    channel_id: str,
    *,
    limit: int = 20,
) -> list[dict[str, Any]]:
    messages = await client.search_messages(channel_id, status="ERROR", limit=limit)
    return [cast(dict[str, Any], redact_message(msg, redactor)) for msg in messages]


async def get_message_trace(
    client: MirthClient,
    redactor: Redactor,
    channel_id: str,
    message_id: str,
) -> dict[str, Any]:
    message = await client.get_message(channel_id, message_id)
    return cast(dict[str, Any], redact_message(message, redactor))


async def search_server_events(
    client: MirthClient,
    redactor: Redactor,
    *,
    limit: int = 20,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """List server events from ``GET /api/events`` (redacted; not mirth.log files)."""
    events = await client.list_events(limit=limit, offset=offset)
    return [cast(dict[str, Any], redactor.redact_mirth_payload(event)) for event in events]


def redact_message(message: Any, redactor: Redactor) -> Any:
    """Public helper: deep-redact OIE/Mirth message JSON (any nesting)."""
    return redactor.redact_mirth_payload(message)

"""Diagnostics MCP tool implementations with mandatory redaction."""

from __future__ import annotations

from typing import Any, cast

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.core.redactor import Redactor


async def get_channel_stats(client: MirthClient, channel_id: str) -> dict[str, Any]:
    stats = await client.get_channel_statistics(channel_id)
    if not isinstance(stats, dict):
        stats = {"raw": stats}
    # Lifetime Mirth counters (not message-table window counts).
    return {
        **stats,
        "lifetime_counters": True,
        "note": (
            "These are Mirth channel lifetime statistics (received/sent/error/filtered/"
            "queued), not time-window message-table counts. For 'how many ERROR today' "
            "use count_messages(channel_id=..., status=['ERROR'], since='today')."
        ),
    }


async def search_error_messages(
    client: MirthClient,
    redactor: Redactor,
    channel_id: str,
    *,
    limit: int = 20,
    since: str | None = None,
    until: str | None = None,
    text: str | None = None,
    control_id: str | None = None,
    require_since: bool = False,
) -> dict[str, Any]:
    """Compatibility shim: ERROR messages with content via ``list_messages``.

    Returns the same dict shape as ``list_messages`` (not a bare list) so MCP
    output-schema validation accepts allowlist rejections (``ok:false``).
    """
    from mirthcraft.tools.messages import list_messages

    result = await list_messages(
        client,
        redactor,
        channel_id=channel_id,
        status=["ERROR"],
        since=since,
        until=until,
        text=text,
        control_id=control_id,
        include_content=True,
        limit=limit,
        require_since=require_since,
    )
    note = str(result.get("note") or "")
    shim_note = (
        "search_error_messages shim: status=ERROR with include_content=true. "
        "Prefer list_messages for summaries."
    )
    result["note"] = f"{note} {shim_note}".strip() if note else shim_note
    return result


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

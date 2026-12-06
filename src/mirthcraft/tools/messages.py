"""MCP message list/count tools with fail-closed filters (ADR-0012)."""

from __future__ import annotations

from typing import Any, cast

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.core.message_filters import (
    MAX_CALL_CHARS,
    MAX_LIMIT,
    MessageFilterError,
    MessageQueryFilters,
    build_message_filters,
)
from mirthcraft.core.redactor import Redactor
from mirthcraft.tools.diagnostics import redact_message


def _error(detail: str, **extra: Any) -> dict[str, Any]:
    return {"ok": False, "detail": detail, **extra}


def _message_id(raw: dict[str, Any]) -> int | None:
    for key in ("messageId", "id"):
        value = raw.get(key)
        try:
            if value is not None:
                return int(value)
        except (TypeError, ValueError):
            continue
    return None


def _summary_item(raw: dict[str, Any], redactor: Redactor) -> dict[str, Any] | None:
    """Whitelist summary fields; fail-closed if redaction throws."""
    try:
        item: dict[str, Any] = {
            "message_id": raw.get("messageId", raw.get("id")),
            "server_id": raw.get("serverId"),
            "received_date": raw.get("receivedDate"),
            "processed": raw.get("processed"),
            "untrusted_message_content": False,
        }
        # Top-level status is uncommon; derive from connector messages when present.
        status = raw.get("status")
        connector = raw.get("connectorMessages")
        statuses: list[str] = []
        if isinstance(connector, dict):
            entries = connector.get("entry", connector)
            rows = entries if isinstance(entries, list) else [entries]
            for row in rows:
                if not isinstance(row, dict):
                    continue
                cm = row.get("connectorMessage", row)
                if not isinstance(cm, dict):
                    continue
                st = cm.get("status")
                if st:
                    statuses.append(str(st))
                if item.get("received_date") is None and cm.get("receivedDate") is not None:
                    item["received_date"] = cm.get("receivedDate")
        if status:
            item["status"] = status
        elif statuses:
            item["status"] = statuses[0]
            item["statuses"] = statuses
        return cast(dict[str, Any], redact_message(item, redactor))
    except Exception:
        return None


def _full_item(raw: dict[str, Any], redactor: Redactor) -> dict[str, Any] | None:
    try:
        return cast(dict[str, Any], redact_message(raw, redactor))
    except Exception:
        return None


def _range_meta(filters: MessageQueryFilters) -> dict[str, Any]:
    return {
        "timezone": filters.timezone,
        "since": filters.since_raw,
        "until": filters.until_raw,
        "start_date": filters.start_date,
        "end_date": filters.end_date,
        "status": list(filters.statuses),
        "text_search_set": bool(filters.text_search),
    }


def _alias_kwargs(
    *,
    start_date: str | None,
    end_date: str | None,
    startDate: str | None,
    endDate: str | None,
    maxResults: int | None,
    patient_id: str | None,
) -> dict[str, Any]:
    return {
        "start_date": start_date,
        "end_date": end_date,
        "startDate": startDate,
        "endDate": endDate,
        "maxResults": maxResults,
        "patient_id": patient_id,
    }


async def count_messages(
    client: MirthClient,
    *,
    channel_id: str,
    status: Any = None,
    since: str | None = None,
    until: str | None = None,
    text: str | None = None,
    control_id: str | None = None,
    require_since: bool = False,
    start_date: str | None = None,
    end_date: str | None = None,
    startDate: str | None = None,
    endDate: str | None = None,
    maxResults: int | None = None,
    patient_id: str | None = None,
) -> dict[str, Any]:
    try:
        filters = build_message_filters(
            channel_id=channel_id,
            status=status,
            since=since,
            until=until,
            text=text,
            control_id=control_id,
            require_since=require_since,
            **_alias_kwargs(
                start_date=start_date,
                end_date=end_date,
                startDate=startDate,
                endDate=endDate,
                maxResults=maxResults,
                patient_id=patient_id,
            ),
        )
    except MessageFilterError as exc:
        return _error(str(exc))

    try:
        total = await client.count_messages(
            filters.channel_id, params=filters.as_count_params()
        )
    except MirthApiError as exc:
        return _error(str(exc), range=_range_meta(filters))

    return {
        "ok": True,
        "total": total,
        "count": total,
        "matched": total,
        "range": _range_meta(filters),
        "mirth_params": [list(p) for p in filters.as_count_params()],
        "note": (
            "total is the Mirth message-table count for the filters (not lifetime "
            "channel statistics). Use get_channel_stats for lifetime counters."
        ),
    }


async def list_messages(
    client: MirthClient,
    redactor: Redactor,
    *,
    channel_id: str,
    status: Any = None,
    since: str | None = None,
    until: str | None = None,
    text: str | None = None,
    control_id: str | None = None,
    include_content: bool = False,
    limit: int = 20,
    offset: int = 0,
    require_since: bool = False,
    start_date: str | None = None,
    end_date: str | None = None,
    startDate: str | None = None,
    endDate: str | None = None,
    maxResults: int | None = None,
    patient_id: str | None = None,
) -> dict[str, Any]:
    try:
        filters = build_message_filters(
            channel_id=channel_id,
            status=status,
            since=since,
            until=until,
            text=text,
            control_id=control_id,
            include_content=include_content,
            limit=limit,
            offset=offset,
            require_since=require_since,
            **_alias_kwargs(
                start_date=start_date,
                end_date=end_date,
                startDate=startDate,
                endDate=endDate,
                maxResults=maxResults,
                patient_id=patient_id,
            ),
        )
    except MessageFilterError as exc:
        return _error(str(exc))

    requested_limit = limit
    try:
        raw_items = await client.search_messages(
            filters.channel_id, params=filters.as_httpx_params()
        )
    except MirthApiError as exc:
        return _error(str(exc), range=_range_meta(filters))

    items: list[dict[str, Any]] = []
    redaction_failed = 0
    newest_id: int | None = None
    oldest_id: int | None = None
    used_chars = 0
    truncated = False
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        mid = _message_id(raw)
        if mid is not None:
            newest_id = mid if newest_id is None else max(newest_id, mid)
            oldest_id = mid if oldest_id is None else min(oldest_id, mid)
        safe = (
            _full_item(raw, redactor)
            if filters.include_content
            else _summary_item(raw, redactor)
        )
        if safe is None:
            redaction_failed += 1
            continue
        if filters.include_content:
            payload_chars = len(str(safe))
            if used_chars + payload_chars > MAX_CALL_CHARS:
                truncated = True
                break
            used_chars += payload_chars
        items.append(safe)

    matched = len(items)
    try:
        raw_requested = int(requested_limit)
    except (TypeError, ValueError):
        raw_requested = filters.limit
    limit_was_capped = raw_requested > MAX_LIMIT
    # window_full: Mirth returned a full page (more rows may exist).
    window_full = len(raw_items) >= filters.limit
    # truncated: request was capped, or content byte budget cut the page.
    # A full page alone is NOT truncated (use window_full + offset to page).
    truncated = truncated or limit_was_capped

    return {
        "ok": True,
        "items": items,
        "count": matched,
        "matched": matched,
        "scanned": len(raw_items),
        "limit": filters.limit,
        "offset": filters.offset,
        "include_content": filters.include_content,
        "newest_id": newest_id,
        "oldest_id": oldest_id,
        "truncated": truncated,
        "window_full": window_full,
        "redaction_failed": redaction_failed,
        "range": _range_meta(filters),
        "mirth_params": [list(p) for p in filters.as_httpx_params()],
        "note": (
            "include_content defaults to false (summary fields only). "
            "Use get_message_trace for a single full message. "
            "truncated=true means the client capped limit or hit the content byte budget; "
            "window_full=true means Mirth returned a full page (more may exist; page with "
            "offset). Prefer count_messages for totals."
        ),
    }

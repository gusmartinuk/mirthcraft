"""Discovery MCP tool implementations (Phase 1)."""

from __future__ import annotations

import asyncio
from typing import Any

from mirthcraft.client.endpoints import ApiPaths
from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.core.connections import (
    ConnectionMapBuilder,
    filter_connections,
    resolve_safe_config_map,
)
from mirthcraft.core.redactor import Redactor, normalize_xstream_string_map
from mirthcraft.core.topology import TopologyBuilder


async def get_server_info(client: MirthClient) -> dict[str, Any]:
    about: dict[str, Any] = {}
    status: dict[str, Any] = {}
    system_info: dict[str, Any] = {}
    try:
        about = await client.get_server_about()
    except Exception as exc:  # noqa: BLE001
        about = {"error": str(exc)}
    try:
        status = await client.get_server_status()
    except Exception as exc:  # noqa: BLE001
        status = {"error": str(exc)}
    try:
        system_info = await client.get_system_info()
    except Exception as exc:  # noqa: BLE001
        system_info = {"error": str(exc)}

    channel_count: int | None = None
    deployed_count: int | None = None
    started_count: int | None = None
    channel_summary: dict[str, Any]
    try:
        summaries = await client.list_channel_summaries()
        statuses = await client.get_channel_statuses()
        running = sum(
            1
            for item in statuses
            if str(item.get("state") or item.get("status") or "").upper() == "STARTED"
        )
        channel_count = len(summaries)
        deployed_count = len(statuses)
        started_count = running
        channel_summary = {
            "ok": True,
            "source": "idsAndNames",
            "channel_count": channel_count,
            "deployed_count": deployed_count,
            "started_count": started_count,
        }
    except MirthApiError as exc:
        channel_summary = {
            "ok": False,
            "method": exc.method or "GET",
            "path": exc.path or ApiPaths.CHANNELS_IDS_AND_NAMES,
            "status_code": exc.status_code,
            "detail": exc.format_summary(),
        }

    return {
        "about": about,
        "status": status,
        "system_info": system_info,
        "channel_count": channel_count,
        "deployed_count": deployed_count,
        "started_count": started_count,
        "channel_summary": channel_summary,
        "base_url": client.profile.base_url,
        "policy": client.profile.policy.value,
    }


async def list_channels(
    client: MirthClient,
    *,
    name_contains: str | None = None,
    state: str | None = None,
    limit: int | None = None,
    offset: int = 0,
) -> list[dict[str, Any]]:
    if offset < 0:
        raise ValueError("offset must be >= 0")
    if limit is not None and limit <= 0:
        raise ValueError("limit must be > 0")

    summaries = await client.list_channel_summaries()
    status_rows = await client.get_channel_statuses()
    statuses: dict[str, dict[str, Any]] = {}
    for item in status_rows:
        channel_obj = item.get("channel")
        channel_id = (
            item.get("channelId")
            or (channel_obj.get("id") if isinstance(channel_obj, dict) else None)
            or item.get("id")
        )
        if channel_id:
            statuses[str(channel_id)] = item

    name_needle = name_contains.strip().lower() if name_contains and name_contains.strip() else None
    wanted_states = (
        {tok.strip().upper() for tok in state.split(",") if tok.strip()}
        if state and state.strip()
        else None
    )

    result: list[dict[str, Any]] = []
    for channel in summaries:
        channel_id = str(channel.get("id") or "")
        cname = channel.get("name")
        status = statuses.get(channel_id) or {}
        ch_state = status.get("state") or status.get("status") or status.get("channelState")
        if name_needle is not None and name_needle not in str(cname or "").lower():
            continue
        if wanted_states is not None:
            eff_state = str(ch_state or "UNDEPLOYED").upper()
            if eff_state not in wanted_states:
                continue
        result.append(
            {
                "id": channel_id,
                "name": cname,
                "description": None,
                "revision": status.get("revision"),
                "state": ch_state,
            }
        )
    if limit is not None:
        return result[offset : offset + limit]
    return result[offset:]


async def get_channel_topology(
    client: MirthClient,
    channel_ids: list[str] | None = None,
    *,
    redactor: Redactor | None = None,
) -> dict[str, Any]:
    channels = await client.list_channels()
    selected = channels
    if channel_ids:
        wanted = set(channel_ids)
        selected = [c for c in channels if str(c.get("id")) in wanted]
    xml_map: dict[str, str] = {}
    for channel in selected:
        cid = str(channel.get("id"))
        xml_map[cid] = await client.get_channel_xml(cid)
    template_names: list[str] = []
    try:
        templates = await client.list_code_templates()
        for library in templates:
            for tmpl in library.get("codeTemplates") or []:
                if isinstance(tmpl, dict) and tmpl.get("name"):
                    template_names.append(str(tmpl["name"]))
    except MirthApiError:
        template_names = []
    safe_cfg: dict[str, dict[str, Any]] = {}
    try:
        raw_cfg = await client.get_configuration_map()
        safe_cfg = resolve_safe_config_map(raw_cfg, redactor)
    except MirthApiError:
        safe_cfg = {}
    return TopologyBuilder().build_from_channel_xml(
        xml_map,
        code_template_names=template_names,
        safe_config_map=safe_cfg,
    )


async def get_connection_map(
    client: MirthClient,
    redactor: Redactor,
    *,
    role: str | None = None,
    category: str | None = None,
    scheme: str | None = None,
    transport: str | None = None,
    state: str | None = None,
    enabled_only: bool = False,
    uses_config_map: bool | None = None,
    query: str | None = None,
    channel_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Build a secret-free, filterable inventory of all channel connectors and JS routes."""
    summaries = await client.list_channel_summaries()
    names_by_id = {str(c.get("id")): str(c.get("name") or "") for c in summaries if c.get("id")}
    selected = summaries
    if channel_ids:
        wanted = set(channel_ids)
        selected = [c for c in summaries if str(c.get("id")) in wanted]

    statuses_by_id: dict[str, dict[str, Any]] = {}
    try:
        statuses = await client.get_channel_statuses()
        statuses_by_id = {
            str(s.get("channelId") or s.get("id")): s
            for s in statuses
            if s.get("channelId") or s.get("id")
        }
    except MirthApiError:
        statuses_by_id = {}

    safe_cfg: dict[str, dict[str, Any]] = {}
    try:
        raw_cfg = await client.get_configuration_map()
        safe_cfg = resolve_safe_config_map(raw_cfg, redactor)
    except MirthApiError:
        safe_cfg = {}

    sem = asyncio.Semaphore(8)
    xml_map: dict[str, str] = {}
    errors: list[dict[str, Any]] = []

    async def _fetch_one(cid: str, cname: str) -> None:
        async with sem:
            try:
                xml_map[cid] = await client.get_channel_xml(cid)
            except MirthApiError as exc:
                errors.append(
                    {
                        "channel_id": cid,
                        "channel_name": cname,
                        "status_code": exc.status_code,
                        "detail": exc.format_summary(),
                    }
                )

    await asyncio.gather(
        *[
            _fetch_one(str(c.get("id")), str(c.get("name") or ""))
            for c in selected
            if c.get("id")
        ]
    )

    built = ConnectionMapBuilder().build(
        xml_map,
        statuses_by_id=statuses_by_id,
        safe_config_map=safe_cfg,
        channel_names_by_id=names_by_id,
    )
    filtered = filter_connections(
        built["connections"],
        role=role,
        category=category,
        scheme=scheme,
        transport=transport,
        state=state,
        enabled_only=enabled_only,
        uses_config_map=uses_config_map,
        query=query,
    )

    filtered_js_routes = built["js_routes"]
    if query:
        q_low = query.strip().lower()
        filtered_js_routes = [
            r for r in filtered_js_routes if q_low in str(r).lower()
        ]

    return {
        "channel_count": built["channel_count"],
        "total_connections": built["connection_count"],
        "matched_connections": len(filtered),
        "by_category": built["by_category"],
        "by_scheme": built["by_scheme"],
        "connections": filtered,
        "js_routes": filtered_js_routes,
        "errors": errors,
    }


async def get_config_map_keys(client: MirthClient, redactor: Redactor) -> dict[str, Any]:
    raw = await client.get_configuration_map()
    normalized = normalize_xstream_string_map(raw)
    masked = redactor.mask_config_map(normalized)
    return {"keys": sorted(masked.keys()), "values": masked}

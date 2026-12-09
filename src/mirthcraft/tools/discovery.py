"""Discovery MCP tool implementations (Phase 1)."""

from __future__ import annotations

from typing import Any

from mirthcraft.client.endpoints import ApiPaths
from mirthcraft.client.mirth_api import MirthApiError, MirthClient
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


async def list_channels(client: MirthClient) -> list[dict[str, Any]]:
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
    result: list[dict[str, Any]] = []
    for channel in summaries:
        channel_id = str(channel.get("id") or "")
        status = statuses.get(channel_id) or {}
        result.append(
            {
                "id": channel_id,
                "name": channel.get("name"),
                "description": None,
                "revision": status.get("revision"),
                "state": status.get("state") or status.get("status") or status.get("channelState"),
            }
        )
    return result


async def get_channel_topology(
    client: MirthClient,
    channel_ids: list[str] | None = None,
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
    return TopologyBuilder().build_from_channel_xml(xml_map, code_template_names=template_names)


async def get_config_map_keys(client: MirthClient, redactor: Redactor) -> dict[str, Any]:
    raw = await client.get_configuration_map()
    normalized = normalize_xstream_string_map(raw)
    masked = redactor.mask_config_map(normalized)
    return {"keys": sorted(masked.keys()), "values": masked}

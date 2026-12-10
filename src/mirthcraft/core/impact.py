"""Reverse dependency and blast-radius impact analysis for Mirth/OIE (MC-153)."""

from __future__ import annotations

import asyncio
import re
from collections import deque
from typing import Any

from lxml import etree

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.core.connections import (
    ConnectionMapBuilder,
    resolve_safe_config_map,
)
from mirthcraft.core.redactor import Redactor
from mirthcraft.core.xml_engine import _find_child, _local, _text
from mirthcraft.core.xml_safe import fromstring_safe

_CFG_JS_RE = re.compile(
    r"""(?:configurationMap\.get|\$cfg)\s*\(\s*['"]([^'"]+)['"]\s*\)""",
    re.IGNORECASE,
)
_GLOBAL_PUT_RE = re.compile(
    r"""\b(globalMap|globalChannelMap)\.put\s*\(\s*['"]([^'"]+)['"]\s*,"""
    r"""|\$(g|gc)\s*\(\s*['"]([^'"]+)['"]\s*,""",
    re.IGNORECASE,
)
_GLOBAL_GET_RE = re.compile(
    r"""\b(globalMap|globalChannelMap)\.get\s*\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|\$(g|gc)\s*\(\s*['"]([^'"]+)['"]\s*\)""",
    re.IGNORECASE,
)


def _iter_named_scripts(channel: etree._Element) -> list[tuple[str, str]]:
    """Return ``[(location_label, script_text)]`` for every script inside a channel."""
    out: list[tuple[str, str]] = []
    for tag, label in (
        ("deployScript", "deploy"),
        ("undeployScript", "undeploy"),
        ("preprocessorScript", "preprocessor"),
        ("preprocessingScript", "preprocessor"),
        ("postprocessorScript", "postprocessor"),
        ("postprocessingScript", "postprocessor"),
    ):
        node = _find_child(channel, tag)
        if node is not None and node.text and node.text.strip():
            out.append((label, node.text))

    src = _find_child(channel, "sourceConnector")
    if src is not None:
        _collect_connector_scripts(src, "source", out)

    dests = _find_child(channel, "destinationConnectors")
    if dests is not None:
        for idx, dest in enumerate(dests, start=1):
            if _local(dest.tag) != "connector":
                continue
            dname = _text(_find_child(dest, "name")).strip() or f"dest_{idx}"
            _collect_connector_scripts(dest, f"destination:{dname}", out)
    return out


def _collect_connector_scripts(
    connector: etree._Element,
    prefix: str,
    out: list[tuple[str, str]],
) -> None:
    for elem in connector.iter():
        tag = _local(elem.tag)
        if tag in {"script", "code"} and elem.text and elem.text.strip():
            out.append((prefix, elem.text))


class ImpactAnalyzer:
    """Compute blast radius for a channel, Code Template, ConfigMap key, or globalMap key."""

    def analyze(
        self,
        channel_xmls: dict[str, str],
        *,
        statuses_by_id: dict[str, dict[str, Any]] | None = None,
        safe_config_map: dict[str, dict[str, Any]] | None = None,
        channel_names_by_id: dict[str, str] | None = None,
        channel_id: str | None = None,
        code_template: str | None = None,
        config_map_key: str | None = None,
        global_map_key: str | None = None,
    ) -> dict[str, Any]:
        if not any([channel_id, code_template, config_map_key, global_map_key]):
            raise ValueError(
                "Provide at least one target to analyze: "
                "channel_id, code_template, config_map_key, or global_map_key."
            )

        statuses = statuses_by_id or {}
        cfg = safe_config_map or {}
        built = ConnectionMapBuilder().build(
            channel_xmls,
            statuses_by_id=statuses,
            safe_config_map=cfg,
            channel_names_by_id=channel_names_by_id,
        )

        # Build id <-> name and channel graph
        id_to_name: dict[str, str] = dict(channel_names_by_id or {})
        parsed_channels: dict[str, etree._Element] = {}
        for cid, xml_text in channel_xmls.items():
            root = fromstring_safe(xml_text.encode("utf-8"))
            ch = root if _local(root.tag) == "channel" else root.find(".//channel")
            if ch is None:
                continue
            cname = _text(_find_child(ch, "name")).strip() or id_to_name.get(cid) or cid
            id_to_name[cid] = cname
            parsed_channels[cid] = ch

        # Build directed channel routing edges (Channel Writer + JS routes)
        downstream: dict[str, list[dict[str, str]]] = {}
        upstream: dict[str, list[dict[str, str]]] = {}

        def _add_edge(src_id: str, dst_id: str, via: str) -> None:
            if not src_id or not dst_id or dst_id.lower() == "none":
                return
            edge = {
                "from_id": src_id,
                "from_name": id_to_name.get(src_id, src_id),
                "to_id": dst_id,
                "to_name": id_to_name.get(dst_id, dst_id),
                "via": via,
            }
            downstream.setdefault(src_id, []).append(edge)
            upstream.setdefault(dst_id, []).append(edge)

        for conn in built["connections"]:
            if conn["category"] == "channel":
                ep = conn.get("resolved_endpoint") or conn.get("endpoint") or {}
                tid = str(ep.get("target_channel_id") or "")
                if tid:
                    _add_edge(conn["channel_id"], tid, f"Channel Writer ({conn['connector_name']})")

        for route in built["js_routes"]:
            tid = str(route.get("target_channel_id") or "")
            if tid:
                via = f"JS {route['method']}"
                if route.get("config_map_key"):
                    via += f" (configMap:{route['config_map_key']})"
                _add_edge(route["channel_id"], tid, via)

        result: dict[str, Any] = {
            "ok": True,
            "channels_scanned": len(parsed_channels),
        }

        # 1. Channel blast radius (upstream feeders + transitive downstream dependents)
        if channel_id:
            target_cid = channel_id.strip()
            # Also allow matching by channel name
            if target_cid not in parsed_channels:
                for cid, cname in id_to_name.items():
                    if cname.lower() == target_cid.lower():
                        target_cid = cid
                        break

            # BFS downstream
            visited: dict[str, int] = {target_cid: 0}
            queue: deque[tuple[str, int]] = deque([(target_cid, 0)])
            downstream_hits: list[dict[str, Any]] = []
            while queue:
                curr, depth = queue.popleft()
                for edge in downstream.get(curr, []):
                    nxt = edge["to_id"]
                    if nxt not in visited:
                        visited[nxt] = depth + 1
                        queue.append((nxt, depth + 1))
                        downstream_hits.append(
                            {
                                "channel_id": nxt,
                                "channel_name": edge["to_name"],
                                "state": (statuses.get(nxt) or {}).get("state", "UNDEPLOYED"),
                                "depth": depth + 1,
                                "via": edge["via"],
                                "from_channel": edge["from_name"],
                            }
                        )

            upstream_hits = [
                {
                    "channel_id": e["from_id"],
                    "channel_name": e["from_name"],
                    "state": (statuses.get(e["from_id"]) or {}).get("state", "UNDEPLOYED"),
                    "via": e["via"],
                }
                for e in upstream.get(target_cid, [])
            ]
            result["channel_impact"] = {
                "channel_id": target_cid,
                "channel_name": id_to_name.get(target_cid, target_cid),
                "upstream_count": len(upstream_hits),
                "downstream_count": len(downstream_hits),
                "upstream_feeders": upstream_hits,
                "downstream_dependents": downstream_hits,
            }

        # 2. Code Template call-site impact
        if code_template:
            needle = code_template.strip()
            call_re = re.compile(rf"\b{re.escape(needle)}\s*\(")
            ct_hits: list[dict[str, Any]] = []
            for cid, ch in parsed_channels.items():
                locs = sorted(
                    {
                        loc
                        for loc, script in _iter_named_scripts(ch)
                        if call_re.search(script)
                    }
                )
                if locs:
                    ct_hits.append(
                        {
                            "channel_id": cid,
                            "channel_name": id_to_name.get(cid, cid),
                            "state": (statuses.get(cid) or {}).get("state", "UNDEPLOYED"),
                            "locations": locs,
                        }
                    )
            result["code_template_impact"] = {
                "function": needle,
                "affected_channel_count": len(ct_hits),
                "affected_channels": ct_hits,
            }

        # 3. Configuration Map key impact (connector XML ${key} + JS $cfg/configurationMap.get)
        if config_map_key:
            key_needle = config_map_key.strip()
            cfg_hits_by_ch: dict[str, set[str]] = {}
            for conn in built["connections"]:
                for var_info in conn.get("config_map_vars") or []:
                    if str(var_info.get("var", "")).lower() == key_needle.lower():
                        field = var_info["field"]
                        loc = f"connector:{conn['role']}:{conn['connector_name']}.{field}"
                        cfg_hits_by_ch.setdefault(conn["channel_id"], set()).add(loc)
            for cid, ch in parsed_channels.items():
                for loc, script in _iter_named_scripts(ch):
                    for m in _CFG_JS_RE.finditer(script):
                        if m.group(1).strip().lower() == key_needle.lower():
                            cfg_hits_by_ch.setdefault(cid, set()).add(f"script:{loc}")

            cfg_affected = [
                {
                    "channel_id": cid,
                    "channel_name": id_to_name.get(cid, cid),
                    "state": (statuses.get(cid) or {}).get("state", "UNDEPLOYED"),
                    "locations": sorted(locs),
                }
                for cid, locs in sorted(cfg_hits_by_ch.items())
            ]
            entry = cfg.get(key_needle)
            result["config_map_impact"] = {
                "key": key_needle,
                "defined_in_config_map": entry is not None,
                "value": entry.get("value") if entry is not None else None,
                "redacted": bool(entry.get("redacted")) if entry is not None else False,
                "affected_channel_count": len(cfg_affected),
                "affected_channels": cfg_affected,
            }

        # 4. globalMap / globalChannelMap writers & readers
        if global_map_key:
            gm_needle = global_map_key.strip()
            writers: dict[str, set[str]] = {}
            readers: dict[str, set[str]] = {}
            for cid, ch in parsed_channels.items():
                for loc, script in _iter_named_scripts(ch):
                    for m in _GLOBAL_PUT_RE.finditer(script):
                        k = (m.group(2) or m.group(4) or "").strip()
                        fallback = "globalChannelMap" if m.group(3) == "gc" else "globalMap"
                        scope = m.group(1) or fallback
                        if k.lower() == gm_needle.lower():
                            writers.setdefault(cid, set()).add(f"{scope}:{loc}")
                    for m in _GLOBAL_GET_RE.finditer(script):
                        k = (m.group(2) or m.group(4) or "").strip()
                        fallback = "globalChannelMap" if m.group(3) == "gc" else "globalMap"
                        scope = m.group(1) or fallback
                        if k.lower() == gm_needle.lower():
                            readers.setdefault(cid, set()).add(f"{scope}:{loc}")

            result["global_map_impact"] = {
                "key": gm_needle,
                "writer_count": len(writers),
                "reader_count": len(readers),
                "writers": [
                    {
                        "channel_id": cid,
                        "channel_name": id_to_name.get(cid, cid),
                        "state": (statuses.get(cid) or {}).get("state", "UNDEPLOYED"),
                        "locations": sorted(locs),
                    }
                    for cid, locs in sorted(writers.items())
                ],
                "readers": [
                    {
                        "channel_id": cid,
                        "channel_name": id_to_name.get(cid, cid),
                        "state": (statuses.get(cid) or {}).get("state", "UNDEPLOYED"),
                        "locations": sorted(locs),
                    }
                    for cid, locs in sorted(readers.items())
                ],
            }

        return result


async def analyze_impact(
    client: MirthClient,
    redactor: Redactor,
    *,
    channel_id: str | None = None,
    code_template: str | None = None,
    config_map_key: str | None = None,
    global_map_key: str | None = None,
) -> dict[str, Any]:
    """Fetch all channel XMLs resiliently and compute reverse dependency / blast radius."""
    summaries = await client.list_channel_summaries()
    names_by_id = {str(c.get("id")): str(c.get("name") or "") for c in summaries if c.get("id")}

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

    async def _fetch(cid: str, cname: str) -> None:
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
        *[_fetch(str(c.get("id")), str(c.get("name") or "")) for c in summaries if c.get("id")]
    )

    out = ImpactAnalyzer().analyze(
        xml_map,
        statuses_by_id=statuses_by_id,
        safe_config_map=safe_cfg,
        channel_names_by_id=names_by_id,
        channel_id=channel_id,
        code_template=code_template,
        config_map_key=config_map_key,
        global_map_key=global_map_key,
    )
    out["errors"] = errors
    return out

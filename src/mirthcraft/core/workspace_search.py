"""Scoped, secret-scrubbed workspace search (channels, SSL, connectors, scripts, configMap)."""

from __future__ import annotations

import contextlib
import json
import re
from pathlib import Path
from typing import Any

from lxml import etree

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.core.connections import resolve_safe_config_map
from mirthcraft.core.redactor import Redactor
from mirthcraft.core.secrets_scrub import scrub_sensitive_text
from mirthcraft.core.xml_engine import _find_child, _findall_children, _local, _text
from mirthcraft.core.xml_safe import fromstring_safe
from mirthcraft.tools.workspace import pull_channels, pull_code_templates, pull_global_scripts

VALID_SEARCH_SCOPES: frozenset[str] = frozenset(
    {
        "all",
        "channels",
        "ssl",
        "connectors",
        "scripts",
        "code_templates",
        "global_scripts",
        "config_map",
    }
)

_SSL_TAG_HINTS = (
    "ssl",
    "tls",
    "certificate",
    "trust",
    "keystore",
    "protocol",
    "cipher",
    "hostname",
)
_SCRIPT_TAGS = frozenset({"script", "code"})
_MAX_QUERY_LEN = 500
_MAX_MATCHES_CAP = 250
_MAX_SNIPPET_LEN = 240


def _normalize_scopes(scopes: list[str] | str | None) -> set[str]:
    if scopes is None:
        return {"all"}
    raw_items = scopes.split(",") if isinstance(scopes, str) else list(scopes)
    cleaned = {str(item).strip().lower() for item in raw_items if str(item).strip()}
    if not cleaned:
        return {"all"}
    unknown = sorted(cleaned - VALID_SEARCH_SCOPES)
    if unknown:
        raise ValueError(
            f"Unknown search scope(s): {', '.join(unknown)}. "
            f"Allowed: {', '.join(sorted(VALID_SEARCH_SCOPES))}."
        )
    return cleaned


def _parse_states_filter(state: str | None) -> set[str] | None:
    if not state or not state.strip():
        return None
    tokens = {tok.strip().upper() for tok in state.split(",") if tok.strip()}
    return tokens or None


def _channel_enabled_flag(channel_elem: etree._Element) -> bool:
    enabled_txt = ""
    export_data = _find_child(channel_elem, "exportData")
    if export_data is not None:
        metadata = _find_child(export_data, "metadata")
        if metadata is not None:
            enabled_txt = _text(_find_child(metadata, "enabled")).strip().lower()
    if not enabled_txt:
        enabled_txt = _text(_find_child(channel_elem, "enabled")).strip().lower()
    return enabled_txt != "false"


def _iter_connectors(channel_elem: etree._Element) -> list[tuple[str, str, bool, etree._Element]]:
    """Yield (role, name, enabled, connector_elem) tuples for source + destinations."""
    out: list[tuple[str, str, bool, etree._Element]] = []
    src = _find_child(channel_elem, "sourceConnector")
    if src is not None:
        cname = _text(_find_child(src, "name")).strip() or "Source"
        c_enabled = _text(_find_child(src, "enabled")).strip().lower() != "false"
        out.append(("source", cname, c_enabled, src))
    dest_wrap = _find_child(channel_elem, "destinationConnectors")
    if dest_wrap is not None:
        for idx, dest in enumerate(_findall_children(dest_wrap, "connector"), start=1):
            cname = _text(_find_child(dest, "name")).strip() or f"Destination {idx}"
            c_enabled = _text(_find_child(dest, "enabled")).strip().lower() != "false"
            out.append(("destination", cname, c_enabled, dest))
    return out


def _serialize_ssl_lines(connector_elem: etree._Element) -> str:
    """Extract SSL/TLS-related XML subtrees and elements from a connector."""
    props = _find_child(connector_elem, "properties")
    if props is None:
        return ""
    chunks: list[str] = []
    plugin_props = _find_child(props, "pluginProperties")
    plugin_descendants: set[etree._Element] = (
        set(plugin_props.iter()) if plugin_props is not None else set()
    )
    if plugin_props is not None:
        for child in plugin_props:
            tag_low = _local(child.tag).lower()
            if "ssl" in tag_low or "tls" in tag_low:
                chunks.append(etree.tostring(child, encoding="unicode", pretty_print=True))
    for elem in props.iter():
        if elem is props or elem in plugin_descendants:
            continue
        tag_low = _local(elem.tag).lower()
        if any(hint in tag_low for hint in _SSL_TAG_HINTS):
            val = (elem.text or "").strip()
            if val or len(elem) > 0:
                chunks.append(etree.tostring(elem, encoding="unicode", pretty_print=True))
        elif (
            tag_low in {"secure", "encryption"}
            and (elem.text or "").strip()
        ) or (
            tag_low in {"host", "wsdlurl", "locationuri"}
            and (elem.text or "").lower().startswith("https://")
        ):
            chunks.append(etree.tostring(elem, encoding="unicode", pretty_print=True))
    return "\n".join(chunks)


def _serialize_connector_without_scripts(connector_elem: etree._Element) -> str:
    """Serialize connector XML excluding large <script>/<code> bodies to reduce duplicates."""
    clone = fromstring_safe(etree.tostring(connector_elem, encoding="utf-8"))
    for elem in clone.iter():
        if _local(elem.tag).lower() in _SCRIPT_TAGS and elem.text:
            elem.text = ""
    return etree.tostring(clone, encoding="unicode", pretty_print=True)


def _load_manifest_states(workspace: Path) -> dict[str, str]:
    manifest_path = workspace / "manifest.json"
    if not manifest_path.is_file():
        return {}
    try:
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    states: dict[str, str] = {}
    for row in doc.get("channels") or []:
        if isinstance(row, dict) and row.get("id"):
            states[str(row["id"])] = str(row.get("state") or "UNDEPLOYED").upper()
    return states


async def _load_live_states(
    client: MirthClient | None,
    workspace: Path,
) -> dict[str, str]:
    states = _load_manifest_states(workspace)
    if client is None or not hasattr(client, "get_channel_statuses"):
        return states
    try:
        rows = await client.get_channel_statuses()
    except Exception:  # noqa: BLE001 - fall back to manifest states
        return states
    for item in rows or []:
        if not isinstance(item, dict):
            continue
        channel_obj = item.get("channel")
        cid = (
            item.get("channelId")
            or (channel_obj.get("id") if isinstance(channel_obj, dict) else None)
            or item.get("id")
        )
        if not cid:
            continue
        st = item.get("state") or item.get("status") or item.get("channelState")
        states[str(cid)] = str(st or "UNDEPLOYED").upper()
    return states


def _build_snippet(line: str, redactor: Redactor) -> str:
    scrubbed = scrub_sensitive_text(line.strip(), redactor=redactor)
    if len(scrubbed) > _MAX_SNIPPET_LEN:
        return scrubbed[: _MAX_SNIPPET_LEN - 3] + "..."
    return scrubbed


def _dest_slug_enabled_map(
    meta: dict[str, Any], connector_enabled_by_name: dict[str, bool]
) -> dict[str, bool]:
    mapping: dict[str, bool] = {}
    for dest in meta.get("destinations") or []:
        if not isinstance(dest, dict):
            continue
        slug = str(dest.get("slug") or "")
        name = str(dest.get("name") or "")
        if slug and name in connector_enabled_by_name:
            mapping[slug] = connector_enabled_by_name[name]
    return mapping


async def search_workspace(
    workspace: Path,
    redactor: Redactor,
    query: str,
    *,
    client: MirthClient | None = None,
    regex: bool = False,
    case_sensitive: bool = False,
    scopes: list[str] | str | None = None,
    state: str | None = None,
    enabled_only: bool = False,
    channel_ids: list[str] | None = None,
    auto_sync: bool = True,
    max_matches: int = 100,
) -> dict[str, Any]:
    """Search synced workspace XML, SSL config, connectors, scripts, templates, and ConfigMap."""
    q = (query or "").strip()
    if not q:
        raise ValueError("query must not be empty")
    if len(q) > _MAX_QUERY_LEN:
        raise ValueError(f"query exceeds max length of {_MAX_QUERY_LEN} characters")
    if max_matches <= 0:
        raise ValueError("max_matches must be > 0")
    effective_cap = min(max_matches, _MAX_MATCHES_CAP)

    scope_set = _normalize_scopes(scopes)
    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        pattern = re.compile(q if regex else re.escape(q), flags)
    except re.error as exc:
        raise ValueError(f"Invalid regular expression: {exc}") from exc

    ws = workspace.resolve()
    wanted_states = _parse_states_filter(state)
    wanted_ids = set(channel_ids) if channel_ids else None

    search_all = "all" in scope_set
    want_channels = search_all or "channels" in scope_set
    want_ssl = search_all or want_channels or "ssl" in scope_set
    want_connectors = search_all or want_channels or "connectors" in scope_set
    want_scripts = search_all or want_channels or "scripts" in scope_set
    want_templates = search_all or "code_templates" in scope_set
    want_global = search_all or "global_scripts" in scope_set
    want_config_map = "config_map" in scope_set or (search_all and client is not None)

    sync_summary: dict[str, Any] | None = None
    if auto_sync and client is not None:
        if want_channels or want_ssl or want_connectors or want_scripts:
            pulled = await pull_channels(
                client,
                ws,
                channel_ids=channel_ids,
                incremental=True,
                verbose=False,
            )
            sync_summary = {
                "total_channels": pulled.get("total_channels"),
                "pulled": pulled.get("pulled"),
                "updated": pulled.get("updated"),
                "unchanged": pulled.get("unchanged"),
                "failed": pulled.get("failed"),
                "duration_ms": pulled.get("duration_ms"),
            }
        if "code_templates" in scope_set and not (ws / "code_templates").is_dir():
            with contextlib.suppress(MirthApiError):
                await pull_code_templates(client, ws)
        if "global_scripts" in scope_set and not (ws / "global_scripts").is_dir():
            with contextlib.suppress(MirthApiError):
                await pull_global_scripts(client, ws)

    states_by_id = await _load_live_states(client, ws)

    matches: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str, int]] = set()
    matched_channels: set[str] = set()
    channels_scanned = 0
    truncated = False

    def _record(entry: dict[str, Any], dedup_key: tuple[str, str, int]) -> bool:
        nonlocal truncated
        if dedup_key in seen_keys:
            return True
        if len(matches) >= effective_cap:
            truncated = True
            return False
        seen_keys.add(dedup_key)
        matches.append(entry)
        cid_val = entry.get("channel_id")
        if cid_val:
            matched_channels.add(str(cid_val))
        return True

    def _scan_text(
        text: str,
        *,
        scope_name: str,
        location: str,
        channel_id: str | None = None,
        channel_name: str | None = None,
        channel_state: str | None = None,
        connector_name: str | None = None,
        connector_role: str | None = None,
        connector_enabled: bool | None = None,
    ) -> bool:
        if not text:
            return True
        scrubbed_text = scrub_sensitive_text(text, redactor=redactor)
        for lineno, line in enumerate(scrubbed_text.splitlines(), start=1):
            if not pattern.search(line):
                continue
            snippet = line.strip()
            if len(snippet) > _MAX_SNIPPET_LEN:
                snippet = snippet[: _MAX_SNIPPET_LEN - 3] + "..."
            entry: dict[str, Any] = {
                "scope": scope_name,
                "location": location,
                "line": lineno,
                "snippet": snippet,
            }
            if channel_id is not None:
                entry["channel_id"] = channel_id
                entry["channel_name"] = channel_name
                entry["state"] = channel_state
            if connector_name is not None:
                entry["connector_name"] = connector_name
                entry["connector_role"] = connector_role
                entry["connector_enabled"] = connector_enabled
            if not _record(entry, (channel_id or "", location, lineno)):
                return False
        return True

    channels_root = ws / "channels"
    if (want_channels or want_ssl or want_connectors or want_scripts) and channels_root.is_dir():
        for ch_dir in sorted(channels_root.iterdir()):
            if truncated:
                break
            if not ch_dir.is_dir():
                continue
            base_xml = ch_dir / ".mirth_base.xml"
            if not base_xml.is_file():
                continue
            meta_path = ch_dir / "channel.meta.json"
            meta: dict[str, Any] = {}
            if meta_path.is_file():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    meta = {}
            cid = str(meta.get("id") or ch_dir.name)
            cname = str(meta.get("name") or ch_dir.name)
            if wanted_ids is not None and cid not in wanted_ids:
                continue
            ch_state = states_by_id.get(cid, "UNDEPLOYED")
            if wanted_states is not None and ch_state not in wanted_states:
                continue

            try:
                xml_bytes = base_xml.read_bytes()
                root = fromstring_safe(xml_bytes)
            except Exception:  # noqa: BLE001 - skip corrupted local channel XML
                continue
            channel_elem = root if _local(root.tag) == "channel" else root.find(".//channel")
            if channel_elem is None:
                continue

            ch_enabled = _channel_enabled_flag(channel_elem)
            if enabled_only and not ch_enabled:
                continue

            channels_scanned += 1
            connectors = _iter_connectors(channel_elem)
            dest_enabled_by_name = {
                cn: ce for role, cn, ce, _elem in connectors if role == "destination"
            }
            dest_slug_enabled = _dest_slug_enabled_map(meta, dest_enabled_by_name)
            source_enabled = next(
                (ce for role, _cn, ce, _elem in connectors if role == "source"), True
            )

            if want_ssl:
                for role, cn, ce, conn_elem in connectors:
                    if enabled_only and not ce:
                        continue
                    ssl_text = _serialize_ssl_lines(conn_elem)
                    if not _scan_text(
                        ssl_text,
                        scope_name="ssl",
                        location=f"channels/{ch_dir.name}/ssl/{role}:{cn}",
                        channel_id=cid,
                        channel_name=cname,
                        channel_state=ch_state,
                        connector_name=cn,
                        connector_role=role,
                        connector_enabled=ce,
                    ):
                        break

            if not truncated and want_connectors:
                for role, cn, ce, conn_elem in connectors:
                    if enabled_only and not ce:
                        continue
                    conn_text = _serialize_connector_without_scripts(conn_elem)
                    if not _scan_text(
                        conn_text,
                        scope_name="connectors",
                        location=f"channels/{ch_dir.name}/connectors/{role}:{cn}",
                        channel_id=cid,
                        channel_name=cname,
                        channel_state=ch_state,
                        connector_name=cn,
                        connector_role=role,
                        connector_enabled=ce,
                    ):
                        break

            if not truncated and want_scripts:
                scripts_dir = ch_dir / "scripts"
                if scripts_dir.is_dir():
                    for js_file in sorted(scripts_dir.rglob("*.js")):
                        rel = js_file.relative_to(ws).as_posix()
                        rel_scripts = js_file.relative_to(scripts_dir).parts
                        conn_enabled_flag: bool | None = None
                        conn_role_label: str | None = None
                        if len(rel_scripts) >= 2 and rel_scripts[0] == "destinations":
                            conn_role_label = "destination"
                            conn_enabled_flag = dest_slug_enabled.get(rel_scripts[1], True)
                            if enabled_only and not conn_enabled_flag:
                                continue
                        elif rel_scripts and rel_scripts[0].startswith("source"):
                            conn_role_label = "source"
                            conn_enabled_flag = source_enabled
                            if enabled_only and not conn_enabled_flag:
                                continue
                        try:
                            js_text = js_file.read_text(encoding="utf-8", errors="replace")
                        except OSError:
                            continue
                        if not _scan_text(
                            js_text,
                            scope_name="scripts",
                            location=rel,
                            channel_id=cid,
                            channel_name=cname,
                            channel_state=ch_state,
                            connector_role=conn_role_label,
                            connector_enabled=conn_enabled_flag,
                        ):
                            break

            if not truncated and want_channels:
                # Search channel-level metadata (name, description, id, properties header).
                meta_lines: list[str] = []
                for child in channel_elem:
                    tag = _local(child.tag)
                    if tag in {"name", "id", "description", "revision"} and child.text:
                        meta_lines.append(f"<{tag}>{child.text.strip()}</{tag}>")
                if not _scan_text(
                    "\n".join(meta_lines),
                    scope_name="channels",
                    location=f"channels/{ch_dir.name}/channel.meta",
                    channel_id=cid,
                    channel_name=cname,
                    channel_state=ch_state,
                ):
                    break

    if not truncated and want_templates:
        tpl_root = ws / "code_templates"
        if tpl_root.is_dir():
            for fpath in sorted(tpl_root.rglob("*")):
                if not fpath.is_file():
                    continue
                if fpath.suffix != ".js" and fpath.name != "library.meta.json":
                    continue
                rel = fpath.relative_to(ws).as_posix()
                try:
                    content = fpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if not _scan_text(content, scope_name="code_templates", location=rel):
                    break

    if not truncated and want_global:
        g_root = ws / "global_scripts"
        if g_root.is_dir():
            for fpath in sorted(g_root.glob("*.js")):
                rel = fpath.relative_to(ws).as_posix()
                try:
                    content = fpath.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if not _scan_text(content, scope_name="global_scripts", location=rel):
                    break

    if not truncated and want_config_map and client is not None:
        try:
            raw_cfg = await client.get_configuration_map()
            safe_cfg = resolve_safe_config_map(raw_cfg, redactor)
        except MirthApiError:
            safe_cfg = {}
        for key in sorted(safe_cfg):
            meta = safe_cfg[key]
            if meta.get("redacted"):
                val_text = "[REDACTED]"
                searchable = key
            else:
                val_text = str(meta.get("value") or "")
                searchable = f"{key}={val_text}"
            if not pattern.search(searchable):
                continue
            entry = {
                "scope": "config_map",
                "location": f"config_map/{key}",
                "line": 1,
                "snippet": _build_snippet(f"{key}={val_text}", redactor),
            }
            if not _record(entry, ("", f"config_map/{key}", 1)):
                break

    return {
        "ok": True,
        "query": q,
        "regex": regex,
        "scopes": sorted(scope_set),
        "channels_scanned": channels_scanned,
        "matched_channels": len(matched_channels),
        "total_matches": len(matches),
        "truncated": truncated,
        "sync_summary": sync_summary,
        "matches": matches,
    }

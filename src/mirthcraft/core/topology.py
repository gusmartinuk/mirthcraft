"""Channel topology and dependency graph builder (lightweight JSON for Mermaid/docs)."""

from __future__ import annotations

import re
from typing import Any

from mirthcraft.core.connections import _resolve_field_config_vars, extract_js_routes
from mirthcraft.core.xml_engine import _find_child, _local, _text
from mirthcraft.core.xml_safe import fromstring_safe

CHANNEL_WRITER_HINTS = ("Channel Writer", "Channel Writer / Router", "VM Router")
CONFIG_MAP_GET_RE = re.compile(
    r"configurationMap\.get\(['\"]([^'\"]+)['\"]\)|\$cfg\(['\"]([^'\"]+)['\"]\)",
    re.IGNORECASE,
)
# Only treat ${cfg_...} / ${configurationMap...} style: not ${message.rawData}
CONFIG_MAP_DOLLAR_RE = re.compile(
    r"\$\{((?:cfg_|config_|configurationMap)[^}]*)\}",
    re.IGNORECASE,
)
HTTP_URL_RE = re.compile(r"https?://[^\s'\"<>]+", re.IGNORECASE)
JDBC_URL_RE = re.compile(r"jdbc:[^\s'\"<>]+", re.IGNORECASE)
MLLP_HINT_TAGS = frozenset({"host", "port", "remoteAddress", "remotePort"})


class TopologyBuilder:
    def build_from_channel_xml(
        self,
        channels: dict[str, str],
        *,
        code_template_names: list[str] | None = None,
        safe_config_map: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        config_keys: set[str] = set()
        template_hits: set[str] = set()
        external_endpoints: list[dict[str, str]] = []
        js_routes_out: list[dict[str, Any]] = []
        known_templates = set(code_template_names or [])
        cfg = safe_config_map or {}

        name_to_id: dict[str, str] = {}

        for channel_id, xml_text in channels.items():
            root = fromstring_safe(xml_text.encode("utf-8"))
            channel = root if _local(root.tag) == "channel" else root.find(".//channel")
            if channel is None:
                continue
            name_node = _find_child(channel, "name")
            if name_node is None:
                name_node = channel.find("name")
            name = _text(name_node) or channel_id
            name_to_id[name] = channel_id
            nodes.append({"id": channel_id, "name": name, "type": "channel"})

        for channel_id, xml_text in channels.items():
            scripts = _collect_scripts(xml_text)
            for script in scripts:
                for match in CONFIG_MAP_GET_RE.finditer(script):
                    key = match.group(1) or match.group(2)
                    if key:
                        config_keys.add(key.strip())
                for match in CONFIG_MAP_DOLLAR_RE.finditer(script):
                    config_keys.add(match.group(1).strip())
                for match in HTTP_URL_RE.finditer(script):
                    external_endpoints.append(
                        {"channel_id": channel_id, "type": "http", "value": match.group(0)}
                    )
                for match in JDBC_URL_RE.finditer(script):
                    external_endpoints.append(
                        {"channel_id": channel_id, "type": "jdbc", "value": match.group(0)}
                    )
                for tmpl in known_templates:
                    if re.search(rf"\b{re.escape(tmpl)}\s*\(", script):
                        template_hits.add(tmpl)

            for route in extract_js_routes(
                scripts,
                safe_config_map=cfg,
                name_to_id=name_to_id,
            ):
                if route.get("config_map_key"):
                    config_keys.add(str(route["config_map_key"]))
                js_routes_out.append({"from": channel_id, **route})
                target = route.get("target_channel_id") or route.get("raw_target")
                if target:
                    edge: dict[str, Any] = {
                        "from": channel_id,
                        "to": str(target),
                        "type": "js_router",
                        "label": str(route["method"]),
                    }
                    if route.get("config_map_key"):
                        edge["config_map_key"] = str(route["config_map_key"])
                    if route.get("target_channel_name"):
                        edge["target_channel_name"] = str(route["target_channel_name"])
                    edges.append(edge)

            root = fromstring_safe(xml_text.encode("utf-8"))
            connector_tags = {"connector", "sourceConnector"}
            for connector in root.iter():
                if _local(connector.tag) not in connector_tags:
                    continue
                transport = _find_child(connector, "transportName")
                transport_name = (transport.text or "").strip() if transport is not None else ""
                if not transport_name:
                    continue
                props = _find_child(connector, "properties")
                if props is not None:
                    host = ""
                    port = ""
                    for elem in props.iter():
                        local = _local(elem.tag)
                        if not elem.text:
                            continue
                        value = elem.text.strip()
                        if local in {"host", "remoteAddress"}:
                            host = value
                        elif local in {"port", "remotePort"}:
                            port = value
                        elif local in {"url", "wsdlUrl"}:
                            if value.startswith("http"):
                                external_endpoints.append(
                                    {
                                        "channel_id": channel_id,
                                        "type": "http",
                                        "value": value,
                                        "connector": transport_name,
                                    }
                                )
                            elif value.startswith("jdbc:"):
                                external_endpoints.append(
                                    {
                                        "channel_id": channel_id,
                                        "type": "jdbc",
                                        "value": value,
                                        "connector": transport_name,
                                    }
                                )
                    if host and port:
                        endpoint_type = (
                            "file"
                            if transport_name.lower().startswith("file")
                            or host.startswith("/")
                            else "socket"
                        )
                        external_endpoints.append(
                            {
                                "channel_id": channel_id,
                                "type": endpoint_type,
                                "value": f"{host}:{port}",
                                "connector": transport_name,
                            }
                        )
                    elif host and transport_name.lower().startswith("file"):
                        external_endpoints.append(
                            {
                                "channel_id": channel_id,
                                "type": "file",
                                "value": host,
                                "connector": transport_name,
                            }
                        )

                is_writer = (
                    transport_name in CHANNEL_WRITER_HINTS
                    or "Channel Writer" in transport_name
                )
                if not is_writer or props is None:
                    continue
                target_id = None
                target_name = None
                for elem in props.iter():
                    local = _local(elem.tag)
                    if local in {"channelId", "channelGUID"} and elem.text:
                        value = elem.text.strip()
                        if value and value.lower() != "none":
                            target_id = value
                    if local == "channelName" and elem.text:
                        value = elem.text.strip()
                        if value and value.lower() != "none":
                            target_name = value
                if not target_id and target_name:
                    target_id = name_to_id.get(target_name)
                if target_id and target_id.lower() != "none":
                    resolved_id, cfg_hits = _resolve_field_config_vars("channelId", target_id, cfg)
                    edge_item: dict[str, Any] = {
                        "from": channel_id,
                        "to": resolved_id,
                        "type": "channel_writer",
                        "label": transport_name,
                    }
                    if cfg_hits:
                        edge_item["raw_target"] = target_id
                        edge_item["config_map_key"] = cfg_hits[0]["var"]
                        config_keys.add(str(cfg_hits[0]["var"]))
                    edges.append(edge_item)

        # Deduplicate endpoints
        uniq: list[dict[str, str]] = []
        seen: set[tuple[str, str, str]] = set()
        for item in external_endpoints:
            key = (item.get("channel_id", ""), item.get("type", ""), item.get("value", ""))
            if key in seen:
                continue
            seen.add(key)
            uniq.append(item)

        return {
            "nodes": nodes,
            "edges": edges,
            "configuration_map_keys": sorted(config_keys),
            "code_templates_referenced": sorted(template_hits),
            "external_endpoints": uniq,
            "js_routes": js_routes_out,
        }


def _collect_scripts(xml_text: str) -> list[str]:
    root = fromstring_safe(xml_text.encode("utf-8"))
    scripts: list[str] = []
    script_tags = {
        "script",
        "code",
        "deployScript",
        "undeployScript",
        "preprocessorScript",
        "postprocessorScript",
        "preprocessingScript",
        "postprocessingScript",
    }
    for elem in root.iter():
        if _local(elem.tag) in script_tags and elem.text:
            scripts.append(elem.text)
    return scripts

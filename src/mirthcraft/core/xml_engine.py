"""Patch-based Mirth/OIE channel XML decompile (Phase 1) and compile hooks (Phase 2)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from lxml import etree

from mirthcraft.core.xml_safe import fromstring_safe, local_name

# Mirth/OIE export tag names vary slightly across versions.
SCRIPT_TAGS: dict[str, tuple[str, ...]] = {
    "deploy.js": ("deployScript",),
    "undeploy.js": ("undeployScript",),
    "preprocessor.js": ("preprocessorScript", "preprocessingScript"),
    "postprocessor.js": ("postprocessorScript", "postprocessingScript"),
}


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "channel"


def _local(tag: object) -> str:
    return local_name(tag)


def _text(elem: etree._Element | None) -> str:
    if elem is None or elem.text is None:
        return ""
    return elem.text


def _find_child(parent: etree._Element, name: str) -> etree._Element | None:
    for child in parent:
        if _local(child.tag) == name:
            return child
    return None


def _findall_children(parent: etree._Element, name: str) -> list[etree._Element]:
    return [child for child in parent if _local(child.tag) == name]


class XmlEngine:
    """Decompile Mirth channel XML into a local editable workspace layout."""

    def decompile_channel(self, xml_text: str | bytes, workspace_root: Path) -> Path:
        raw = xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text
        root = fromstring_safe(raw)
        if _local(root.tag) != "channel":
            # Some exports wrap channel in list
            channel = root.find(".//channel")
            if channel is None:
                for elem in root.iter():
                    if _local(elem.tag) == "channel":
                        channel = elem
                        break
            if channel is None:
                raise ValueError("Channel XML root <channel> not found")
            root = channel

        name = _text(_find_child(root, "name")) or "unnamed"
        channel_id = _text(_find_child(root, "id")) or "unknown-id"
        revision = _text(_find_child(root, "revision")) or ""
        # Include short id suffix to reduce slug collisions
        slug = f"{slugify(name)}-{slugify(channel_id)[:8]}"
        channel_dir = workspace_root / "channels" / slug
        scripts_dir = channel_dir / "scripts"
        dest_dir = scripts_dir / "destinations"
        tests_dir = channel_dir / "tests"
        for path in (scripts_dir, dest_dir, tests_dir):
            path.mkdir(parents=True, exist_ok=True)

        # Preserve exact server XML bytes as patch base — AI must not edit this file.
        (channel_dir / ".mirth_base.xml").write_bytes(raw)

        for filename, tags in SCRIPT_TAGS.items():
            node = None
            for tag in tags:
                node = _find_child(root, tag)
                if node is not None:
                    break
                node = root.find(f".//{tag}")
                if node is not None:
                    break
            (scripts_dir / filename).write_text(_text(node), encoding="utf-8")

        source = _find_child(root, "sourceConnector")
        source_meta: dict[str, Any] = {}
        if source is not None:
            source_meta = self._extract_connector(source, scripts_dir, prefix="source")

        destinations_meta: list[dict[str, Any]] = []
        destination_connectors = _find_child(root, "destinationConnectors")
        if destination_connectors is not None:
            destinations = _findall_children(destination_connectors, "connector")
            for index, dest in enumerate(destinations, start=1):
                dest_name = _text(_find_child(dest, "name")) or f"destination_{index}"
                dest_slug = f"{index:02d}_{slugify(dest_name)}"
                dest_path = dest_dir / dest_slug
                dest_path.mkdir(parents=True, exist_ok=True)
                meta = self._extract_connector(dest, dest_path, prefix="")
                meta["name"] = dest_name
                meta["slug"] = dest_slug
                destinations_meta.append(meta)

        properties = _find_child(root, "properties")
        group_id = ""
        if properties is not None:
            group_node = _find_child(properties, "groupId")
            if group_node is None:
                group_node = _find_child(root, "groupId")
            group_id = _text(group_node)

        meta = {
            "id": channel_id,
            "name": name,
            "slug": slug,
            "revision": revision,
            "group_id": group_id,
            "source": source_meta,
            "destinations": destinations_meta,
        }
        (channel_dir / "channel.meta.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        scenarios = tests_dir / "scenarios.yaml"
        if not scenarios.exists():
            scenarios.write_text(
                "# Synthetic test scenarios for this channel (no real PHI).\nscenarios: []\n",
                encoding="utf-8",
            )
        return channel_dir

    def compile_channel(self, channel_dir: Path) -> str:
        """Phase 2: patch scripts back into .mirth_base.xml. Stub raises until implemented."""
        raise NotImplementedError(
            "Patch-based compile lands in Phase 2. See docs/BACKLOG.md MC-020."
        )

    def roundtrip_identical(self, xml_text: str | bytes, tmp_root: Path) -> bool:
        """Pull then verify `.mirth_base.xml` bytes equal the input (not compile round-trip)."""
        raw = xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text
        channel_dir = self.decompile_channel(raw, tmp_root)
        stored = (channel_dir / ".mirth_base.xml").read_bytes()
        return stored == raw

    def _extract_connector(
        self,
        connector: etree._Element,
        out_dir: Path,
        *,
        prefix: str,
    ) -> dict[str, Any]:
        transport = _find_child(connector, "transportName")
        mode = _text(_find_child(connector, "mode"))
        enabled = _text(_find_child(connector, "enabled"))
        props = _find_child(connector, "properties")
        interesting_props = ("host", "port", "remoteAddress", "remotePort", "wsdlUrl", "url")
        prop_values: dict[str, str] = {}
        property_tags: list[str] = []
        if props is not None:
            property_tags = sorted({_local(child.tag) for child in props})
            for tag in interesting_props:
                node = props.find(f".//{tag}")
                if node is not None and node.text:
                    prop_values[tag] = node.text

        connector_json: dict[str, Any] = {
            "transportName": _text(transport),
            "mode": mode,
            "enabled": enabled,
            "property_tags": property_tags,
            "properties": prop_values,
        }

        filter_steps = self._write_section_steps(connector, out_dir, "filter", prefix)
        transformer_steps = self._write_section_steps(connector, out_dir, "transformer", prefix)
        response_steps: list[dict[str, Any]] = []
        if not prefix:
            response_steps = self._write_section_steps(
                connector, out_dir, "responseTransformer", prefix
            )
            (out_dir / "connector.json").write_text(
                json.dumps(connector_json, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
        else:
            (out_dir / f"{prefix}_connector.json").write_text(
                json.dumps(connector_json, indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )

        connector_json["filter_steps"] = len(filter_steps)
        connector_json["transformer_steps"] = len(transformer_steps)
        connector_json["response_transformer_steps"] = len(response_steps)
        return connector_json

    def _write_section_steps(
        self,
        connector: etree._Element,
        out_dir: Path,
        section: str,
        prefix: str,
    ) -> list[dict[str, Any]]:
        """Write per-step files + steps.json (ADR-0007) and a combined .js file."""
        steps = self._extract_steps(connector, section)
        section_dir_name = {
            "filter": "filter",
            "transformer": "transformer",
            "responseTransformer": "response_transformer",
        }.get(section, section)
        if prefix:
            section_dir = out_dir / f"{prefix}_{section_dir_name}"
            combined_name = f"{prefix}_{section_dir_name}.js"
        else:
            section_dir = out_dir / section_dir_name
            combined_name = f"{section_dir_name}.js"

        section_dir.mkdir(parents=True, exist_ok=True)
        combined_parts: list[str] = []
        manifest: list[dict[str, Any]] = []
        for index, step in enumerate(steps, start=1):
            step_slug = slugify(str(step.get("name") or f"step-{index}"))
            entry: dict[str, Any] = {
                "index": index,
                "name": step.get("name"),
                "type": step.get("type"),
                "enabled": step.get("enabled"),
                "kind": step.get("kind"),
            }
            if step.get("kind") == "javascript" and step.get("script") is not None:
                filename = f"{index:02d}_{step_slug}.js"
                (section_dir / filename).write_text(str(step["script"]), encoding="utf-8")
                entry["file"] = filename
                combined_parts.append(str(step["script"]))
            else:
                filename = f"{index:02d}_{step_slug}.json"
                payload = {k: v for k, v in step.items() if k != "script"}
                (section_dir / filename).write_text(
                    json.dumps(payload, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8",
                )
                entry["file"] = filename
            manifest.append(entry)

        (section_dir / "steps.json").write_text(
            json.dumps({"section": section, "steps": manifest}, indent=2) + "\n",
            encoding="utf-8",
        )
        (out_dir / combined_name).write_text("\n\n".join(combined_parts), encoding="utf-8")
        return manifest

    def _extract_steps(self, connector: etree._Element, section: str) -> list[dict[str, Any]]:
        section_node = _find_child(connector, section)
        if section_node is None:
            return []
        elements = _find_child(section_node, "elements")
        if elements is None:
            # Some exports put steps directly under section
            elements = section_node
        steps: list[dict[str, Any]] = []
        for child in list(elements):
            tag = _local(child.tag)
            if tag in {
                "inboundDataType",
                "outboundDataType",
                "inboundProperties",
                "outboundProperties",
            }:
                continue
            name = _text(_find_child(child, "name")) or tag
            enabled = _text(_find_child(child, "enabled")) or "true"
            script_node = _find_child(child, "script")
            if script_node is None:
                script_node = _find_child(child, "code")
            if script_node is not None and script_node.text is not None:
                steps.append(
                    {
                        "name": name,
                        "type": tag,
                        "enabled": enabled,
                        "kind": "javascript",
                        "script": script_node.text,
                    }
                )
            else:
                # Non-JS step (Mapper, RuleBuilder, etc.) — keep a compact JSON snapshot
                snapshot = {
                    "name": name,
                    "type": tag,
                    "enabled": enabled,
                    "kind": "structured",
                    "fields": {
                        _local(grandchild.tag): (grandchild.text or "")
                        for grandchild in list(child)
                        if _local(grandchild.tag) not in {"name", "enabled"}
                        and len(list(grandchild)) == 0
                    },
                }
                steps.append(snapshot)
        # Fallback: any nested script/code if no element children found
        if not steps:
            scripts = []
            for elem in section_node.iter():
                if _local(elem.tag) in {"script", "code"} and elem.text:
                    scripts.append(elem.text)
            for index, script in enumerate(scripts, start=1):
                steps.append(
                    {
                        "name": f"script_{index}",
                        "type": "script",
                        "enabled": "true",
                        "kind": "javascript",
                        "script": script,
                    }
                )
        return steps

"""Patch-based Mirth/OIE channel XML decompile (Phase 1) and compile hooks (Phase 2)."""

from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

from lxml import etree

from mirthcraft.core.xml_safe import fromstring_safe, local_name

# Keep relative workspace paths well under Windows MAX_PATH (260 chars).
MAX_CHANNEL_SLUG = 36
MAX_DEST_SLUG = 32
MAX_STEP_SLUG = 40

# Mirth/OIE export tag names vary slightly across versions.
SCRIPT_TAGS: dict[str, tuple[str, ...]] = {
    "deploy.js": ("deployScript",),
    "undeploy.js": ("undeployScript",),
    "preprocessor.js": ("preprocessorScript", "preprocessingScript"),
    "postprocessor.js": ("postprocessorScript", "postprocessingScript"),
}


def slugify(name: str, *, max_len: int | None = None) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", name.strip().lower()).strip("-")
    slug = slug or "channel"
    if max_len is not None and len(slug) > max_len:
        digest = hashlib.sha256(slug.encode("utf-8")).hexdigest()[:6]
        prefix_len = max(1, max_len - len(digest) - 1)
        prefix = slug[:prefix_len].rstrip("-") or "item"
        return f"{prefix}-{digest}"
    return slug


def _fs_path(path: Path) -> Path:
    """Return an OS-safe Path, applying Windows extended-length prefix when needed."""
    if os.name != "nt":
        return path
    raw = os.path.abspath(str(path))
    if raw.startswith("\\\\?\\") or len(raw) < 240:
        return path
    if raw.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + raw.lstrip("\\"))
    return Path("\\\\?\\" + raw)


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
        # Include short id suffix to reduce slug collisions; cap length for Windows MAX_PATH
        slug = f"{slugify(name, max_len=MAX_CHANNEL_SLUG)}-{slugify(channel_id)[:8]}"
        channel_dir = workspace_root / "channels" / slug
        scripts_dir = channel_dir / "scripts"
        dest_dir = scripts_dir / "destinations"
        tests_dir = channel_dir / "tests"
        for path in (scripts_dir, dest_dir, tests_dir):
            _fs_path(path).mkdir(parents=True, exist_ok=True)

        # Preserve exact server XML bytes as patch base; AI must not edit this file.
        _fs_path(channel_dir / ".mirth_base.xml").write_bytes(raw)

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
        kept_dest_slugs: set[str] = set()
        if destination_connectors is not None:
            destinations = _findall_children(destination_connectors, "connector")
            for index, dest in enumerate(destinations, start=1):
                dest_name = _text(_find_child(dest, "name")) or f"destination_{index}"
                dest_slug = f"{index:02d}_{slugify(dest_name, max_len=MAX_DEST_SLUG)}"
                kept_dest_slugs.add(dest_slug)
                dest_path = dest_dir / dest_slug
                _fs_path(dest_path).mkdir(parents=True, exist_ok=True)
                meta = self._extract_connector(dest, dest_path, prefix="")
                meta["name"] = dest_name
                meta["slug"] = dest_slug
                destinations_meta.append(meta)
        # Drop destination folders removed/renamed since last pull (preserve tests/).
        if dest_dir.is_dir():
            for child in list(dest_dir.iterdir()):
                if child.is_dir() and child.name not in kept_dest_slugs:
                    for stale in sorted(child.rglob("*"), reverse=True):
                        if stale.is_file():
                            stale.unlink()
                        elif stale.is_dir():
                            stale.rmdir()
                    child.rmdir()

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
            "format_version": 2,
        }
        (channel_dir / "channel.meta.json").write_text(
            json.dumps(meta, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

        scenarios = tests_dir / "scenarios.yaml"
        if not scenarios.exists():
            scenarios.write_text(
                (
                    "# Synthetic test scenarios for this channel (no real PHI).\n"
                    "# Example:\n"
                    "# scenarios:\n"
                    "#   - name: adt_a01_smoke\n"
                    "#     transport: mllp\n"
                    "#     host: 127.0.0.1\n"
                    "#     port: 16661\n"
                    "#     message_file: ../../../../tests/fixtures/oielab_adt_a01.hl7\n"
                    "#     expect_ack: true\n"
                    "scenarios: []\n"
                ),
                encoding="utf-8",
            )
        return channel_dir

    def compile_channel(self, channel_dir: Path) -> bytes:
        """Patch workspace JS/JSON step files back into `.mirth_base.xml` and return XML bytes."""
        base_path = channel_dir / ".mirth_base.xml"
        if not base_path.is_file():
            raise FileNotFoundError(f"Missing patch base: {base_path}")
        raw = base_path.read_bytes()
        root = fromstring_safe(raw)
        channel = root if _local(root.tag) == "channel" else root.find(".//channel")
        if channel is None:
            raise ValueError("Channel XML root <channel> not found in .mirth_base.xml")

        scripts_dir = channel_dir / "scripts"
        self._patch_channel_scripts(channel, scripts_dir)

        source = _find_child(channel, "sourceConnector")
        if source is not None:
            self._patch_connector_sections(source, scripts_dir, prefix="source")

        meta_path = channel_dir / "channel.meta.json"
        destinations_meta: list[dict[str, Any]] = []
        if meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            destinations_meta = list(meta.get("destinations") or [])

        destination_connectors = _find_child(channel, "destinationConnectors")
        if destination_connectors is not None:
            dest_nodes = _findall_children(destination_connectors, "connector")
            for index, dest in enumerate(dest_nodes):
                if index < len(destinations_meta):
                    slug = str(
                        destinations_meta[index].get("slug")
                        or f"{index + 1:02d}_destination"
                    )
                else:
                    dest_name = _text(_find_child(dest, "name")) or f"destination_{index + 1}"
                    slug = f"{index + 1:02d}_{slugify(dest_name, max_len=MAX_DEST_SLUG)}"
                dest_path = scripts_dir / "destinations" / slug
                if _fs_path(dest_path).is_dir():
                    self._patch_connector_sections(dest, dest_path, prefix="")

        out_root = root if _local(root.tag) == "channel" else channel
        return etree.tostring(out_root, encoding="utf-8", xml_declaration=True)

    def roundtrip_identical(self, xml_text: str | bytes, tmp_root: Path) -> bool:
        """Pull then verify `.mirth_base.xml` bytes equal the input (storage fidelity)."""
        raw = xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text
        channel_dir = self.decompile_channel(raw, tmp_root)
        stored = (channel_dir / ".mirth_base.xml").read_bytes()
        return stored == raw

    def roundtrip_scripts_identical(self, xml_text: str | bytes, tmp_root: Path) -> bool:
        """Decompile → compile (no edits) → compare extracted editable scripts."""
        raw = xml_text.encode("utf-8") if isinstance(xml_text, str) else xml_text
        channel_dir = self.decompile_channel(raw, tmp_root / "a")
        before = collect_editable_scripts(channel_dir)
        compiled = self.compile_channel(channel_dir)
        channel_dir_b = self.decompile_channel(compiled, tmp_root / "b")
        after = collect_editable_scripts(channel_dir_b)
        return before == after

    def _patch_channel_scripts(self, channel: etree._Element, scripts_dir: Path) -> None:
        for filename, tags in SCRIPT_TAGS.items():
            path = scripts_dir / filename
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8")
            node = None
            for tag in tags:
                node = _find_child(channel, tag)
                if node is not None:
                    break
            if node is None:
                continue
            node.text = text if text else None

    def _patch_connector_sections(
        self,
        connector: etree._Element,
        out_dir: Path,
        *,
        prefix: str,
    ) -> None:
        mapping = (
            ("filter", "filter"),
            ("transformer", "transformer"),
            ("responseTransformer", "response_transformer"),
        )
        for section, dirname in mapping:
            section_dir = out_dir / f"{prefix}_{dirname}" if prefix else out_dir / dirname
            steps_path = _fs_path(section_dir / "steps.json")
            if not steps_path.is_file():
                continue
            manifest = json.loads(steps_path.read_text(encoding="utf-8"))
            step_nodes = self._section_step_nodes(connector, section)
            for step in manifest.get("steps") or []:
                if step.get("kind") != "javascript":
                    continue
                file_name = step.get("file")
                if not file_name:
                    continue
                file_path = _fs_path(section_dir / str(file_name))
                if not file_path.is_file():
                    continue
                new_script = file_path.read_text(encoding="utf-8")
                if "element_index" in step:
                    element_index = int(step["element_index"])
                else:
                    element_index = int(step.get("index", 1)) - 1
                if element_index < 0 or element_index >= len(step_nodes):
                    continue
                child = step_nodes[element_index]
                script_node = _find_child(child, "script")
                if script_node is None:
                    script_node = _find_child(child, "code")
                if script_node is None:
                    continue
                script_node.text = new_script if new_script else None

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
        """Write per-step files + steps.json (ADR-0007 / ADR-0008: no convenience .js)."""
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

        # Replace section dir contents so removed steps/destinations do not linger.
        fs_section_dir = _fs_path(section_dir)
        if fs_section_dir.exists():
            for stale in fs_section_dir.iterdir():
                if stale.is_file():
                    stale.unlink()
        fs_section_dir.mkdir(parents=True, exist_ok=True)
        # Remove legacy convenience concatenations (ADR-0008).
        legacy = _fs_path(out_dir / combined_name)
        if legacy.is_file():
            legacy.unlink()

        manifest: list[dict[str, Any]] = []
        for index, step in enumerate(steps, start=1):
            step_name = str(step.get("name") or f"step-{index}")
            step_slug = slugify(step_name, max_len=MAX_STEP_SLUG)
            entry: dict[str, Any] = {
                "index": index,
                "element_index": step.get("element_index", index - 1),
                "name": step.get("name"),
                "type": step.get("type"),
                "enabled": step.get("enabled"),
                "kind": step.get("kind"),
            }
            if step.get("kind") == "javascript" and step.get("script") is not None:
                filename = f"{index:02d}_{step_slug}.js"
                content = str(step["script"])
            else:
                filename = f"{index:02d}_{step_slug}.json"
                payload = {k: v for k, v in step.items() if k != "script"}
                content = json.dumps(payload, indent=2, sort_keys=True) + "\n"
            target_path = section_dir / filename
            try:
                _fs_path(target_path).write_text(content, encoding="utf-8")
            except OSError as exc:
                raise OSError(
                    f"Failed to write step file for section={section!r} "
                    f"step={index} ({step_name!r}, path_len={len(str(target_path))}): {exc}"
                ) from exc
            entry["file"] = filename
            manifest.append(entry)

        _fs_path(section_dir / "steps.json").write_text(
            json.dumps({"section": section, "steps": manifest}, indent=2) + "\n",
            encoding="utf-8",
        )
        return manifest

    def _section_step_nodes(
        self, connector: etree._Element, section: str
    ) -> list[etree._Element]:
        section_node = _find_child(connector, section)
        if section_node is None:
            return []
        elements = _find_child(section_node, "elements")
        if elements is None:
            elements = section_node
        skip = {
            "inboundDataType",
            "outboundDataType",
            "inboundProperties",
            "outboundProperties",
        }
        return [child for child in list(elements) if _local(child.tag) not in skip]

    def _extract_steps(self, connector: etree._Element, section: str) -> list[dict[str, Any]]:
        step_nodes = self._section_step_nodes(connector, section)
        steps: list[dict[str, Any]] = []
        for element_index, child in enumerate(step_nodes):
            tag = _local(child.tag)
            name = _text(_find_child(child, "name")) or tag
            enabled = _text(_find_child(child, "enabled")) or "true"
            script_node = _find_child(child, "script")
            if script_node is None:
                script_node = _find_child(child, "code")
            if script_node is not None:
                # Empty <script/> stays javascript so recompile patches the node.
                steps.append(
                    {
                        "name": name,
                        "type": tag,
                        "enabled": enabled,
                        "kind": "javascript",
                        "script": script_node.text or "",
                        "element_index": element_index,
                    }
                )
            else:
                snapshot = {
                    "name": name,
                    "type": tag,
                    "enabled": enabled,
                    "kind": "structured",
                    "element_index": element_index,
                    "fields": {
                        _local(grandchild.tag): (grandchild.text or "")
                        for grandchild in list(child)
                        if _local(grandchild.tag) not in {"name", "enabled"}
                        and len(list(grandchild)) == 0
                    },
                }
                steps.append(snapshot)
        if steps:
            return steps
        # Fallback: nested script/code when elements list is empty/non-standard
        section_node = _find_child(connector, section)
        if section_node is None:
            return []
        scripts: list[str] = []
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
                    "element_index": index - 1,
                }
            )
        return steps


def collect_editable_scripts(channel_dir: Path) -> dict[str, str]:
    """Collect channel-level and per-step JS contents for semantic comparisons."""
    result: dict[str, str] = {}
    scripts_dir = channel_dir / "scripts"
    for name in ("deploy.js", "undeploy.js", "preprocessor.js", "postprocessor.js"):
        path = scripts_dir / name
        if path.is_file():
            result[name] = path.read_text(encoding="utf-8")
    for steps_json in scripts_dir.rglob("steps.json"):
        manifest = json.loads(steps_json.read_text(encoding="utf-8"))
        for step in manifest.get("steps") or []:
            if step.get("kind") != "javascript" or not step.get("file"):
                continue
            file_path = steps_json.parent / str(step["file"])
            key = str(file_path.relative_to(channel_dir))
            result[key] = file_path.read_text(encoding="utf-8") if file_path.is_file() else ""
    return result

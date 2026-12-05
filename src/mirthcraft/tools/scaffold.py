"""Clone a channel workspace from an existing pulled base or fixture XML.

Never invents Mirth XStream graphs; it only retargets ``<id>`` / ``<name>`` on a
known-good ``.mirth_base.xml`` (or fixture) and decompiles.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from lxml import etree

from mirthcraft.core.paths import (
    bundled_demo_dir,
    ensure_under,
    fixtures_root,
    resolve_readable_file,
)
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.core.xml_safe import fromstring_safe, local_name
from mirthcraft.tools.authoring import resolve_channel_dir


def _channel_root(xml: bytes) -> etree._Element:
    root = fromstring_safe(xml)
    if local_name(root.tag) == "channel":
        return root
    for elem in root.iter():
        if local_name(elem.tag) == "channel":
            return elem
    raise ValueError("Channel XML root <channel> not found")


def retarget_channel_xml(
    xml: bytes | str,
    *,
    name: str,
    channel_id: str | None = None,
) -> bytes:
    """Return channel XML with top-level ``<id>`` / ``<name>`` replaced."""
    raw = xml.encode("utf-8") if isinstance(xml, str) else xml
    channel = _channel_root(raw)
    new_id = channel_id or str(uuid.uuid4())
    id_set = False
    name_set = False
    for child in channel:
        tag = local_name(child.tag)
        if tag == "id" and not id_set:
            child.text = new_id
            id_set = True
        elif tag == "name" and not name_set:
            child.text = name
            name_set = True
    if not id_set:
        raise ValueError("Source channel XML missing top-level <id>")
    if not name_set:
        raise ValueError("Source channel XML missing top-level <name>")
    # Emit a single <channel> document (unwrap list wrappers).
    return etree.tostring(channel, encoding="utf-8", xml_declaration=True)


def resolve_scaffold_source(
    workspace: Path,
    *,
    from_channel_dir: str | None = None,
    from_xml: str | Path | None = None,
) -> Path:
    """Resolve a readable source ``.mirth_base.xml`` or raw channel XML file."""
    if from_channel_dir and from_xml:
        raise ValueError("Pass only one of from_channel_dir / from_xml")
    if from_channel_dir:
        channel_dir = resolve_channel_dir(workspace, channel_dir=from_channel_dir)
        base = channel_dir / ".mirth_base.xml"
        if not base.is_file():
            raise FileNotFoundError(f"Missing {base}")
        return base
    if from_xml is None:
        raise ValueError("Provide from_channel_dir or from_xml (fixture / path)")
    extra: list[Path] = []
    fixtures = fixtures_root()
    if fixtures is not None:
        extra.append(fixtures)
    demo = bundled_demo_dir()
    if demo.is_dir():
        extra.append(demo)
    return resolve_readable_file(
        workspace,
        from_xml,
        label="scaffold_source",
        extra_roots=extra,
    )


def scaffold_channel(
    workspace: Path,
    *,
    name: str,
    from_channel_dir: str | None = None,
    from_xml: str | Path | None = None,
    channel_id: str | None = None,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Create a new channel workspace directory by cloning a known-good base XML."""
    from mirthcraft.core.xml_engine import slugify

    workspace = workspace.expanduser().resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    source = resolve_scaffold_source(
        workspace, from_channel_dir=from_channel_dir, from_xml=from_xml
    )
    # Source may be under fixtures; destination must stay in workspace.
    ensure_under(workspace / "channels", workspace, label="channels")

    new_id = channel_id or str(uuid.uuid4())
    expected = workspace / "channels" / f"{slugify(name)}-{slugify(new_id)[:8]}"
    if expected.exists() and not overwrite:
        raise FileExistsError(
            f"Channel workspace already exists: {expected} "
            "(pass overwrite=True / --overwrite to replace)"
        )
    compiled = retarget_channel_xml(
        source.read_bytes(), name=name, channel_id=new_id
    )
    channel_dir = XmlEngine().decompile_channel(compiled, workspace).resolve()
    ensure_under(channel_dir, workspace, label="scaffold_channel_dir")
    return {
        "ok": True,
        "action": "scaffolded",
        "channel_id": new_id,
        "channel_name": name,
        "path": str(channel_dir),
        "source": str(source),
        "detail": "Cloned from existing base/fixture; no invented XStream graph",
    }

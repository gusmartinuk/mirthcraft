"""Workspace pull / backup / validation helpers."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.core.linter import WorkspaceLinter
from mirthcraft.core.xml_engine import XmlEngine, slugify

_SAFE_ID = re.compile(r"[^a-zA-Z0-9._-]+")


def safe_filename(value: str, *, fallback: str = "item") -> str:
    cleaned = _SAFE_ID.sub("-", value.strip()).strip(".-")
    return cleaned or fallback


async def pull_channels(
    client: MirthClient,
    workspace: Path,
    *,
    channel_ids: list[str] | None = None,
) -> dict[str, Any]:
    workspace.mkdir(parents=True, exist_ok=True)
    engine = XmlEngine()
    channels = await client.list_channels()
    if channel_ids:
        wanted = set(channel_ids)
        channels = [c for c in channels if str(c.get("id")) in wanted]

    pulled: list[dict[str, str]] = []
    for channel in channels:
        channel_id = str(channel.get("id"))
        xml = await client.get_channel_xml(channel_id)
        channel_dir = engine.decompile_channel(xml, workspace)
        pulled.append(
            {
                "id": channel_id,
                "name": str(channel.get("name") or ""),
                "path": str(channel_dir),
            }
        )

    manifest = {
        "pulled_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "target": client.profile.key,
        "base_url": client.profile.base_url,
        "channels": pulled,
    }
    (workspace / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def validate_workspace(
    workspace: Path,
    *,
    standards_path: Path,
) -> dict[str, Any]:
    """Lint all channel scripts under workspace against coding_standards.yaml."""
    linter = WorkspaceLinter.from_yaml(standards_path)
    report = linter.lint_workspace(workspace)
    return report.as_dict()


async def export_backup(
    client: MirthClient,
    backup_root: Path,
    *,
    channel_ids: list[str] | None = None,
) -> dict[str, Any]:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = backup_root / f"backup-{stamp}"
    channels_dir = out / "channels"
    channels_dir.mkdir(parents=True, exist_ok=True)
    channels_root = channels_dir.resolve()
    channels = await client.list_channels()
    if channel_ids:
        wanted = set(channel_ids)
        channels = [c for c in channels if str(c.get("id")) in wanted]
    written: list[str] = []
    for channel in channels:
        channel_id = str(channel.get("id"))
        name = str(channel.get("name") or channel_id)
        xml = await client.get_channel_xml(channel_id)
        filename = f"{slugify(name)}-{safe_filename(channel_id)}.xml"
        path = (channels_dir / filename).resolve()
        if not path.is_relative_to(channels_root):
            raise ValueError(f"Refusing to write backup outside target dir: {path}")
        path.write_text(xml, encoding="utf-8")
        written.append(str(path))
    meta = {
        "created_at": stamp,
        "target": client.profile.key,
        "files": written,
    }
    (out / "backup.meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta

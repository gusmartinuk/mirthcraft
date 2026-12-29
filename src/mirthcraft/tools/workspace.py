"""Workspace pull / backup / validation helpers."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from lxml import etree

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.core.global_scripts import parse_global_scripts_map, scripts_meta, slug_for_key
from mirthcraft.core.linter import LintProfile, WorkspaceLinter
from mirthcraft.core.revisions import RevisionHistoryStore, extract_channel_revision
from mirthcraft.core.xml_engine import (
    MAX_CHANNEL_SLUG,
    MAX_STEP_SLUG,
    XmlEngine,
    slugify,
)
from mirthcraft.core.xml_safe import fromstring_safe, local_name

_SAFE_ID = re.compile(r"[^a-zA-Z0-9._-]+")


def safe_filename(value: str, *, fallback: str = "item", max_len: int | None = 64) -> str:
    cleaned = _SAFE_ID.sub("-", value.strip()).strip(".-") or fallback
    if max_len is not None and len(cleaned) > max_len:
        digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()[:6]
        prefix_len = max(1, max_len - len(digest) - 1)
        prefix = cleaned[:prefix_len].rstrip(".-") or fallback
        return f"{prefix}-{digest}"
    return cleaned


def _parse_int_revision(raw: Any) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw
    text = str(raw).strip()
    if text.isdigit():
        return int(text)
    return None


def _scan_local_channels(workspace: Path) -> dict[str, dict[str, Any]]:
    """Index existing pulled channels by channel_id using channel.meta.json + .mirth_base.xml."""
    local_by_id: dict[str, dict[str, Any]] = {}
    channels_dir = workspace.resolve() / "channels"
    if not channels_dir.is_dir():
        return local_by_id
    for entry in sorted(channels_dir.iterdir()):
        if not entry.is_dir():
            continue
        meta_path = entry / "channel.meta.json"
        base_xml = entry / ".mirth_base.xml"
        if not meta_path.is_file() or not base_xml.is_file():
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        cid = str(meta.get("id") or "").strip()
        if not cid:
            continue
        try:
            xml_bytes = base_xml.read_bytes()
        except OSError:
            continue
        rev = _parse_int_revision(meta.get("revision"))
        if rev is None:
            rev = extract_channel_revision(xml_bytes)
        local_by_id[cid] = {
            "path": str(entry.resolve()),
            "revision": rev,
            "sha256": hashlib.sha256(xml_bytes).hexdigest(),
        }
    return local_by_id


async def pull_channels(
    client: MirthClient,
    workspace: Path,
    *,
    channel_ids: list[str] | None = None,
    incremental: bool = True,
    verbose: bool | None = None,
    max_concurrency: int = 8,
) -> dict[str, Any]:
    started = time.perf_counter()
    workspace_resolved = workspace.resolve()
    workspace_resolved.mkdir(parents=True, exist_ok=True)
    engine = XmlEngine()
    channels = await client.list_channel_summaries()
    if channel_ids:
        wanted = set(channel_ids)
        channels = [c for c in channels if str(c.get("id")) in wanted]

    local_by_id = _scan_local_channels(workspace_resolved)

    status_by_id: dict[str, dict[str, Any]] = {}
    if hasattr(client, "get_channel_statuses"):
        try:
            status_rows = await client.get_channel_statuses()
        except Exception:  # noqa: BLE001 - best-effort revision/state lookup
            status_rows = []
        for item in status_rows or []:
            if not isinstance(item, dict):
                continue
            channel_obj = item.get("channel")
            cid_raw = (
                item.get("channelId")
                or (channel_obj.get("id") if isinstance(channel_obj, dict) else None)
                or item.get("id")
            )
            if not cid_raw:
                continue
            state_val = item.get("state") or item.get("status") or item.get("channelState")
            status_by_id[str(cid_raw)] = {
                "state": str(state_val) if state_val is not None else None,
                "revision": _parse_int_revision(item.get("revision")),
            }

    entries_by_id: dict[str, dict[str, Any]] = {}
    to_fetch: list[dict[str, Any]] = []
    pulled_count = 0
    updated_count = 0
    unchanged_count = 0
    errors: list[dict[str, Any]] = []

    for channel in channels:
        channel_id = str(channel.get("id") or "")
        channel_name = str(channel.get("name") or "")
        st = status_by_id.get(channel_id) or {}
        server_rev = st.get("revision")
        state_val = st.get("state") or "UNDEPLOYED"
        local = local_by_id.get(channel_id)
        if (
            incremental
            and local is not None
            and server_rev is not None
            and local.get("revision") == server_rev
            and (Path(str(local["path"])) / ".mirth_base.xml").is_file()
        ):
            unchanged_count += 1
            entries_by_id[channel_id] = {
                "id": channel_id,
                "name": channel_name,
                "path": str(local["path"]),
                "revision": server_rev,
                "state": state_val,
            }
        else:
            to_fetch.append(channel)

    sem = asyncio.Semaphore(max(1, max_concurrency))

    async def _fetch_one(channel: dict[str, Any]) -> tuple[dict[str, Any], str | None, str | None]:
        cid = str(channel.get("id") or "")
        async with sem:
            try:
                xml = await client.get_channel_xml(cid)
                return channel, xml, None
            except Exception as exc:  # noqa: BLE001 - isolate single-channel failures
                return channel, None, str(exc)

    fetched_results = await asyncio.gather(*[_fetch_one(ch) for ch in to_fetch])

    history = RevisionHistoryStore(workspace_resolved)
    for channel, xml, err in fetched_results:
        channel_id = str(channel.get("id") or "")
        channel_name = str(channel.get("name") or "")
        st = status_by_id.get(channel_id) or {}
        state_val = st.get("state") or "UNDEPLOYED"
        if err is not None or xml is None:
            errors.append(
                {
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "detail": err or "Empty channel XML response",
                }
            )
            continue

        xml_bytes = xml.encode("utf-8")
        digest = hashlib.sha256(xml_bytes).hexdigest()
        local = local_by_id.get(channel_id)
        extracted_rev = extract_channel_revision(xml_bytes)
        effective_rev = extracted_rev if extracted_rev is not None else st.get("revision")

        if local is None:
            pulled_count += 1
        elif local.get("sha256") == digest:
            unchanged_count += 1
        else:
            updated_count += 1

        try:
            channel_dir = engine.decompile_channel(xml, workspace_resolved).resolve()
            history.record_snapshot(
                channel_id,
                xml,
                channel_name=channel_name,
                source="pull",
                target=client.profile.key,
            )
        except Exception as exc:  # noqa: BLE001 - isolate decompile/parse errors
            errors.append(
                {
                    "channel_id": channel_id,
                    "channel_name": channel_name,
                    "detail": str(exc),
                }
            )
            continue

        entries_by_id[channel_id] = {
            "id": channel_id,
            "name": channel_name,
            "path": str(channel_dir),
            "revision": effective_rev,
            "state": state_val,
        }

    all_entries = [
        entries_by_id[str(ch.get("id") or "")]
        for ch in channels
        if str(ch.get("id") or "") in entries_by_id
    ]

    duration_ms = int((time.perf_counter() - started) * 1000)
    manifest_path = workspace_resolved / "manifest.json"
    manifest: dict[str, Any] = {
        "pulled_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "target": client.profile.key,
        "base_url": client.profile.base_url,
        "incremental": incremental,
        "total_channels": len(channels),
        "pulled": pulled_count,
        "updated": updated_count,
        "unchanged": unchanged_count,
        "failed": len(errors),
        "duration_ms": duration_ms,
        "errors": errors,
        "channels": all_entries,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    include_channels = (verbose is True) or (verbose is None and len(all_entries) <= 20)
    result: dict[str, Any] = {
        "pulled_at": manifest["pulled_at"],
        "target": manifest["target"],
        "base_url": manifest["base_url"],
        "incremental": incremental,
        "total_channels": len(channels),
        "pulled": pulled_count,
        "updated": updated_count,
        "unchanged": unchanged_count,
        "failed": len(errors),
        "duration_ms": duration_ms,
        "errors": errors,
        "manifest_path": str(manifest_path),
    }
    if include_channels:
        result["channels"] = all_entries
    else:
        result["channels_omitted"] = len(all_entries)
        result["note"] = (
            "Compact summary returned; full channel list saved in manifest.json. "
            "Pass verbose=true to include all channel paths."
        )
    return result


def validate_workspace(
    workspace: Path,
    *,
    standards_path: Path,
    profile: LintProfile = "standard",
) -> dict[str, Any]:
    """Lint all channel scripts under workspace against coding_standards.yaml."""
    linter = WorkspaceLinter.from_yaml(standards_path, profile=profile)
    report = linter.lint_workspace(workspace)
    out = report.as_dict()
    out["profile"] = profile
    return out


def _template_code_text(template_elem: etree._Element) -> str:
    for child in template_elem:
        if local_name(child.tag) in {"code", "script"} and child.text:
            return child.text
    for elem in template_elem.iter():
        if local_name(elem.tag) == "code" and elem.text:
            return elem.text
    return ""


async def pull_code_templates(
    client: MirthClient,
    workspace: Path,
    *,
    library_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Pull code template libraries into workspace/code_templates/<slug>/."""
    root = workspace / "code_templates"
    root.mkdir(parents=True, exist_ok=True)
    libraries = await client.list_code_templates()
    if library_ids:
        wanted = set(library_ids)
        libraries = [lib for lib in libraries if str(lib.get("id")) in wanted]

    pulled: list[dict[str, Any]] = []
    for library in libraries:
        library_id = str(library.get("id") or "")
        name = str(library.get("name") or library_id or "library")
        if not library_id:
            continue
        xml = await client.get_code_template_library_xml(library_id)
        slug = f"{slugify(name, max_len=MAX_CHANNEL_SLUG)}-{safe_filename(library_id)[:8]}"
        lib_dir = root / slug
        lib_dir.mkdir(parents=True, exist_ok=True)
        (lib_dir / ".mirth_base.xml").write_text(xml, encoding="utf-8")

        templates_meta: list[dict[str, str]] = []
        used_slugs: set[str] = set()
        xml_root = fromstring_safe(xml.encode("utf-8"))
        for elem in xml_root.iter():
            if local_name(elem.tag) != "codeTemplate":
                continue
            tid = ""
            tname = ""
            for child in elem:
                tag = local_name(child.tag)
                if tag == "id" and child.text:
                    tid = child.text.strip()
                elif tag == "name" and child.text:
                    tname = child.text.strip()
            if not tid:
                continue
            base_slug = slugify(tname or tid, max_len=MAX_STEP_SLUG)
            tslug = base_slug
            n = 2
            while tslug in used_slugs:
                tslug = f"{base_slug}-{n}"
                n += 1
            used_slugs.add(tslug)
            code = _template_code_text(elem)
            (lib_dir / f"{tslug}.js").write_text(code, encoding="utf-8")
            templates_meta.append({"id": tid, "name": tname, "slug": tslug})

        keep_js = {f"{item['slug']}.js" for item in templates_meta}
        for stale in lib_dir.glob("*.js"):
            if stale.name not in keep_js:
                stale.unlink()

        meta = {
            "id": library_id,
            "name": name,
            "slug": slug,
            "templates": templates_meta,
            "pulled_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }
        (lib_dir / "library.meta.json").write_text(
            json.dumps(meta, indent=2) + "\n", encoding="utf-8"
        )
        pulled.append({"id": library_id, "name": name, "path": str(lib_dir)})

    manifest = {
        "pulled_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "target": client.profile.key,
        "libraries": pulled,
    }
    (root / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


async def pull_global_scripts(
    client: MirthClient,
    workspace: Path,
) -> dict[str, Any]:
    """Pull server global scripts into ``workspace/global_scripts/`` (patch-based)."""
    root = workspace / "global_scripts"
    root.mkdir(parents=True, exist_ok=True)
    xml = await client.get_global_scripts_xml()
    (root / ".mirth_base.xml").write_text(xml, encoding="utf-8")

    by_key = parse_global_scripts_map(xml)
    meta_scripts = scripts_meta(by_key)
    keep_js = {row["file"] for row in meta_scripts}
    for key, body in by_key.items():
        slug = slug_for_key(key)
        (root / f"{slug}.js").write_text(body, encoding="utf-8")
    for stale in root.glob("*.js"):
        if stale.name not in keep_js:
            stale.unlink()

    meta = {
        "pulled_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "target": client.profile.key,
        "base_url": client.profile.base_url,
        "scripts": meta_scripts,
        "path": str(root.resolve()),
    }
    (root / "global_scripts.meta.json").write_text(
        json.dumps(meta, indent=2) + "\n", encoding="utf-8"
    )
    (root / "manifest.json").write_text(
        json.dumps(
            {
                "pulled_at": meta["pulled_at"],
                "target": meta["target"],
                "scripts": meta_scripts,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return meta


async def export_backup(
    client: MirthClient,
    backup_root: Path,
    *,
    channel_ids: list[str] | None = None,
    library_ids: list[str] | None = None,
    include_code_templates: bool = True,
    include_global_scripts: bool = True,
) -> dict[str, Any]:
    """Export timestamped channel XMLs (+ code templates / global scripts when enabled).

    Layout under ``backup-<stamp>/``:
    - ``channels/*.xml``: flat channel XML (legacy backup shape)
    - ``code_templates/<slug>/``: pull-shaped libraries (``.mirth_base.xml`` + ``*.js``)
    - ``global_scripts/``: pull-shaped server scripts (``.mirth_base.xml`` + ``*.js``)
    - ``backup.meta.json``
    """
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out = backup_root / f"backup-{stamp}"
    channels_dir = out / "channels"
    channels_dir.mkdir(parents=True, exist_ok=True)
    channels_root = channels_dir.resolve()
    channels = await client.list_channel_summaries()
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

    libraries: list[dict[str, Any]] = []
    if include_code_templates:
        template_manifest = await pull_code_templates(
            client, out, library_ids=library_ids
        )
        libraries = list(template_manifest.get("libraries") or [])

    global_meta: dict[str, Any] | None = None
    if include_global_scripts:
        global_meta = await pull_global_scripts(client, out)

    meta = {
        "created_at": stamp,
        "target": client.profile.key,
        "files": written,
        "code_template_libraries": libraries,
        "global_scripts": global_meta,
    }
    (out / "backup.meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta

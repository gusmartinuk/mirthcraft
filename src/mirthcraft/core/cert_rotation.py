"""Safe dry-run-first bulk SSL certificate alias rotation and batch rollback (MC-161)."""

from __future__ import annotations

import difflib
import json
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from lxml import etree

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.config import PolicyProfile
from mirthcraft.core import revisions as revisions_core
from mirthcraft.core.paths import ensure_under
from mirthcraft.core.redactor import Redactor
from mirthcraft.core.secrets_scrub import scrub_sensitive_text
from mirthcraft.core.ssl_audit import (
    _LOCAL_ALIAS_TAGS,
    _compute_blast_radius,
    _find_ssl_blocks,
)
from mirthcraft.core.workspace_search import (
    _channel_enabled_flag,
    _iter_connectors,
    _load_live_states,
)
from mirthcraft.core.xml_engine import XmlEngine, _find_child, _local
from mirthcraft.core.xml_safe import fromstring_safe
from mirthcraft.tools.workspace import _parse_int_revision, _scan_local_channels, pull_channels

UsageScope = Literal["both", "local", "trusted"]

_BATCH_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")
_MAX_DIFF_CHARS = 4000


def _rotations_dir(workspace: Path) -> Path:
    return workspace.resolve() / ".history" / "rotations"


def _validate_usage_type(usage_type: str) -> None:
    if usage_type not in {"both", "local", "trusted"}:
        raise ValueError("usage_type must be one of: both, local, trusted")


def patch_channel_certificate_alias(
    xml: bytes | str,
    *,
    old_alias: str,
    new_alias: str,
    usage_type: UsageScope = "both",
) -> tuple[bytes, list[dict[str, Any]]]:
    """Patch certificate alias references in-place inside a channel's XStream XML.

    Preserves all unrelated XStream structure and avoids duplicate entries inside
    ``<trustedCertificates>`` when ``new_alias`` is already listed.
    """
    _validate_usage_type(usage_type)
    old_val = (old_alias or "").strip()
    new_val = (new_alias or "").strip()
    if not old_val or not new_val:
        raise ValueError("old_alias and new_alias must not be empty")
    if old_val == new_val:
        raise ValueError("old_alias and new_alias must differ")

    raw = xml.encode("utf-8") if isinstance(xml, str) else xml
    root = fromstring_safe(raw)
    channel_elem = root if _local(root.tag) == "channel" else root.find(".//channel")
    if channel_elem is None:
        return raw, []

    want_local = usage_type in {"both", "local"}
    want_trusted = usage_type in {"both", "trusted"}
    changes: list[dict[str, Any]] = []

    for role, conn_name, conn_enabled, conn_elem in _iter_connectors(channel_elem):
        props = _find_child(conn_elem, "properties")
        if props is None:
            continue
        ssl_blocks = _find_ssl_blocks(props)
        if not ssl_blocks:
            continue
        for block in ssl_blocks:
            if want_local:
                for elem in block.iter():
                    if _local(elem.tag).lower() in _LOCAL_ALIAS_TAGS:
                        current = (elem.text or "").strip()
                        if current == old_val:
                            elem.text = new_val
                            changes.append(
                                {
                                    "connector_name": conn_name,
                                    "connector_role": role,
                                    "connector_enabled": conn_enabled,
                                    "field": _local(elem.tag),
                                    "old_alias": old_val,
                                    "new_alias": new_val,
                                }
                            )
            if want_trusted:
                for elem in block.iter():
                    if _local(elem.tag).lower() != "trustedcertificates":
                        continue
                    string_children = [c for c in elem if _local(c.tag).lower() == "string"]
                    if string_children:
                        existing = {(c.text or "").strip() for c in string_children}
                        for child in list(string_children):
                            current = (child.text or "").strip()
                            if current != old_val:
                                continue
                            if new_val in existing:
                                elem.remove(child)
                                changes.append(
                                    {
                                        "connector_name": conn_name,
                                        "connector_role": role,
                                        "connector_enabled": conn_enabled,
                                        "field": "trustedCertificates",
                                        "old_alias": old_val,
                                        "new_alias": new_val,
                                        "deduplicated": True,
                                    }
                                )
                            else:
                                child.text = new_val
                                existing.add(new_val)
                                changes.append(
                                    {
                                        "connector_name": conn_name,
                                        "connector_role": role,
                                        "connector_enabled": conn_enabled,
                                        "field": "trustedCertificates",
                                        "old_alias": old_val,
                                        "new_alias": new_val,
                                    }
                                )
                    elif (elem.text or "").strip() == old_val:
                        elem.text = new_val
                        changes.append(
                            {
                                "connector_name": conn_name,
                                "connector_role": role,
                                "connector_enabled": conn_enabled,
                                "field": "trustedCertificates",
                                "old_alias": old_val,
                                "new_alias": new_val,
                            }
                        )

    if not changes:
        return raw, []
    return etree.tostring(root, encoding="utf-8", xml_declaration=True), changes


def _pretty_xml_lines(raw: bytes) -> list[str]:
    try:
        elem = fromstring_safe(raw)
        return etree.tostring(elem, encoding="unicode", pretty_print=True).splitlines()
    except Exception:  # noqa: BLE001
        return raw.decode("utf-8", errors="replace").splitlines()


def _make_redacted_xml_diff(
    before: bytes,
    after: bytes,
    *,
    label: str,
    redactor: Redactor,
) -> str:
    diff_lines = list(
        difflib.unified_diff(
            _pretty_xml_lines(before),
            _pretty_xml_lines(after),
            fromfile=f"a/{label}.xml",
            tofile=f"b/{label}.xml",
            lineterm="",
            n=2,
        )
    )
    scrubbed = scrub_sensitive_text("\n".join(diff_lines), redactor=redactor)
    if len(scrubbed) > _MAX_DIFF_CHARS:
        return scrubbed[: _MAX_DIFF_CHARS - 3] + "..."
    return scrubbed


def _connector_ssl_enabled_map(channel_elem: etree._Element) -> dict[tuple[str, str], bool]:
    enabled_map: dict[tuple[str, str], bool] = {}
    for role, conn_name, _ce, conn_elem in _iter_connectors(channel_elem):
        props = _find_child(conn_elem, "properties")
        if props is None:
            continue
        ssl_blocks = _find_ssl_blocks(props)
        if not ssl_blocks:
            enabled_map[(role, conn_name)] = False
            continue
        ssl_on = True
        for block in ssl_blocks:
            for elem in block.iter():
                tag_low = _local(elem.tag).lower()
                val = (elem.text or "").strip().lower()
                if (tag_low == "enabled" and val == "false") or (
                    tag_low == "mode" and val == "none"
                ):
                    ssl_on = False
        enabled_map[(role, conn_name)] = ssl_on
    return enabled_map


async def plan_certificate_rotation(
    client: MirthClient | None,
    workspace: Path,
    redactor: Redactor,
    *,
    old_alias: str,
    new_alias: str,
    usage_type: UsageScope = "both",
    channel_ids: list[str] | None = None,
    include_dormant: bool = True,
    auto_sync: bool = True,
) -> dict[str, Any]:
    """Read-only rotation plan: preview affected channels, connectors, and redacted XML diffs."""
    _validate_usage_type(usage_type)
    old_val = (old_alias or "").strip()
    new_val = (new_alias or "").strip()
    if not old_val or not new_val:
        raise ValueError("old_alias and new_alias must not be empty")
    if old_val == new_val:
        raise ValueError("old_alias and new_alias must differ")

    ws = workspace.resolve()
    if auto_sync and client is not None:
        await pull_channels(
            client,
            ws,
            channel_ids=channel_ids,
            incremental=True,
            verbose=False,
        )

    states_by_id = await _load_live_states(client, ws)
    channels_dir = ws / "channels"
    wanted = set(channel_ids) if channel_ids else None

    channels_scanned = 0
    critical_connectors = 0
    dormant_connectors = 0
    total_connectors = 0
    channel_plans: list[dict[str, Any]] = []

    if channels_dir.is_dir():
        for ch_dir in sorted(channels_dir.iterdir()):
            if not ch_dir.is_dir():
                continue
            base_xml = ch_dir / ".mirth_base.xml"
            if not base_xml.is_file():
                continue
            meta: dict[str, Any] = {}
            meta_path = ch_dir / "channel.meta.json"
            if meta_path.is_file():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    meta = {}
            cid = str(meta.get("id") or ch_dir.name)
            if wanted is not None and cid not in wanted:
                continue
            cname = str(meta.get("name") or ch_dir.name)
            ch_state = states_by_id.get(cid, "UNDEPLOYED")
            try:
                raw_xml = base_xml.read_bytes()
                root = fromstring_safe(raw_xml)
            except Exception:  # noqa: BLE001
                continue
            channel_elem = root if _local(root.tag) == "channel" else root.find(".//channel")
            if channel_elem is None:
                continue

            channels_scanned += 1
            patched_xml, changes = patch_channel_certificate_alias(
                raw_xml,
                old_alias=old_val,
                new_alias=new_val,
                usage_type=usage_type,
            )
            if not changes:
                continue

            ch_enabled = _channel_enabled_flag(channel_elem)
            ssl_on_map = _connector_ssl_enabled_map(channel_elem)
            has_critical = False
            ch_crit = 0
            ch_dorm = 0
            for chg in changes:
                ssl_on = ssl_on_map.get((chg["connector_role"], chg["connector_name"]), True)
                br = _compute_blast_radius(
                    channel_state=ch_state,
                    channel_enabled=ch_enabled,
                    connector_enabled=bool(chg["connector_enabled"]),
                    ssl_enabled=ssl_on,
                )
                chg["blast_radius"] = br
                if br == "CRITICAL":
                    has_critical = True
                    ch_crit += 1
                else:
                    ch_dorm += 1

            if not include_dormant and not has_critical:
                continue

            rev = _parse_int_revision(meta.get("revision"))
            if rev is None:
                rev = revisions_core.extract_channel_revision(raw_xml)

            critical_connectors += ch_crit
            dormant_connectors += ch_dorm
            total_connectors += len(changes)
            channel_plans.append(
                {
                    "channel_id": cid,
                    "channel_name": cname,
                    "channel_state": ch_state,
                    "revision": rev,
                    "connector_changes": changes,
                    "xml_diff": _make_redacted_xml_diff(
                        raw_xml,
                        patched_xml,
                        label=ch_dir.name,
                        redactor=redactor,
                    ),
                }
            )

    return {
        "ok": True,
        "action": "plan",
        "old_alias": old_val,
        "new_alias": new_val,
        "usage_type": usage_type,
        "include_dormant": include_dormant,
        "channels_scanned": channels_scanned,
        "channels_affected": len(channel_plans),
        "connectors_affected": total_connectors,
        "critical_connectors": critical_connectors,
        "dormant_connectors": dormant_connectors,
        "affected_channel_ids": [c["channel_id"] for c in channel_plans],
        "changes": channel_plans,
    }


def _load_batch_manifest(workspace: Path, batch_id: str) -> tuple[Path, dict[str, Any]]:
    clean = (batch_id or "").strip()
    if not clean or not _BATCH_ID_RE.match(clean):
        raise ValueError(f"Invalid rollback_batch_id: {batch_id!r}")
    rot_dir = _rotations_dir(workspace)
    manifest_path = ensure_under(
        rot_dir / f"{clean}.json",
        workspace.resolve(),
        label="rollback_batch_id",
    )
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Rotation batch manifest not found: {clean}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Corrupted rotation batch manifest: {clean}")
    return manifest_path, data


async def apply_certificate_rotation(
    client: MirthClient,
    workspace: Path,
    redactor: Redactor,
    *,
    old_alias: str | None = None,
    new_alias: str | None = None,
    usage_type: UsageScope = "both",
    channel_ids: list[str] | None = None,
    include_dormant: bool = True,
    dry_run: bool = True,
    override: bool = False,
    rollback_batch_id: str | None = None,
    standards_path: Path | None = None,
) -> dict[str, Any]:
    """DEV-only bulk certificate alias rotation with pre/post snapshots and batch rollback."""
    if client.profile.policy != PolicyProfile.DEV:
        raise PermissionError("apply_certificate_rotation is restricted to DEV policy")

    ws = workspace.resolve()

    # Branch A: batch rollback
    if rollback_batch_id is not None and rollback_batch_id.strip():
        _path, manifest = _load_batch_manifest(ws, rollback_batch_id)
        batch_channels = list(manifest.get("channels") or [])
        if dry_run:
            return {
                "ok": True,
                "action": "rollback_dry_run",
                "dry_run": True,
                "batch_id": manifest.get("batch_id") or rollback_batch_id.strip(),
                "old_alias": manifest.get("old_alias"),
                "new_alias": manifest.get("new_alias"),
                "channels_to_rollback": len(batch_channels),
                "channels": batch_channels,
                "detail": "Dry-run rollback preview. Pass dry_run=false to restore snapshots.",
            }

        results: list[dict[str, Any]] = []
        rolled_back = 0
        failed = 0
        for row in batch_channels:
            cid = str(row.get("channel_id") or "")
            prev_rev = _parse_int_revision(row.get("previous_revision"))
            if not cid or prev_rev is None:
                failed += 1
                results.append(
                    {
                        "channel_id": cid,
                        "ok": False,
                        "detail": "Missing channel_id or previous_revision in batch manifest.",
                    }
                )
                continue
            res = await revisions_core.rollback_channel_revision(
                client,
                ws,
                cid,
                prev_rev,
                dry_run=False,
                standards_path=standards_path,
            )
            if res.get("ok"):
                rolled_back += 1
            else:
                failed += 1
            results.append(
                {
                    "channel_id": cid,
                    "channel_name": row.get("channel_name"),
                    "rollback_to_revision": prev_rev,
                    "ok": bool(res.get("ok")),
                    "action": res.get("action"),
                    "detail": res.get("detail"),
                }
            )
        return {
            "ok": failed == 0,
            "action": "rolled_back",
            "dry_run": False,
            "batch_id": manifest.get("batch_id") or rollback_batch_id.strip(),
            "channels_rolled_back": rolled_back,
            "channels_failed": failed,
            "affected_channel_ids": [str(r.get("channel_id") or "") for r in batch_channels],
            "results": results,
            "next_step": "Call deploy_channels on affected_channel_ids to apply rolled-back XML.",
        }

    # Branch B: rotation plan/apply
    if not old_alias or not new_alias:
        raise ValueError("Provide old_alias and new_alias (or rollback_batch_id).")

    plan = await plan_certificate_rotation(
        client,
        ws,
        redactor,
        old_alias=old_alias,
        new_alias=new_alias,
        usage_type=usage_type,
        channel_ids=channel_ids,
        include_dormant=include_dormant,
        auto_sync=True,
    )
    if dry_run or plan["channels_affected"] == 0:
        return {
            **plan,
            "action": "dry_run",
            "dry_run": True,
        }

    batch_id = f"rot-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(3)}"
    local_by_id = _scan_local_channels(ws)
    history = revisions_core.RevisionHistoryStore(ws)
    engine = XmlEngine()

    results = []
    batch_entries: list[dict[str, Any]] = []
    updated_count = 0
    failed_count = 0

    for ch_plan in plan["changes"]:
        cid = str(ch_plan["channel_id"])
        cname = str(ch_plan["channel_name"])
        try:
            live_xml = await client.get_channel_xml(cid)
        except MirthApiError as exc:
            failed_count += 1
            results.append(
                {
                    "channel_id": cid,
                    "channel_name": cname,
                    "ok": False,
                    "detail": exc.format_summary(),
                }
            )
            continue

        live_rev = revisions_core.extract_channel_revision(live_xml)
        local_meta = local_by_id.get(cid)
        local_rev = local_meta.get("revision") if local_meta else None
        if (
            not override
            and live_rev is not None
            and local_rev is not None
            and live_rev != local_rev
        ):
            failed_count += 1
            results.append(
                {
                    "channel_id": cid,
                    "channel_name": cname,
                    "ok": False,
                    "detail": (
                        f"Revision conflict: local revision is {local_rev}, server is {live_rev}. "
                        "Re-sync or pass override=true."
                    ),
                }
            )
            continue

        patched_xml, changes = patch_channel_certificate_alias(
            live_xml,
            old_alias=old_alias,
            new_alias=new_alias,
            usage_type=usage_type,
        )
        if not changes:
            results.append(
                {
                    "channel_id": cid,
                    "channel_name": cname,
                    "ok": True,
                    "skipped": True,
                    "detail": "Alias no longer present on live server channel.",
                }
            )
            continue

        pre_snap = history.record_snapshot(
            cid,
            live_xml,
            channel_name=cname,
            source="pre_push",
            target=client.profile.key,
            comment=f"pre-cert-rotation {batch_id}: {old_alias} -> {new_alias}",
        )

        try:
            accepted = await client.update_channel(cid, patched_xml, override=override)
            if not accepted:
                failed_count += 1
                results.append(
                    {
                        "channel_id": cid,
                        "channel_name": cname,
                        "ok": False,
                        "detail": "Server rejected channel update.",
                    }
                )
                continue
            readback_xml = await client.get_channel_xml(cid)
            engine.decompile_channel(readback_xml, ws)
            post_snap = history.record_snapshot(
                cid,
                readback_xml,
                channel_name=cname,
                source="post_push",
                target=client.profile.key,
                comment=f"post-cert-rotation {batch_id}: {old_alias} -> {new_alias}",
            )
        except MirthApiError as exc:
            failed_count += 1
            results.append(
                {
                    "channel_id": cid,
                    "channel_name": cname,
                    "ok": False,
                    "detail": exc.format_summary(),
                }
            )
            continue

        updated_count += 1
        prev_rev = pre_snap.revision if pre_snap.revision is not None else live_rev
        new_rev = post_snap.revision
        batch_entries.append(
            {
                "channel_id": cid,
                "channel_name": cname,
                "previous_revision": prev_rev,
                "new_revision": new_rev,
                "connector_count": len(changes),
            }
        )
        results.append(
            {
                "channel_id": cid,
                "channel_name": cname,
                "ok": True,
                "previous_revision": prev_rev,
                "new_revision": new_rev,
                "connector_count": len(changes),
            }
        )

    rot_dir = _rotations_dir(ws)
    rot_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "batch_id": batch_id,
        "old_alias": old_alias.strip(),
        "new_alias": new_alias.strip(),
        "usage_type": usage_type,
        "created_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "target": client.profile.key,
        "channels": batch_entries,
    }
    (rot_dir / f"{batch_id}.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )

    return {
        "ok": failed_count == 0,
        "action": "applied",
        "dry_run": False,
        "batch_id": batch_id,
        "old_alias": old_alias.strip(),
        "new_alias": new_alias.strip(),
        "channels_updated": updated_count,
        "channels_failed": failed_count,
        "affected_channel_ids": [e["channel_id"] for e in batch_entries],
        "results": results,
        "next_step": (
            f"Run deploy_channels on affected_channel_ids to activate changes. "
            f"To roll back, call apply_certificate_rotation(rollback_batch_id={batch_id!r}, "
            f"dry_run=false)."
        ),
    }

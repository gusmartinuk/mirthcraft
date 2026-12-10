"""Channel revision extraction, local snapshot history, semantic diff, and rollback (MC-143)."""

from __future__ import annotations

import difflib
import hashlib
import json
import re
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from lxml import etree
from pydantic import BaseModel, Field

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.core.channel_compat import assess_channel_readback
from mirthcraft.core.connections import sanitize_endpoint_value
from mirthcraft.core.linter import WorkspaceLinter
from mirthcraft.core.redactor import Redactor
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.core.xml_safe import fromstring_safe, local_name

_DIFF_SECRET_ASSIGN_RE = re.compile(
    r"""(?i)((?:password|passwd|pwd|secret|api_?key|access_?token|auth_?token"""
    r"""|private_?key|passphrase|signing_?key)\s*["']?\s*[:=]\s*["'])([^"'\r\n]{3,})(["'])"""
)
_DIFF_BEARER_RE = re.compile(r"(?i)(Bearer\s+)([A-Za-z0-9._~+/=-]{8,})")


def _scrub_diff_text(text: str, redactor: Redactor | None = None) -> str:
    """Scrub embedded credentials, tokens, and PHI from unified script/JSON diffs."""
    cleaned = sanitize_endpoint_value(text)
    cleaned = _DIFF_SECRET_ASSIGN_RE.sub(r"\1[REDACTED]\3", cleaned)
    cleaned = _DIFF_BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    if redactor is not None:
        cleaned = redactor.redact_text(cleaned)
    return cleaned

_SAFE_ID = re.compile(r"[^a-zA-Z0-9._-]+")


def _safe_id(value: str) -> str:
    return _SAFE_ID.sub("-", value.strip()).strip(".-")

SnapshotSource = Literal["pull", "pre_push", "post_push", "rollback"]


class RevisionSnapshot(BaseModel):
    channel_id: str
    channel_name: str = ""
    revision: int | None = None
    captured_at: str
    source: SnapshotSource
    target: str | None = None
    actor: str | None = None
    comment: str | None = None
    sha256: str
    xml_file: str
    bytes_size: int


class FileDiff(BaseModel):
    path: str
    change: Literal["added", "removed", "changed"]
    added_lines: int = 0
    removed_lines: int = 0
    unified_diff: str = ""


class SemanticRevisionDiff(BaseModel):
    ok: bool = True
    identical: bool
    channel_id: str = ""
    from_label: str
    to_label: str
    from_revision: int | None = None
    to_revision: int | None = None
    files_changed: int = 0
    summary: list[str] = Field(default_factory=list)
    changes: list[FileDiff] = Field(default_factory=list)
    detail: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()


def extract_channel_revision(xml: bytes | str) -> int | None:
    """Return integer ``<revision>`` from a Mirth/OIE ``<channel>`` XML document."""
    raw = xml.encode("utf-8") if isinstance(xml, str) else xml
    try:
        root = fromstring_safe(raw)
    except Exception:  # noqa: BLE001
        return None
    for child in root:
        if local_name(child.tag) == "revision" and child.text:
            text = child.text.strip()
            if text.isdigit():
                return int(text)
    return None


def extract_channel_name(xml: bytes | str) -> str:
    raw = xml.encode("utf-8") if isinstance(xml, str) else xml
    try:
        root = fromstring_safe(raw)
    except Exception:  # noqa: BLE001
        return ""
    for child in root:
        if local_name(child.tag) == "name" and child.text:
            return child.text.strip()
    return ""


def set_channel_revision(xml: bytes | str, revision: int) -> bytes:
    """Patch ``<revision>`` on a ``<channel>`` XML document without altering XStream structure."""
    if revision < 0:
        raise ValueError("revision must be >= 0")
    raw = xml.encode("utf-8") if isinstance(xml, str) else xml
    root = fromstring_safe(raw)
    for child in root:
        if local_name(child.tag) == "revision":
            child.text = str(revision)
            return etree.tostring(root, encoding="utf-8", xml_declaration=True)
    rev_el = etree.SubElement(root, "revision")
    rev_el.text = str(revision)
    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


class RevisionHistoryStore:
    """Immutable local XML revision snapshot store under ``<workspace>/.history/<channel_id>/``."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()
        self.root = self.workspace / ".history"

    def _channel_dir(self, channel_id: str) -> Path:
        clean = _safe_id(channel_id)
        if not clean:
            raise ValueError("channel_id must not be empty")
        return self.root / clean

    def _index_path(self, channel_id: str) -> Path:
        return self._channel_dir(channel_id) / "index.json"

    def list_snapshots(self, channel_id: str) -> list[RevisionSnapshot]:
        idx = self._index_path(channel_id)
        if not idx.is_file():
            return []
        try:
            raw = json.loads(idx.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(raw, list):
            return []
        items: list[RevisionSnapshot] = []
        for entry in raw:
            if isinstance(entry, dict):
                try:
                    items.append(RevisionSnapshot.model_validate(entry))
                except Exception:  # noqa: BLE001
                    continue
        items.sort(key=lambda s: (s.revision if s.revision is not None else -1, s.captured_at))
        return items

    def record_snapshot(
        self,
        channel_id: str,
        xml: bytes | str,
        *,
        channel_name: str = "",
        source: SnapshotSource = "pull",
        target: str | None = None,
        actor: str | None = None,
        comment: str | None = None,
    ) -> RevisionSnapshot:
        raw = xml.encode("utf-8") if isinstance(xml, str) else xml
        digest = hashlib.sha256(raw).hexdigest()
        rev = extract_channel_revision(raw)
        name = channel_name or extract_channel_name(raw)

        existing = self.list_snapshots(channel_id)
        for snap in existing:
            if snap.revision == rev and snap.sha256 == digest:
                return snap

        cdir = self._channel_dir(channel_id)
        cdir.mkdir(parents=True, exist_ok=True)
        rev_tag = f"rev_{rev:04d}" if rev is not None else "rev_none"
        filename = f"{rev_tag}_{digest[:8]}.xml"
        (cdir / filename).write_bytes(raw)

        snap = RevisionSnapshot(
            channel_id=channel_id,
            channel_name=name,
            revision=rev,
            captured_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            source=source,
            target=target,
            actor=actor,
            comment=comment,
            sha256=digest,
            xml_file=filename,
            bytes_size=len(raw),
        )
        existing.append(snap)
        self._index_path(channel_id).write_text(
            json.dumps([s.model_dump() for s in existing], indent=2) + "\n",
            encoding="utf-8",
        )
        return snap

    def load_snapshot_xml(self, channel_id: str, revision: int) -> tuple[RevisionSnapshot, bytes]:
        matches = [s for s in self.list_snapshots(channel_id) if s.revision == revision]
        if not matches:
            raise FileNotFoundError(
                f"No local snapshot for channel_id={channel_id!r} revision={revision}"
            )
        snap = matches[-1]
        raw_name = snap.xml_file
        if not raw_name or "/" in raw_name or "\\" in raw_name or raw_name in {".", ".."}:
            raise PermissionError(f"Invalid snapshot filename in history index: {raw_name!r}")
        cdir = self._channel_dir(channel_id).resolve()
        xml_path = (cdir / raw_name).resolve()
        if not xml_path.is_relative_to(cdir):
            raise PermissionError(f"Snapshot path escapes channel history directory: {raw_name!r}")
        if not xml_path.is_file():
            raise FileNotFoundError(f"Snapshot XML file missing: {xml_path.name}")
        return snap, xml_path.read_bytes()


def _collect_semantic_files(decompiled_dir: Path) -> dict[str, str]:
    """Collect editable JS scripts and normalized connector/metadata JSON for clean diffing."""
    files: dict[str, str] = {}
    for path in sorted(decompiled_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(decompiled_dir).as_posix()
        if rel == ".mirth_base.xml" or rel.startswith("tests/"):
            continue
        if path.suffix == ".js":
            files[rel] = path.read_text(encoding="utf-8", errors="replace")
        elif path.suffix == ".json":
            raw_text = path.read_text(encoding="utf-8", errors="replace")
            try:
                parsed = json.loads(raw_text)
                if rel == "channel.meta.json" and isinstance(parsed, dict):
                    # Ignore volatile revision/slug wrapper noise in channel.meta.json;
                    # revision numbers are reported explicitly in SemanticRevisionDiff.
                    parsed = {k: v for k, v in parsed.items() if k not in {"revision", "slug"}}
                files[rel] = json.dumps(parsed, indent=2, sort_keys=True) + "\n"
            except json.JSONDecodeError:
                files[rel] = raw_text
    return files


def diff_channel_xml_semantic(
    from_xml: bytes | str,
    to_xml: bytes | str,
    *,
    channel_id: str = "",
    from_label: str = "from",
    to_label: str = "to",
    max_diff_chars: int = 12_000,
    redactor: Redactor | None = None,
) -> SemanticRevisionDiff:
    """Decompile two channel XML blobs and return readable unified diffs per JS/JSON file."""
    raw_from = from_xml.encode("utf-8") if isinstance(from_xml, str) else from_xml
    raw_to = to_xml.encode("utf-8") if isinstance(to_xml, str) else to_xml

    engine = XmlEngine()
    with (
        tempfile.TemporaryDirectory(prefix="mirthcraft-rev-a-") as dir_a,
        tempfile.TemporaryDirectory(prefix="mirthcraft-rev-b-") as dir_b,
    ):
        dec_a = engine.decompile_channel(raw_from, Path(dir_a))
        dec_b = engine.decompile_channel(raw_to, Path(dir_b))
        files_a = _collect_semantic_files(dec_a)
        files_b = _collect_semantic_files(dec_b)

    changes: list[FileDiff] = []
    budget = max_diff_chars
    for rel in sorted(set(files_a) | set(files_b)):
        text_a = files_a.get(rel)
        text_b = files_b.get(rel)
        if text_a == text_b:
            continue
        change: Literal["added", "removed", "changed"]
        if text_a is None:
            change = "added"
            lines_a: list[str] = []
            lines_b = (text_b or "").splitlines(keepends=True)
        elif text_b is None:
            change = "removed"
            lines_a = text_a.splitlines(keepends=True)
            lines_b = []
        else:
            change = "changed"
            lines_a = text_a.splitlines(keepends=True)
            lines_b = text_b.splitlines(keepends=True)

        diff_lines = list(
            difflib.unified_diff(
                lines_a,
                lines_b,
                fromfile=f"{from_label}/{rel}",
                tofile=f"{to_label}/{rel}",
                n=3,
            )
        )
        added_lines = sum(
            1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++")
        )
        removed_lines = sum(
            1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---")
        )
        udiff = _scrub_diff_text("".join(diff_lines), redactor=redactor)
        if len(udiff) > budget:
            udiff = udiff[: max(0, budget)] + "\n... [diff truncated]"
        budget = max(0, budget - len(udiff))
        changes.append(
            FileDiff(
                path=rel,
                change=change,
                added_lines=added_lines,
                removed_lines=removed_lines,
                unified_diff=udiff,
            )
        )

    summary = [
        f"{c.path} ({c.change}, +{c.added_lines}/-{c.removed_lines})" for c in changes
    ]
    return SemanticRevisionDiff(
        ok=True,
        identical=len(changes) == 0,
        channel_id=channel_id,
        from_label=from_label,
        to_label=to_label,
        from_revision=extract_channel_revision(raw_from),
        to_revision=extract_channel_revision(raw_to),
        files_changed=len(changes),
        summary=summary,
        changes=changes,
        detail=(
            None if changes else "No semantic script or connector differences between revisions."
        ),
    )


async def compare_live_channels(
    left_client: MirthClient,
    left_channel_id: str,
    right_client: MirthClient,
    right_channel_id: str,
) -> dict[str, Any]:
    """Compare two live channels in RAM (same server or cross-server); zero disk access."""
    left_xml = await left_client.get_channel_xml(left_channel_id)
    right_xml = await right_client.get_channel_xml(right_channel_id)
    left_name = extract_channel_name(left_xml) or left_channel_id[:8]
    right_name = extract_channel_name(right_xml) or right_channel_id[:8]
    diff = diff_channel_xml_semantic(
        left_xml,
        right_xml,
        channel_id=left_channel_id,
        from_label=f"{left_client.profile.key}/{left_name}",
        to_label=f"{right_client.profile.key}/{right_name}",
    )
    return diff.as_dict()


async def list_channel_revisions(
    client: MirthClient | None,
    workspace: Path,
    channel_id: str,
) -> dict[str, Any]:
    """List local captured revisions plus current live server revision (read-only)."""
    store = RevisionHistoryStore(workspace)
    snaps = store.list_snapshots(channel_id)
    live_revision: int | None = None
    live_name: str | None = None
    if client is not None:
        try:
            remote_xml = await client.get_channel_xml(channel_id)
            live_revision = extract_channel_revision(remote_xml)
            live_name = extract_channel_name(remote_xml) or None
            # Opportunistically snapshot live revision if unseen so diffs always have a baseline.
            store.record_snapshot(
                channel_id,
                remote_xml,
                channel_name=live_name or "",
                source="pull",
                target=client.profile.key,
            )
            snaps = store.list_snapshots(channel_id)
        except MirthApiError:
            pass
    note: str | None = None
    if len(snaps) <= 1:
        note = (
            "Only 1 snapshot is currently captured. Open-source Mirth Connect and standard OIE "
            "do not retain prior channel XML revisions on the server without the commercial "
            "History extension; MirthCraft automatically snapshots every revision on "
            "pull_channels and push_channel. Do not search the local filesystem for older XMLs. "
            "To compare two live channels (same or different servers), call compare_channels."
        )
    return {
        "ok": True,
        "channel_id": channel_id,
        "channel_name": live_name or (snaps[-1].channel_name if snaps else ""),
        "live_revision": live_revision,
        "snapshot_count": len(snaps),
        "revisions": [s.model_dump() for s in snaps],
        "note": note,
    }


async def diff_channel_revisions(
    client: MirthClient | None,
    workspace: Path,
    channel_id: str,
    from_revision: int,
    to_revision: int | None = None,
) -> dict[str, Any]:
    """Return readable semantic JS/JSON diff between two revisions (or from_revision vs live)."""
    store = RevisionHistoryStore(workspace)
    try:
        snap_from, xml_from = store.load_snapshot_xml(channel_id, from_revision)
    except (FileNotFoundError, PermissionError) as exc:
        return {
            "ok": False,
            "identical": False,
            "channel_id": channel_id,
            "from_label": f"rev-{from_revision}",
            "to_label": f"rev-{to_revision}" if to_revision is not None else "live",
            "detail": str(exc),
        }

    if to_revision is not None:
        try:
            snap_to, xml_to = store.load_snapshot_xml(channel_id, to_revision)
        except (FileNotFoundError, PermissionError) as exc:
            return {
                "ok": False,
                "identical": False,
                "channel_id": channel_id,
                "from_label": f"rev-{from_revision}",
                "to_label": f"rev-{to_revision}",
                "detail": str(exc),
            }
        to_label = f"rev-{snap_to.revision}"
    else:
        if client is None:
            return {
                "ok": False,
                "identical": False,
                "channel_id": channel_id,
                "from_label": f"rev-{from_revision}",
                "to_label": "live",
                "detail": "Specify to_revision when running offline without a live Mirth client.",
            }
        try:
            xml_to_str = await client.get_channel_xml(channel_id)
        except MirthApiError as exc:
            return {
                "ok": False,
                "identical": False,
                "channel_id": channel_id,
                "from_label": f"rev-{from_revision}",
                "to_label": "live",
                "detail": f"Failed to fetch live channel XML: HTTP {exc.status_code}",
            }
        xml_to = xml_to_str.encode("utf-8")
        live_rev = extract_channel_revision(xml_to)
        to_label = f"live-rev-{live_rev}" if live_rev is not None else "live"

    result = diff_channel_xml_semantic(
        xml_from,
        xml_to,
        channel_id=channel_id,
        from_label=f"rev-{snap_from.revision}",
        to_label=to_label,
    )
    return result.as_dict()


async def rollback_channel_revision(
    client: MirthClient,
    workspace: Path,
    channel_id: str,
    to_revision: int,
    *,
    dry_run: bool = True,
    standards_path: Path | None = None,
) -> dict[str, Any]:
    """Restore a previously captured channel revision on DEV (lint-gated, bumps revision)."""
    store = RevisionHistoryStore(workspace)
    try:
        target_snap, target_xml = store.load_snapshot_xml(channel_id, to_revision)
    except (FileNotFoundError, PermissionError) as exc:
        return {
            "ok": False,
            "action": "error",
            "dry_run": dry_run,
            "channel_id": channel_id,
            "to_revision": to_revision,
            "detail": str(exc),
        }

    lint_dict: dict[str, Any] | None = None
    if standards_path is not None and standards_path.is_file():
        with tempfile.TemporaryDirectory(prefix="mirthcraft-rb-lint-") as tmp_lint:
            XmlEngine().decompile_channel(target_xml, Path(tmp_lint))
            report = WorkspaceLinter.from_yaml(standards_path).lint_workspace(Path(tmp_lint))
            lint_dict = report.as_dict()
            if not report.ok:
                return {
                    "ok": False,
                    "action": "blocked",
                    "dry_run": dry_run,
                    "channel_id": channel_id,
                    "to_revision": to_revision,
                    "lint": lint_dict,
                    "detail": "Rollback blocked by WorkspaceLinter coding standards.",
                }

    try:
        current_xml_str = await client.get_channel_xml(channel_id)
    except MirthApiError as exc:
        return {
            "ok": False,
            "action": "error",
            "dry_run": dry_run,
            "channel_id": channel_id,
            "to_revision": to_revision,
            "detail": f"Failed to fetch current channel XML: HTTP {exc.status_code}",
        }

    current_rev = extract_channel_revision(current_xml_str)
    diff = diff_channel_xml_semantic(
        current_xml_str,
        target_xml,
        channel_id=channel_id,
        from_label=f"live-rev-{current_rev}" if current_rev is not None else "live",
        to_label=f"rev-{target_snap.revision}",
    )

    if dry_run:
        return {
            "ok": True,
            "action": "dry_run",
            "dry_run": True,
            "channel_id": channel_id,
            "target": client.profile.key,
            "previous_revision": current_rev,
            "rollback_to_revision": to_revision,
            "diff": diff.as_dict(),
            "detail": "Dry-run only. Pass dry_run=false to apply rollback and bump revision.",
        }

    # Preserve pre-rollback server state in local history.
    store.record_snapshot(
        channel_id,
        current_xml_str,
        source="pre_push",
        target=client.profile.key,
        comment=f"pre-rollback before restoring rev-{to_revision}",
    )

    payload = (
        set_channel_revision(target_xml, current_rev)
        if current_rev is not None
        else target_xml
    )
    try:
        accepted = await client.update_channel(channel_id, payload, override=False)
    except (MirthApiError, PermissionError) as exc:
        return {
            "ok": False,
            "action": "error",
            "dry_run": False,
            "channel_id": channel_id,
            "previous_revision": current_rev,
            "rollback_to_revision": to_revision,
            "detail": str(exc),
        }

    if not accepted:
        return {
            "ok": False,
            "action": "rejected",
            "dry_run": False,
            "channel_id": channel_id,
            "previous_revision": current_rev,
            "rollback_to_revision": to_revision,
            "detail": "Server rejected rollback update.",
        }

    remote_after = await client.get_channel_xml(channel_id)
    assessment = assess_channel_readback(remote_after)
    if not assessment.ok:
        return {
            "ok": False,
            "action": "rejected",
            "dry_run": False,
            "channel_id": channel_id,
            "previous_revision": current_rev,
            "rollback_to_revision": to_revision,
            "detail": f"Rollback read-back invalid: {assessment.detail}",
        }

    new_rev = extract_channel_revision(remote_after)
    store.record_snapshot(
        channel_id,
        remote_after,
        source="rollback",
        target=client.profile.key,
        comment=f"rolled back to rev-{to_revision}",
    )
    # Refresh local workspace decompile so local scripts match the rolled-back channel.
    XmlEngine().decompile_channel(remote_after, workspace.resolve())
    return {
        "ok": True,
        "action": "rolled_back",
        "dry_run": False,
        "channel_id": channel_id,
        "target": client.profile.key,
        "previous_revision": current_rev,
        "rollback_to_revision": to_revision,
        "new_revision": new_rev,
        "diff": diff.as_dict(),
    }

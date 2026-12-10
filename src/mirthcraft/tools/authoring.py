"""Phase 2 authoring helpers: compile + lint gate + push (with dry-run)."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any, Literal

from lxml import etree
from pydantic import BaseModel, Field

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.core.channel_compat import (
    assess_channel_readback,
    channel_xml_version,
    count_destination_connectors,
    find_legacy_bad_fqcns,
    server_version_from_about,
    template_newer_than_server,
)
from mirthcraft.core.global_scripts import SLUG_TO_SCRIPT_KEY, patch_global_scripts_map
from mirthcraft.core.linter import LintReport, WorkspaceLinter
from mirthcraft.core.paths import ensure_under
from mirthcraft.core.revisions import RevisionHistoryStore, extract_channel_revision
from mirthcraft.core.xml_engine import XmlEngine, collect_editable_scripts, slugify
from mirthcraft.core.xml_safe import fromstring_safe, local_name

_REJECTED_HINT = (
    "Update in place (same channel id) after fixing the conflict; "
    "use --override only after inspecting remote diffs. "
    "Avoid DELETE then recreate with the same id (Administrator _getSummary "
    "can keep a stale revision until a full Admin restart)."
)


class PushResult(BaseModel):
    ok: bool
    action: Literal[
        "dry_run", "updated", "created", "blocked", "error", "prepared", "rejected"
    ]
    dry_run: bool = True
    target: str | None = None
    channel_id: str | None = None
    channel_name: str | None = None
    template_id: str | None = None
    path: str | None = None
    compiled_bytes: int = 0
    override: bool = False
    lint: LintReport | None = None
    detail: str | None = None
    server_accepted: bool | None = None
    readback_ok: bool | None = None
    previous_revision: int | None = None
    new_revision: int | None = None
    base_synced: bool = False
    snapshot_recorded: bool = False
    next_step: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()


class ScriptDiff(BaseModel):
    path: str
    change: Literal["added", "removed", "changed"]


class DiffResult(BaseModel):
    ok: bool
    identical: bool
    compared_to: Literal["server", "base"]
    channel_id: str | None = None
    channel_name: str | None = None
    path: str | None = None
    target: str | None = None
    compiled_bytes: int = 0
    remote_bytes: int | None = None
    script_changes: list[ScriptDiff] = Field(default_factory=list)
    detail: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()


class PushChannelRequest(BaseModel):
    channel_dir: str | None = None
    channel_id: str | None = None
    dry_run: bool = True
    override: bool = False


class PushCodeTemplateRequest(BaseModel):
    library_slug: str
    template_slug: str | None = None
    dry_run: bool = True
    override: bool = False


class PushGlobalScriptsRequest(BaseModel):
    dry_run: bool = True


def resolve_channel_dir(
    workspace: Path,
    *,
    channel_dir: str | None = None,
    channel_id: str | None = None,
) -> Path:
    workspace = workspace.resolve()
    if channel_dir:
        raw = Path(channel_dir)
        candidates: list[Path] = []
        if raw.is_absolute():
            candidates.append(raw)
        else:
            candidates.extend(
                [
                    workspace / channel_dir,
                    workspace / "channels" / channel_dir,
                ]
            )
        for candidate in candidates:
            try:
                path = ensure_under(candidate, workspace, label="channel_dir")
            except PermissionError:
                continue
            if path.is_dir():
                return path
        raise FileNotFoundError(f"Channel directory not found under workspace: {channel_dir}")

    if not channel_id:
        raise ValueError("Provide channel_dir or channel_id")

    channels_root = workspace / "channels"
    if not channels_root.is_dir():
        raise FileNotFoundError(f"No channels under {channels_root}")

    needle = channel_id.lower()
    matches: list[Path] = []
    for entry in channels_root.iterdir():
        if not entry.is_dir():
            continue
        meta_path = entry / "channel.meta.json"
        if meta_path.is_file():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if str(meta.get("id", "")).lower() == needle:
                matches.append(entry)
                continue
        if entry.name.lower().endswith(f"-{slugify(channel_id)[:8]}"):
            matches.append(entry)
    if not matches:
        raise FileNotFoundError(f"No local channel directory for id={channel_id!r}")
    if len(matches) > 1:
        names = ", ".join(p.name for p in matches)
        raise ValueError(f"Ambiguous channel_id={channel_id!r}: {names}")
    return ensure_under(matches[0], workspace, label="channel_dir")


def channel_identity(channel_dir: Path, compiled: bytes) -> tuple[str, str]:
    meta_path = channel_dir / "channel.meta.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        cid = str(meta.get("id") or "")
        name = str(meta.get("name") or "")
        if cid:
            return cid, name
    root = fromstring_safe(compiled)
    channel = root if local_name(root.tag) == "channel" else root.find(".//channel")
    if channel is None:
        raise ValueError("Compiled XML missing <channel>")
    cid = ""
    name = ""
    for child in channel:
        tag = local_name(child.tag)
        if tag == "id" and child.text:
            cid = child.text.strip()
        elif tag == "name" and child.text:
            name = child.text.strip()
    if not cid:
        raise ValueError("Channel id missing from meta and compiled XML")
    return cid, name


def prepare_channel_push(
    workspace: Path,
    *,
    standards_path: Path,
    channel_dir: str | None = None,
    channel_id: str | None = None,
    dry_run: bool = True,
    override: bool = False,
    target: str | None = None,
) -> tuple[PushResult, bytes | None]:
    """Lint + compile a channel. Returns (result, compiled_xml_or_none)."""
    path = resolve_channel_dir(workspace, channel_dir=channel_dir, channel_id=channel_id)
    linter = WorkspaceLinter.from_yaml(standards_path)
    lint = linter.lint_channel_dir(path, workspace=workspace)
    if not lint.ok:
        return (
            PushResult(
                ok=False,
                action="blocked",
                dry_run=dry_run,
                path=str(path),
                lint=lint,
                detail="Lint errors must be fixed before push",
                override=override,
                target=target,
            ),
            None,
        )

    compiled = XmlEngine().compile_channel(path)
    cid, name = channel_identity(path, compiled)
    structural = _structural_push_blockers(compiled)
    if structural is not None:
        return (
            PushResult(
                ok=False,
                action="blocked",
                dry_run=dry_run,
                target=target,
                channel_id=cid,
                channel_name=name,
                path=str(path),
                compiled_bytes=len(compiled),
                override=override,
                lint=lint,
                detail=structural,
                next_step=(
                    "Add at least one enabled destination (for source-only processing, "
                    "use a no-op JavaScript Writer with `return;`). Do not leave "
                    "<destinationConnectors/> empty on Mirth 4.5.2."
                ),
            ),
            None,
        )
    if dry_run:
        return (
            PushResult(
                ok=True,
                action="dry_run",
                dry_run=True,
                target=target,
                channel_id=cid,
                channel_name=name,
                path=str(path),
                compiled_bytes=len(compiled),
                override=override,
                lint=lint,
                detail="Dry-run only; server not modified",
            ),
            compiled,
        )
    return (
        PushResult(
            ok=True,
            action="prepared",
            dry_run=False,
            target=target,
            channel_id=cid,
            channel_name=name,
            path=str(path),
            compiled_bytes=len(compiled),
            override=override,
            lint=lint,
        ),
        compiled,
    )


def _structural_push_blockers(compiled: bytes) -> str | None:
    """Preflight structural refusals before Mirth accepts an invalid channel."""
    problems: list[str] = []
    dest_count = count_destination_connectors(compiled)
    if dest_count < 1:
        problems.append(
            "compiled channel has zero destinations "
            f"(found {dest_count} under <destinationConnectors>)"
        )
    bad = find_legacy_bad_fqcns(compiled)
    if bad:
        problems.append(
            "compiled channel contains known-invalid XStream class names: "
            + ", ".join(bad)
            + "; use com.mirth.connect.plugins.javascriptstep.JavaScriptStep "
            "(and plugins.javascriptrule.JavaScriptRule for filters)"
        )
    return "; ".join(problems) if problems else None


async def push_channel(
    client: MirthClient,
    workspace: Path,
    *,
    standards_path: Path,
    channel_dir: str | None = None,
    channel_id: str | None = None,
    dry_run: bool = True,
    override: bool = False,
) -> PushResult:
    prepared, compiled = prepare_channel_push(
        workspace,
        standards_path=standards_path,
        channel_dir=channel_dir,
        channel_id=channel_id,
        dry_run=dry_run,
        override=override,
        target=client.profile.key,
    )
    if dry_run or not prepared.ok or compiled is None:
        return prepared

    cid = prepared.channel_id or ""
    name = prepared.channel_name
    path = prepared.path

    version_block = await _version_mismatch_block(client, compiled)
    if version_block is not None:
        return PushResult(
            ok=False,
            action="blocked",
            dry_run=False,
            target=client.profile.key,
            channel_id=cid,
            channel_name=name,
            path=path,
            compiled_bytes=len(compiled),
            override=override,
            lint=prepared.lint,
            detail=version_block,
            next_step=(
                "Scaffold from a server-pulled .mirth_base.xml on this target, "
                "or use a fixture whose channel version is <= the server version "
                "(bundled sample_channel.xml is Mirth 4.5.2-shaped)."
            ),
        )

    exists = False
    remote_before_xml: str | None = None
    previous_revision: int | None = None
    try:
        remote_before_xml = await client.get_channel_xml(cid)
        exists = True
        previous_revision = extract_channel_revision(remote_before_xml)
    except MirthApiError as exc:
        if exc.status_code != 404:
            return PushResult(
                ok=False,
                action="error",
                dry_run=False,
                target=client.profile.key,
                channel_id=cid,
                channel_name=name,
                path=path,
                compiled_bytes=len(compiled),
                override=override,
                lint=prepared.lint,
                detail=str(exc),
            )

    local_revision = extract_channel_revision(compiled)
    if (
        exists
        and not override
        and local_revision is not None
        and previous_revision is not None
        and previous_revision != local_revision
    ):
        return PushResult(
            ok=False,
            action="rejected",
            dry_run=False,
            target=client.profile.key,
            channel_id=cid,
            channel_name=name,
            path=path,
            compiled_bytes=len(compiled),
            override=override,
            lint=prepared.lint,
            previous_revision=previous_revision,
            detail=(
                f"Optimistic revision lock: local base is revision {local_revision}, "
                f"but server is at revision {previous_revision} "
                "(modified externally or by another agent)."
            ),
            next_step=(
                "Run diff_channel or pull_channels to inspect/merge server changes, "
                "or retry with override=True if you intentionally want to overwrite."
            ),
        )

    history = RevisionHistoryStore(workspace)
    if remote_before_xml is not None:
        history.record_snapshot(
            cid,
            remote_before_xml,
            channel_name=name or "",
            source="pre_push",
            target=client.profile.key,
        )

    try:
        if exists:
            accepted = await client.update_channel(cid, compiled, override=override)
            intended: Literal["updated", "created"] = "updated"
        else:
            accepted = await client.create_channel(compiled)
            intended = "created"
    except MirthApiError as exc:
        detail = f"MirthApiError status={exc.status_code}: {exc}"
        conflict = _looks_like_revision_conflict(exc)
        return PushResult(
            ok=False,
            action="rejected" if conflict else "error",
            dry_run=False,
            target=client.profile.key,
            channel_id=cid,
            channel_name=name,
            path=path,
            compiled_bytes=len(compiled),
            override=override,
            lint=prepared.lint,
            detail=("revision conflict: " + detail) if conflict else detail,
            next_step=_REJECTED_HINT if conflict else None,
        )
    except PermissionError as exc:
        return PushResult(
            ok=False,
            action="error",
            dry_run=False,
            target=client.profile.key,
            channel_id=cid,
            channel_name=name,
            path=path,
            compiled_bytes=len(compiled),
            override=override,
            lint=prepared.lint,
            detail=str(exc),
        )

    if not accepted:
        return PushResult(
            ok=False,
            action="rejected",
            dry_run=False,
            target=client.profile.key,
            channel_id=cid,
            channel_name=name,
            path=path,
            compiled_bytes=len(compiled),
            override=override,
            lint=prepared.lint,
            server_accepted=False,
            detail=(
                "Server returned false for channel "
                f"{'update' if exists else 'create'} (often a revision conflict)."
            ),
            next_step=_REJECTED_HINT,
        )

    readback_ok: bool | None = None
    readback_detail: str | None = None
    remote_xml: str | None = None
    new_revision: int | None = None
    try:
        remote_xml = await client.get_channel_xml(cid)
        assessment = assess_channel_readback(remote_xml)
        readback_ok = assessment.ok
        readback_detail = assessment.detail
        new_revision = extract_channel_revision(remote_xml)
    except MirthApiError as exc:
        readback_ok = False
        readback_detail = f"post-push read-back failed: {exc}"

    if readback_ok is False:
        return PushResult(
            ok=False,
            action="rejected",
            dry_run=False,
            target=client.profile.key,
            channel_id=cid,
            channel_name=name,
            path=path,
            compiled_bytes=len(compiled),
            override=override,
            lint=prepared.lint,
            server_accepted=True,
            readback_ok=False,
            previous_revision=previous_revision,
            detail=(
                "Server accepted the write, but read-back channel looks invalid: "
                f"{readback_detail}"
            ),
            next_step=(
                "Do not treat this as a successful push. Pull or scaffold from a "
                "target-compatible base, fix FQCNs/version/destinations, then update "
                "in place."
            ),
        )

    base_synced = False
    snapshot_recorded = False
    if remote_xml is not None:
        if path is not None:
            ch_dir = Path(path)
            (ch_dir / ".mirth_base.xml").write_text(remote_xml, encoding="utf-8")
            meta_path = ch_dir / "channel.meta.json"
            if meta_path.is_file() and new_revision is not None:
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    if isinstance(meta, dict):
                        meta["revision"] = str(new_revision)
                        meta_path.write_text(
                            json.dumps(meta, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8",
                        )
                except (OSError, json.JSONDecodeError):
                    pass
            base_synced = True
        history.record_snapshot(
            cid,
            remote_xml,
            channel_name=name or "",
            source="post_push",
            target=client.profile.key,
        )
        snapshot_recorded = True

    return PushResult(
        ok=True,
        action=intended,
        dry_run=False,
        target=client.profile.key,
        channel_id=cid,
        channel_name=name,
        path=path,
        compiled_bytes=len(compiled),
        override=override,
        lint=prepared.lint,
        server_accepted=True,
        readback_ok=readback_ok,
        previous_revision=previous_revision,
        new_revision=new_revision,
        base_synced=base_synced,
        snapshot_recorded=snapshot_recorded,
    )


async def _version_mismatch_block(client: MirthClient, compiled: bytes) -> str | None:
    try:
        about = await client.get_server_about()
    except MirthApiError:
        return None
    server_ver = server_version_from_about(about if isinstance(about, dict) else None)
    channel_ver = channel_xml_version(compiled)
    if template_newer_than_server(channel_version=channel_ver, server_version=server_ver):
        return (
            f"channel XML version {channel_ver!r} is newer than server "
            f"{server_ver!r}; refusing apply to avoid an invalid fallback channel"
        )
    return None


def _looks_like_revision_conflict(exc: MirthApiError) -> bool:
    blob = f"{exc} {exc.body or ''}".lower()
    return "revision" in blob and ("conflict" in blob or "mismatch" in blob or "overrid" in blob)


def _script_changes(local: dict[str, str], remote: dict[str, str]) -> list[ScriptDiff]:
    changes: list[ScriptDiff] = []
    for key in sorted(set(local) | set(remote)):
        if key not in remote:
            changes.append(ScriptDiff(path=key, change="added"))
        elif key not in local:
            changes.append(ScriptDiff(path=key, change="removed"))
        elif local[key] != remote[key]:
            changes.append(ScriptDiff(path=key, change="changed"))
    return changes


async def diff_channel(
    client: MirthClient | None,
    workspace: Path,
    *,
    channel_dir: str | None = None,
    channel_id: str | None = None,
    against_server: bool = True,
) -> DiffResult:
    """Compare local compiled editable scripts to server (or to pulled base)."""
    path = resolve_channel_dir(workspace, channel_dir=channel_dir, channel_id=channel_id)
    engine = XmlEngine()
    compiled = engine.compile_channel(path)
    cid, name = channel_identity(path, compiled)
    local_scripts = collect_editable_scripts(path)

    if against_server:
        if client is None:
            return DiffResult(
                ok=False,
                identical=False,
                compared_to="server",
                channel_id=cid,
                channel_name=name,
                path=str(path),
                compiled_bytes=len(compiled),
                detail="MirthClient required for against_server=true",
            )
        try:
            remote_xml = await client.get_channel_xml(cid)
        except MirthApiError as exc:
            return DiffResult(
                ok=False,
                identical=False,
                compared_to="server",
                channel_id=cid,
                channel_name=name,
                path=str(path),
                target=client.profile.key,
                compiled_bytes=len(compiled),
                detail=f"MirthApiError status={exc.status_code}: {exc}",
            )
        with tempfile.TemporaryDirectory(prefix="mirthcraft-diff-") as tmp:
            remote_dir = engine.decompile_channel(remote_xml, Path(tmp))
            remote_scripts = collect_editable_scripts(remote_dir)
        changes = _script_changes(local_scripts, remote_scripts)
        return DiffResult(
            ok=True,
            identical=len(changes) == 0,
            compared_to="server",
            channel_id=cid,
            channel_name=name,
            path=str(path),
            target=client.profile.key,
            compiled_bytes=len(compiled),
            remote_bytes=len(remote_xml.encode("utf-8")),
            script_changes=changes,
            detail=None if changes else "No editable script differences vs server",
        )

    base_path = path / ".mirth_base.xml"
    with tempfile.TemporaryDirectory(prefix="mirthcraft-diff-base-") as tmp:
        base_dir = engine.decompile_channel(base_path.read_bytes(), Path(tmp))
        base_scripts = collect_editable_scripts(base_dir)
    # Compare current workspace scripts to a fresh decompile of the stored base.
    changes = _script_changes(local_scripts, base_scripts)
    return DiffResult(
        ok=True,
        identical=len(changes) == 0,
        compared_to="base",
        channel_id=cid,
        channel_name=name,
        path=str(path),
        compiled_bytes=len(compiled),
        remote_bytes=base_path.stat().st_size,
        script_changes=changes,
        detail=None if changes else "No editable script differences vs .mirth_base.xml",
    )


def _find_code_template(root: etree._Element, template_id: str | None) -> etree._Element:
    if local_name(root.tag) == "codeTemplate":
        if template_id is None:
            return root
        for child in root:
            if local_name(child.tag) == "id" and (child.text or "").strip() == template_id:
                return root
        if template_id is None:
            return root
        raise ValueError(f"codeTemplate id {template_id!r} not found in document root")

    matches: list[etree._Element] = []
    for elem in root.iter():
        if local_name(elem.tag) != "codeTemplate":
            continue
        if template_id is None:
            matches.append(elem)
            continue
        for child in elem:
            if local_name(child.tag) == "id" and (child.text or "").strip() == template_id:
                return elem
    if template_id is None and matches:
        return matches[0]
    raise ValueError(
        f"codeTemplate id={template_id!r} not found in .mirth_base.xml"
        if template_id
        else "codeTemplate root not found in .mirth_base.xml"
    )


def _patch_template_code(
    xml_bytes: bytes, js_text: str, *, template_id: str | None = None
) -> bytes:
    root = fromstring_safe(xml_bytes)
    template = _find_code_template(root, template_id)
    code_node: etree._Element | None = None
    # Prefer direct child <code>/<script>, then nested properties/.../code
    for child in template:
        if local_name(child.tag) in {"code", "script"}:
            code_node = child
            break
    if code_node is None:
        for elem in template.iter():
            if local_name(elem.tag) != "properties":
                continue
            for child in elem.iter():
                if local_name(child.tag) == "code":
                    code_node = child
                    break
            if code_node is not None:
                break
    if code_node is None:
        raise ValueError("No <code> node found to patch in code template XML")
    code_node.text = js_text
    # PUT /api/codeTemplates/{id} expects a single <codeTemplate> root, not a library.
    return etree.tostring(template, encoding="utf-8", xml_declaration=True)


def resolve_library_dir(workspace: Path, library_slug: str) -> Path:
    workspace = workspace.resolve()
    raw = Path(library_slug)
    candidates: list[Path] = []
    if raw.is_absolute():
        candidates.append(raw)
    else:
        candidates.extend(
            [
                workspace / "code_templates" / library_slug,
                workspace / library_slug,
            ]
        )
    for candidate in candidates:
        try:
            path = ensure_under(candidate, workspace, label="library_slug")
        except PermissionError:
            continue
        if path.is_dir():
            return path
    raise FileNotFoundError(f"Code template library not found under workspace: {library_slug}")


async def push_code_template(
    client: MirthClient,
    workspace: Path,
    *,
    standards_path: Path,
    library_slug: str,
    template_slug: str | None = None,
    dry_run: bool = True,
    override: bool = False,
) -> PushResult:
    lib_dir = resolve_library_dir(workspace, library_slug)
    linter = WorkspaceLinter.from_yaml(standards_path)
    findings = []
    files_scanned = 0
    for js_file in sorted(lib_dir.rglob("*.js")):
        files_scanned += 1
        try:
            rel = str(js_file.resolve().relative_to(workspace.resolve()))
        except ValueError:
            rel = str(js_file)
        findings.extend(linter.lint_text(js_file.read_text(encoding="utf-8"), path=rel))
    lint = LintReport(
        ok=not any(f.severity == "error" for f in findings),
        findings=findings,
        files_scanned=files_scanned,
    )
    if not lint.ok:
        return PushResult(
            ok=False,
            action="blocked",
            dry_run=dry_run,
            path=str(lib_dir),
            lint=lint,
            detail="Lint errors must be fixed before push",
            override=override,
            target=client.profile.key,
        )

    base_path = lib_dir / ".mirth_base.xml"
    if not base_path.is_file():
        raise FileNotFoundError(f"Missing {base_path}")

    meta: dict[str, Any] = {}
    meta_path = lib_dir / "library.meta.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))

    templates_meta = list(meta.get("templates") or [])
    if len(templates_meta) > 1 and not template_slug:
        raise ValueError(
            "library has multiple code templates; pass template_slug to select one"
        )

    if template_slug is None and templates_meta:
        template_slug = str(
            templates_meta[0].get("slug")
            or slugify(str(templates_meta[0].get("name") or ""))
        )

    if template_slug:
        js_path = lib_dir / f"{template_slug}.js"
        if not js_path.is_file():
            # Legacy single-file layout
            alt = lib_dir / "template.js"
            if alt.is_file() and len(templates_meta) <= 1:
                js_path = alt
            else:
                raise FileNotFoundError(f"Missing template script: {js_path}")
        template_id = None
        for item in templates_meta:
            if str(item.get("slug") or "") == template_slug or slugify(
                str(item.get("name") or "")
            ) == template_slug:
                template_id = str(item.get("id") or "") or None
                break
        if not template_id:
            # Fall back: base XML is a single template
            root = fromstring_safe(base_path.read_bytes())
            node = _find_code_template(root, None)
            for child in node:
                if local_name(child.tag) == "id" and child.text:
                    template_id = child.text.strip()
                    break
        if not template_id:
            raise ValueError(
                f"Cannot resolve template id for slug={template_slug!r}; "
                "set library.meta.json templates[].id"
            )
        compiled = _patch_template_code(
            base_path.read_bytes(),
            js_path.read_text(encoding="utf-8"),
            template_id=template_id,
        )
        return await _finish_template_push(
            client,
            template_id=template_id,
            compiled=compiled,
            path=lib_dir,
            dry_run=dry_run,
            override=override,
            lint=lint,
        )

    # No meta templates: require a single <codeTemplate> in the base XML.
    root = fromstring_safe(base_path.read_bytes())
    node = _find_code_template(root, None)
    template_id = ""
    for child in node:
        if local_name(child.tag) == "id" and child.text:
            template_id = child.text.strip()
            break
    if not template_id:
        raise ValueError("code template id missing from .mirth_base.xml / library.meta.json")
    js_path = lib_dir / "template.js"
    if js_path.is_file():
        compiled = _patch_template_code(
            base_path.read_bytes(),
            js_path.read_text(encoding="utf-8"),
            template_id=template_id,
        )
    else:
        # Always emit a single <codeTemplate> root for PUT /api/codeTemplates/{id}.
        compiled = etree.tostring(node, encoding="utf-8", xml_declaration=True)
    return await _finish_template_push(
        client,
        template_id=template_id,
        compiled=compiled,
        path=lib_dir,
        dry_run=dry_run,
        override=override,
        lint=lint,
    )


async def push_global_scripts(
    client: MirthClient | None,
    workspace: Path,
    *,
    standards_path: Path,
    dry_run: bool = True,
    target: str | None = None,
) -> PushResult:
    """Lint + patch ``workspace/global_scripts/`` and PUT ``/api/server/globalScripts``.

    Dry-run may omit ``client`` (offline). Apply requires a DEV ``MirthClient``.
    """
    root = ensure_under(workspace / "global_scripts", workspace, label="global_scripts")
    if not root.is_dir():
        raise FileNotFoundError(f"Missing global_scripts workspace dir: {root}")

    active_target = target or (client.profile.key if client is not None else None)
    linter = WorkspaceLinter.from_yaml(standards_path)
    findings = []
    files_scanned = 0
    scripts_by_slug: dict[str, str] = {}
    for js_file in sorted(root.glob("*.js")):
        files_scanned += 1
        try:
            rel = str(js_file.resolve().relative_to(workspace.resolve()))
        except ValueError:
            rel = str(js_file)
        body = js_file.read_text(encoding="utf-8")
        findings.extend(linter.lint_text(body, path=rel))
        scripts_by_slug[js_file.stem] = body

    lint = LintReport(
        ok=not any(f.severity == "error" for f in findings) and files_scanned > 0,
        findings=findings,
        files_scanned=files_scanned,
    )
    if files_scanned == 0:
        return PushResult(
            ok=False,
            action="blocked",
            dry_run=dry_run,
            path=str(root),
            lint=lint,
            detail="No *.js scripts under global_scripts/; pull first",
            target=active_target,
        )
    if not lint.ok:
        return PushResult(
            ok=False,
            action="blocked",
            dry_run=dry_run,
            path=str(root),
            lint=lint,
            detail="Lint errors must be fixed before push",
            target=active_target,
        )

    base_path = root / ".mirth_base.xml"
    if not base_path.is_file():
        raise FileNotFoundError(f"Missing {base_path}")

    # Only patch keys that exist in the base map (ignore unknown slugs).
    known = {slug: body for slug, body in scripts_by_slug.items() if slug in SLUG_TO_SCRIPT_KEY}
    if not known:
        return PushResult(
            ok=False,
            action="blocked",
            dry_run=dry_run,
            path=str(root),
            lint=lint,
            detail=(
                "No recognized global script files "
                "(expected deploy.js / undeploy.js / preprocessor.js / postprocessor.js)"
            ),
            target=active_target,
        )
    compiled = patch_global_scripts_map(base_path.read_bytes(), known)

    if dry_run:
        return PushResult(
            ok=True,
            action="dry_run",
            dry_run=True,
            target=active_target,
            path=str(root),
            compiled_bytes=len(compiled),
            lint=lint,
            detail="Dry-run only; server not modified",
        )

    if client is None:
        return PushResult(
            ok=False,
            action="error",
            dry_run=False,
            target=active_target,
            path=str(root),
            compiled_bytes=len(compiled),
            lint=lint,
            detail="MirthClient required when dry_run=false",
        )

    try:
        accepted = await client.update_global_scripts(compiled)
    except (MirthApiError, PermissionError) as exc:
        detail = (
            f"MirthApiError status={exc.status_code}: {exc}"
            if isinstance(exc, MirthApiError)
            else str(exc)
        )
        return PushResult(
            ok=False,
            action="error",
            dry_run=False,
            target=client.profile.key,
            path=str(root),
            compiled_bytes=len(compiled),
            lint=lint,
            detail=detail,
        )
    return PushResult(
        ok=bool(accepted),
        action="updated",
        dry_run=False,
        target=client.profile.key,
        path=str(root),
        compiled_bytes=len(compiled),
        lint=lint,
        server_accepted=accepted,
        detail=None if accepted else "Server rejected globalScripts update",
    )


async def _finish_template_push(
    client: MirthClient,
    *,
    template_id: str,
    compiled: bytes,
    path: Path,
    dry_run: bool,
    override: bool,
    lint: LintReport,
) -> PushResult:
    if dry_run:
        return PushResult(
            ok=True,
            action="dry_run",
            dry_run=True,
            target=client.profile.key,
            template_id=template_id,
            path=str(path),
            compiled_bytes=len(compiled),
            override=override,
            lint=lint,
            detail="Dry-run only; server not modified",
        )
    try:
        accepted = await client.update_code_template(
            template_id, compiled, override=override
        )
    except (MirthApiError, PermissionError) as exc:
        detail = (
            f"MirthApiError status={exc.status_code}: {exc}"
            if isinstance(exc, MirthApiError)
            else str(exc)
        )
        return PushResult(
            ok=False,
            action="error",
            dry_run=False,
            target=client.profile.key,
            template_id=template_id,
            path=str(path),
            compiled_bytes=len(compiled),
            override=override,
            lint=lint,
            detail=detail,
        )
    return PushResult(
        ok=bool(accepted),
        action="updated",
        dry_run=False,
        target=client.profile.key,
        template_id=template_id,
        path=str(path),
        compiled_bytes=len(compiled),
        override=override,
        lint=lint,
        server_accepted=accepted,
    )

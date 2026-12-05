"""Offline PROD release comparison (no second live Mirth session)."""

from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from mirthcraft.core.xml_engine import XmlEngine, collect_editable_scripts
from mirthcraft.tools.authoring import ScriptDiff, _script_changes, channel_identity


class ChannelReleaseDiff(BaseModel):
    channel_id: str | None = None
    channel_name: str | None = None
    presence: Literal["both", "dev_only", "prod_only"]
    identical: bool
    script_changes: list[ScriptDiff] = Field(default_factory=list)
    detail: str | None = None


class TemplateReleaseDiff(BaseModel):
    library_id: str | None = None
    library_name: str | None = None
    presence: Literal["both", "dev_only", "prod_only"]
    identical: bool
    script_changes: list[ScriptDiff] = Field(default_factory=list)
    detail: str | None = None


class GlobalScriptsReleaseDiff(BaseModel):
    presence: Literal["both", "dev_only", "prod_only", "absent"]
    identical: bool
    script_changes: list[ScriptDiff] = Field(default_factory=list)
    detail: str | None = None


class PrepareProdReleaseResult(BaseModel):
    ok: bool
    identical: bool
    compared_to: Literal["prod_tree"] = "prod_tree"
    prod_layout: Literal["pull", "backup"] | None = None
    workspace: str
    prod_tree: str
    channels: list[ChannelReleaseDiff] = Field(default_factory=list)
    code_templates: list[TemplateReleaseDiff] = Field(default_factory=list)
    global_scripts: GlobalScriptsReleaseDiff | None = None
    notes: list[str] = Field(default_factory=list)
    detail: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.model_dump()


def _collect_global_scripts(root: Path) -> dict[str, str]:
    scripts: dict[str, str] = {}
    if not root.is_dir():
        return scripts
    for path in sorted(root.glob("*.js")):
        scripts[path.name] = path.read_text(encoding="utf-8")
    return scripts


def _read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return {str(k): v for k, v in data.items()}


def _channel_meta(channel_dir: Path) -> tuple[str | None, str | None]:
    meta_path = channel_dir / "channel.meta.json"
    if meta_path.is_file():
        meta = _read_json(meta_path)
        cid = str(meta.get("id") or "") or None
        name = str(meta.get("name") or "") or None
        if cid:
            return cid, name
    base = channel_dir / ".mirth_base.xml"
    if base.is_file():
        try:
            cid, name = channel_identity(channel_dir, base.read_bytes())
            return cid, name or None
        except ValueError:
            return None, None
    return None, None


def _library_meta(lib_dir: Path) -> tuple[str | None, str | None]:
    meta_path = lib_dir / "library.meta.json"
    if meta_path.is_file():
        meta = _read_json(meta_path)
        return str(meta.get("id") or "") or None, str(meta.get("name") or "") or None
    return None, lib_dir.name


def _index_channel_dirs(channels_root: Path) -> dict[str, Path]:
    indexed: dict[str, Path] = {}
    if not channels_root.is_dir():
        return indexed
    for child in sorted(channels_root.iterdir()):
        if not child.is_dir():
            continue
        cid, _name = _channel_meta(child)
        if cid:
            indexed[cid] = child
    return indexed


def _index_library_dirs(templates_root: Path) -> dict[str, Path]:
    indexed: dict[str, Path] = {}
    if not templates_root.is_dir():
        return indexed
    for child in sorted(templates_root.iterdir()):
        if not child.is_dir():
            continue
        lid, _name = _library_meta(child)
        key = lid or child.name
        indexed[key] = child
    return indexed


def _collect_template_scripts(lib_dir: Path) -> dict[str, str]:
    scripts: dict[str, str] = {}
    for path in sorted(lib_dir.glob("*.js")):
        scripts[path.name] = path.read_text(encoding="utf-8")
    return scripts


def _detect_prod_layout(prod_tree: Path) -> Literal["pull", "backup"]:
    if (prod_tree / "channels").is_dir():
        # Pull tree: channel dirs with .mirth_base.xml; backup: flat *.xml.
        for child in (prod_tree / "channels").iterdir():
            if child.is_dir() and (
                (child / ".mirth_base.xml").is_file() or (child / "channel.meta.json").is_file()
            ):
                return "pull"
            if child.is_file() and child.suffix.lower() == ".xml":
                return "backup"
        if (prod_tree / "backup.meta.json").is_file():
            return "backup"
        return "pull"
    if (prod_tree / "backup.meta.json").is_file():
        return "backup"
    raise FileNotFoundError(
        f"prod_tree must contain channels/ (pull or backup layout): {prod_tree}"
    )


def _materialize_backup_channels(prod_tree: Path, staging: Path) -> Path:
    """Decompile flat backup XML files into a pull-shaped channels tree."""
    src = prod_tree / "channels"
    engine = XmlEngine()
    for xml_path in sorted(src.glob("*.xml")):
        # decompile_channel writes workspace_root/channels/<slug>/
        engine.decompile_channel(xml_path.read_bytes(), staging)
    return staging


def _materialize_backup_tree(prod_tree: Path, staging: Path) -> Path:
    """Materialize backup channels + copy pull-shaped code_templates/ / global_scripts/."""
    _materialize_backup_channels(prod_tree, staging)
    src_templates = prod_tree / "code_templates"
    if src_templates.is_dir():
        dest = staging / "code_templates"
        dest.mkdir(parents=True, exist_ok=True)
        for child in sorted(src_templates.iterdir()):
            if child.is_dir():
                target = dest / child.name
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(child, target)
    src_global = prod_tree / "global_scripts"
    if src_global.is_dir():
        dest_global = staging / "global_scripts"
        if dest_global.exists():
            shutil.rmtree(dest_global)
        shutil.copytree(src_global, dest_global)
    return staging


def _resolve_prod_tree(prod_tree: str | Path) -> Path:
    path = Path(prod_tree).expanduser().resolve()
    if not path.is_dir():
        raise FileNotFoundError(f"prod_tree directory not found: {path}")
    return path


def prepare_prod_release(
    workspace: Path,
    prod_tree: str | Path,
    *,
    channel_ids: list[str] | None = None,
    include_code_templates: bool = True,
    include_global_scripts: bool = True,
) -> PrepareProdReleaseResult:
    """
    Compare active workspace (DEV authoring tree) to an offline PROD pull/backup.

    Never opens a MirthClient — PROD artifacts must already be on disk.
    """
    workspace = workspace.expanduser().resolve()
    try:
        prod_root = _resolve_prod_tree(prod_tree)
    except FileNotFoundError as exc:
        return PrepareProdReleaseResult(
            ok=False,
            identical=False,
            workspace=str(workspace),
            prod_tree=str(prod_tree),
            detail=str(exc),
        )

    staging: Path | None = None
    try:
        try:
            layout = _detect_prod_layout(prod_root)
        except FileNotFoundError as exc:
            return PrepareProdReleaseResult(
                ok=False,
                identical=False,
                workspace=str(workspace),
                prod_tree=str(prod_root),
                detail=str(exc),
            )

        compare_root = prod_root
        if layout == "backup":
            staging = Path(tempfile.mkdtemp(prefix="mirthcraft-prod-release-"))
            compare_root = _materialize_backup_tree(prod_root, staging)

        wanted = set(channel_ids) if channel_ids else None
        dev_channels = _index_channel_dirs(workspace / "channels")
        prod_channels = _index_channel_dirs(compare_root / "channels")
        all_ids = sorted(set(dev_channels) | set(prod_channels))
        if wanted is not None:
            all_ids = [cid for cid in all_ids if cid in wanted]

        channel_diffs: list[ChannelReleaseDiff] = []
        for cid in all_ids:
            dev_dir = dev_channels.get(cid)
            prod_dir = prod_channels.get(cid)
            if dev_dir is None and prod_dir is not None:
                _cid, name = _channel_meta(prod_dir)
                channel_diffs.append(
                    ChannelReleaseDiff(
                        channel_id=cid,
                        channel_name=name,
                        presence="prod_only",
                        identical=False,
                        detail="Present only in PROD tree",
                    )
                )
                continue
            if prod_dir is None and dev_dir is not None:
                _cid, name = _channel_meta(dev_dir)
                channel_diffs.append(
                    ChannelReleaseDiff(
                        channel_id=cid,
                        channel_name=name,
                        presence="dev_only",
                        identical=False,
                        detail="Present only in DEV workspace",
                    )
                )
                continue
            assert dev_dir is not None and prod_dir is not None
            _cid, name = _channel_meta(dev_dir)
            changes = _script_changes(
                collect_editable_scripts(dev_dir),
                collect_editable_scripts(prod_dir),
            )
            channel_diffs.append(
                ChannelReleaseDiff(
                    channel_id=cid,
                    channel_name=name,
                    presence="both",
                    identical=len(changes) == 0,
                    script_changes=changes,
                    detail=None if not changes else f"{len(changes)} script difference(s)",
                )
            )

        template_diffs: list[TemplateReleaseDiff] = []
        notes: list[str] = []
        if not include_code_templates:
            notes.append(
                "Code template compare disabled "
                "(--no-code-templates / include_code_templates=false)"
            )
        if include_code_templates:
            prod_templates_dir = compare_root / "code_templates"
            # Older channel-only backups lack code_templates/; skip false-positive drift.
            if layout == "backup" and not prod_templates_dir.is_dir():
                notes.append(
                    "Skipped code template compare: PROD backup has no code_templates/ "
                    "(channel-only export). Re-run backup without --channels-only "
                    "to include libraries."
                )
            elif not prod_templates_dir.is_dir() and not (workspace / "code_templates").is_dir():
                notes.append(
                    "No code_templates/ on either side; channel scripts only were compared."
                )
            else:
                dev_libs = _index_library_dirs(workspace / "code_templates")
                prod_libs = _index_library_dirs(prod_templates_dir)
                all_libs = sorted(set(dev_libs) | set(prod_libs))
                for lid in all_libs:
                    dev_dir = dev_libs.get(lid)
                    prod_dir = prod_libs.get(lid)
                    if dev_dir is None and prod_dir is not None:
                        _id, name = _library_meta(prod_dir)
                        template_diffs.append(
                            TemplateReleaseDiff(
                                library_id=lid,
                                library_name=name,
                                presence="prod_only",
                                identical=False,
                                detail="Present only in PROD tree",
                            )
                        )
                        continue
                    if prod_dir is None and dev_dir is not None:
                        _id, name = _library_meta(dev_dir)
                        template_diffs.append(
                            TemplateReleaseDiff(
                                library_id=lid,
                                library_name=name,
                                presence="dev_only",
                                identical=False,
                                detail="Present only in DEV workspace",
                            )
                        )
                        continue
                    assert dev_dir is not None and prod_dir is not None
                    _id, name = _library_meta(dev_dir)
                    changes = _script_changes(
                        _collect_template_scripts(dev_dir),
                        _collect_template_scripts(prod_dir),
                    )
                    template_diffs.append(
                        TemplateReleaseDiff(
                            library_id=lid,
                            library_name=name,
                            presence="both",
                            identical=len(changes) == 0,
                            script_changes=changes,
                            detail=(
                                None
                                if not changes
                                else f"{len(changes)} template difference(s)"
                            ),
                        )
                    )

        global_diff: GlobalScriptsReleaseDiff | None = None
        if not include_global_scripts:
            notes.append(
                "Global scripts compare disabled "
                "(include_global_scripts=false)"
            )
        else:
            prod_gs = compare_root / "global_scripts"
            dev_gs = workspace / "global_scripts"
            if layout == "backup" and not prod_gs.is_dir():
                notes.append(
                    "Skipped global scripts compare: PROD backup has no global_scripts/ "
                    "(older channel-only export)."
                )
            else:
                dev_scripts = _collect_global_scripts(dev_gs)
                prod_scripts = _collect_global_scripts(prod_gs)
                if not dev_scripts and not prod_scripts:
                    global_diff = GlobalScriptsReleaseDiff(
                        presence="absent",
                        identical=True,
                        detail="No global_scripts/ on either side",
                    )
                    notes.append(
                        "No global_scripts/ on either side; channel/template compare only."
                    )
                elif not dev_scripts:
                    global_diff = GlobalScriptsReleaseDiff(
                        presence="prod_only",
                        identical=False,
                        detail="Present only in PROD tree",
                    )
                elif not prod_scripts:
                    global_diff = GlobalScriptsReleaseDiff(
                        presence="dev_only",
                        identical=False,
                        detail="Present only in DEV workspace",
                    )
                else:
                    changes = _script_changes(dev_scripts, prod_scripts)
                    global_diff = GlobalScriptsReleaseDiff(
                        presence="both",
                        identical=len(changes) == 0,
                        script_changes=changes,
                        detail=(
                            None
                            if not changes
                            else f"{len(changes)} global script difference(s)"
                        ),
                    )

        gs_ok = global_diff is None or global_diff.identical
        identical = (
            all(c.identical for c in channel_diffs)
            and all(t.identical for t in template_diffs)
            and gs_ok
        )
        empty_compare = (
            not channel_diffs
            and not template_diffs
            and (global_diff is None or global_diff.presence == "absent")
        )
        if empty_compare:
            detail = (
                "Nothing to compare: no overlapping channel/template/global-script "
                "artifacts. Pull into the workspace and pass a PROD pull root or "
                "export_backup directory via --prod-tree."
            )
            identical = False
            ok = False
            notes.append(
                "Empty compare is not a clean release signal; populate both trees first."
            )
        elif identical:
            detail = "DEV workspace matches offline PROD tree for compared artifacts"
            ok = True
        else:
            mismatched = sum(1 for c in channel_diffs if not c.identical) + sum(
                1 for t in template_diffs if not t.identical
            )
            if global_diff is not None and not global_diff.identical:
                mismatched += 1
            detail = f"{mismatched} artifact(s) differ between DEV workspace and PROD tree"
            ok = True
        if notes and not empty_compare:
            detail = f"{detail}. {'; '.join(notes)}" if detail else "; ".join(notes)
        elif notes and empty_compare:
            detail = f"{detail} {' '.join(notes)}"

        return PrepareProdReleaseResult(
            ok=ok,
            identical=identical,
            prod_layout=layout,
            workspace=str(workspace),
            prod_tree=str(prod_root),
            channels=channel_diffs,
            code_templates=template_diffs,
            global_scripts=global_diff,
            notes=notes,
            detail=detail,
        )
    finally:
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)

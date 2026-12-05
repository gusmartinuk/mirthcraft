from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from mirthcraft.config import PolicyProfile, is_tool_allowed
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.tools.release import prepare_prod_release

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_channel.xml"


def _seed_workspace(root: Path) -> Path:
    return XmlEngine().decompile_channel(SAMPLE.read_bytes(), root)


def test_prepare_prod_release_identical_pull_trees(tmp_path: Path) -> None:
    dev = tmp_path / "dev"
    prod = tmp_path / "prod"
    _seed_workspace(dev)
    shutil.copytree(dev / "channels", prod / "channels")

    result = prepare_prod_release(dev, prod)
    assert result.ok
    assert result.identical
    assert result.prod_layout == "pull"
    assert result.compared_to == "prod_tree"
    assert len(result.channels) == 1
    assert result.channels[0].presence == "both"
    assert result.channels[0].identical is True


def test_prepare_prod_release_detects_script_drift(tmp_path: Path) -> None:
    dev = tmp_path / "dev"
    prod = tmp_path / "prod"
    channel = _seed_workspace(dev)
    shutil.copytree(dev / "channels", prod / "channels")
    deploy = channel / "scripts" / "deploy.js"
    deploy.write_text(deploy.read_text(encoding="utf-8") + "\n// release patch\n", encoding="utf-8")

    result = prepare_prod_release(dev, prod)
    assert result.ok
    assert result.identical is False
    assert any(
        c.change == "changed" and "deploy.js" in c.path
        for c in result.channels[0].script_changes
    )


def test_prepare_prod_release_dev_only_and_prod_only(tmp_path: Path) -> None:
    dev = tmp_path / "dev"
    prod = tmp_path / "prod"
    _seed_workspace(dev)
    other = XmlEngine().decompile_channel(SAMPLE.read_bytes(), prod)
    meta = json.loads((other / "channel.meta.json").read_text(encoding="utf-8"))
    meta["id"] = "prod-only-channel-id"
    meta["name"] = "Prod Only"
    (other / "channel.meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    result = prepare_prod_release(dev, prod)
    assert result.ok
    assert result.identical is False
    presence = {c.presence for c in result.channels}
    assert presence == {"dev_only", "prod_only"}


def test_prepare_prod_release_backup_layout(tmp_path: Path) -> None:
    dev = tmp_path / "dev"
    _seed_workspace(dev)
    backup = tmp_path / "backup-20260101T000000Z"
    channels = backup / "channels"
    channels.mkdir(parents=True)
    shutil.copy(SAMPLE, channels / "sample.xml")
    (backup / "backup.meta.json").write_text(
        json.dumps({"created_at": "20260101T000000Z", "files": []}) + "\n",
        encoding="utf-8",
    )

    result = prepare_prod_release(dev, backup)
    assert result.ok
    assert result.prod_layout == "backup"
    assert result.identical is True
    assert len(result.channels) == 1
    assert result.channels[0].presence == "both"


def test_prepare_prod_release_backup_skips_dev_templates(tmp_path: Path) -> None:
    """Backup export has no code_templates/; do not mark DEV libs as drift."""
    dev = tmp_path / "dev"
    _seed_workspace(dev)
    lib = dev / "code_templates" / "lib-abcd1234"
    lib.mkdir(parents=True)
    (lib / "library.meta.json").write_text(
        json.dumps({"id": "lib-1", "name": "Shared"}) + "\n",
        encoding="utf-8",
    )
    (lib / "helper.js").write_text("function a(){}\n", encoding="utf-8")

    backup = tmp_path / "backup-20260101T000000Z"
    channels = backup / "channels"
    channels.mkdir(parents=True)
    shutil.copy(SAMPLE, channels / "sample.xml")
    (backup / "backup.meta.json").write_text(
        json.dumps({"created_at": "20260101T000000Z", "files": []}) + "\n",
        encoding="utf-8",
    )

    result = prepare_prod_release(dev, backup)
    assert result.ok
    assert result.identical is True
    assert result.code_templates == []
    assert result.detail and "Skipped code template compare" in result.detail


def test_prepare_prod_release_backup_compares_templates(tmp_path: Path) -> None:
    """Newer backups with code_templates/ should compare against DEV libraries."""
    dev = tmp_path / "dev"
    _seed_workspace(dev)
    for root in (dev,):
        lib = root / "code_templates" / "lib-abcd1234"
        lib.mkdir(parents=True)
        (lib / "library.meta.json").write_text(
            json.dumps({"id": "lib-1", "name": "Shared"}) + "\n",
            encoding="utf-8",
        )
        (lib / "helper.js").write_text("function a(){ return 1; }\n", encoding="utf-8")

    backup = tmp_path / "backup-20260101T000000Z"
    channels = backup / "channels"
    channels.mkdir(parents=True)
    shutil.copy(SAMPLE, channels / "sample.xml")
    (backup / "backup.meta.json").write_text(
        json.dumps({"created_at": "20260101T000000Z", "files": []}) + "\n",
        encoding="utf-8",
    )
    prod_lib = backup / "code_templates" / "lib-abcd1234"
    prod_lib.mkdir(parents=True)
    (prod_lib / "library.meta.json").write_text(
        json.dumps({"id": "lib-1", "name": "Shared"}) + "\n",
        encoding="utf-8",
    )
    (prod_lib / "helper.js").write_text("function a(){}\n", encoding="utf-8")

    result = prepare_prod_release(dev, backup)
    assert result.ok
    assert result.identical is False
    assert len(result.code_templates) == 1
    assert result.code_templates[0].presence == "both"
    assert result.code_templates[0].identical is False


def test_prepare_prod_release_code_templates(tmp_path: Path) -> None:
    dev = tmp_path / "dev"
    prod = tmp_path / "prod"
    _seed_workspace(dev)
    shutil.copytree(dev / "channels", prod / "channels")

    for root in (dev, prod):
        lib = root / "code_templates" / "lib-abcd1234"
        lib.mkdir(parents=True)
        (lib / "library.meta.json").write_text(
            json.dumps({"id": "lib-1", "name": "Shared"}) + "\n",
            encoding="utf-8",
        )
        (lib / "helper.js").write_text("function a(){}\n", encoding="utf-8")
    (dev / "code_templates" / "lib-abcd1234" / "helper.js").write_text(
        "function a(){ return 1; }\n",
        encoding="utf-8",
    )

    result = prepare_prod_release(dev, prod)
    assert result.ok
    assert result.identical is False
    assert len(result.code_templates) == 1
    assert result.code_templates[0].identical is False
    assert any(c.path == "helper.js" for c in result.code_templates[0].script_changes)


def test_prepare_prod_release_missing_tree(tmp_path: Path) -> None:
    result = prepare_prod_release(tmp_path / "dev", tmp_path / "missing")
    assert result.ok is False
    assert result.identical is False


def test_prepare_prod_release_global_scripts_drift(tmp_path: Path) -> None:
    dev = tmp_path / "dev"
    prod = tmp_path / "prod"
    _seed_workspace(dev)
    shutil.copytree(dev / "channels", prod / "channels")
    for root in (dev, prod):
        gs = root / "global_scripts"
        gs.mkdir(parents=True)
        (gs / "deploy.js").write_text("return;\n", encoding="utf-8")
    (dev / "global_scripts" / "deploy.js").write_text(
        "logger.info('drift');\nreturn;\n", encoding="utf-8"
    )
    result = prepare_prod_release(dev, prod)
    assert result.ok is True
    assert result.identical is False
    assert result.global_scripts is not None
    assert result.global_scripts.identical is False


def test_prepare_prod_release_empty_trees_not_ok(tmp_path: Path) -> None:
    dev = tmp_path / "dev"
    prod = tmp_path / "prod"
    (dev / "channels").mkdir(parents=True)
    (prod / "channels").mkdir(parents=True)
    result = prepare_prod_release(dev, prod)
    assert result.ok is False
    assert result.identical is False
    assert result.detail and "Nothing to compare" in result.detail
    assert any("Empty compare" in n for n in result.notes)


def test_cli_prepare_prod_release_prod_tree_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mirthcraft.cli import main

    dev = tmp_path / "dev"
    prod = tmp_path / "prod"
    _seed_workspace(dev)
    shutil.copytree(dev / "channels", prod / "channels")
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    monkeypatch.setenv("MIRTHCRAFT_WORKSPACE", str(dev))
    code = main(["prepare-prod-release", "--prod-tree", str(prod), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["identical"] is True
    assert payload["ok"] is True


def test_prepare_prod_release_policy_matrix() -> None:
    assert is_tool_allowed("prepare_prod_release", PolicyProfile.DEV) is True
    assert is_tool_allowed("prepare_prod_release", PolicyProfile.PROD) is True
    assert is_tool_allowed("prepare_prod_release", PolicyProfile.TEST) is False


@pytest.mark.asyncio
async def test_prepare_prod_release_is_offline_only(tmp_path: Path) -> None:
    """Smoke: library API never needs a client (sync, no Mirth)."""
    dev = tmp_path / "dev"
    prod = tmp_path / "prod"
    _seed_workspace(dev)
    shutil.copytree(dev / "channels", prod / "channels")
    result = prepare_prod_release(dev, prod, include_code_templates=False)
    assert result.ok and result.identical

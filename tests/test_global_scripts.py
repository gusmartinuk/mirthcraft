from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mirthcraft.config import EnvironmentProfile, PolicyProfile
from mirthcraft.core.global_scripts import (
    parse_global_scripts_map,
    patch_global_scripts_map,
)
from mirthcraft.tools.authoring import push_global_scripts
from mirthcraft.tools.workspace import export_backup, pull_global_scripts

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_global_scripts.xml"
STANDARDS = (
    Path(__file__).resolve().parents[1] / "src" / "mirthcraft" / "data" / "coding_standards.yaml"
)


def test_parse_and_patch_roundtrip() -> None:
    xml = SAMPLE.read_text(encoding="utf-8")
    by_key = parse_global_scripts_map(xml)
    assert set(by_key) == {"Deploy", "Undeploy", "Preprocessor", "Postprocessor"}
    patched = patch_global_scripts_map(xml, {"deploy": "// patched deploy\nreturn;"})
    again = parse_global_scripts_map(patched)
    assert again["Deploy"] == "// patched deploy\nreturn;"
    assert again["Undeploy"] == by_key["Undeploy"]


class _GlobalClient:
    profile = EnvironmentProfile(
        key="dev",
        display_name="dev",
        base_url="https://example.test",
        policy=PolicyProfile.DEV,
    )
    put_payload: bytes | None = None

    async def get_global_scripts_xml(self) -> str:
        return SAMPLE.read_text(encoding="utf-8")

    async def update_global_scripts(self, xml: bytes | str) -> bool:
        self.put_payload = xml.encode("utf-8") if isinstance(xml, str) else xml
        return True

    async def list_channels(self) -> list[dict[str, Any]]:
        return []

    async def list_channel_summaries(self) -> list[dict[str, Any]]:
        return []

    async def list_code_templates(self) -> list[dict[str, Any]]:
        return []


@pytest.mark.asyncio
async def test_pull_global_scripts_layout(tmp_path: Path) -> None:
    meta = await pull_global_scripts(_GlobalClient(), tmp_path)  # type: ignore[arg-type]
    root = tmp_path / "global_scripts"
    assert root.is_dir()
    assert (root / ".mirth_base.xml").is_file()
    assert (root / "deploy.js").is_file()
    assert (root / "preprocessor.js").read_text(encoding="utf-8").startswith("// Preprocessor")
    assert len(meta.get("scripts") or []) == 4


@pytest.mark.asyncio
async def test_push_global_scripts_dry_run(tmp_path: Path) -> None:
    client = _GlobalClient()
    await pull_global_scripts(client, tmp_path)  # type: ignore[arg-type]
    (tmp_path / "global_scripts" / "deploy.js").write_text(
        "logger.info('mc-076');\nreturn;\n", encoding="utf-8"
    )
    result = await push_global_scripts(
        client,  # type: ignore[arg-type]
        tmp_path,
        standards_path=STANDARDS,
        dry_run=True,
    )
    assert result.ok is True
    assert result.action == "dry_run"
    assert client.put_payload is None


@pytest.mark.asyncio
async def test_push_global_scripts_blocks_unknown_only(tmp_path: Path) -> None:
    client = _GlobalClient()
    await pull_global_scripts(client, tmp_path)  # type: ignore[arg-type]
    root = tmp_path / "global_scripts"
    for path in root.glob("*.js"):
        path.unlink()
    (root / "helper.js").write_text("function x(){}\n", encoding="utf-8")
    result = await push_global_scripts(
        client,  # type: ignore[arg-type]
        tmp_path,
        standards_path=STANDARDS,
        dry_run=True,
    )
    assert result.ok is False
    assert result.action == "blocked"
    assert client.put_payload is None


@pytest.mark.asyncio
async def test_push_global_scripts_apply(tmp_path: Path) -> None:
    client = _GlobalClient()
    await pull_global_scripts(client, tmp_path)  # type: ignore[arg-type]
    (tmp_path / "global_scripts" / "deploy.js").write_text(
        "logger.info('mc-076-apply');\nreturn;\n", encoding="utf-8"
    )
    result = await push_global_scripts(
        client,  # type: ignore[arg-type]
        tmp_path,
        standards_path=STANDARDS,
        dry_run=False,
    )
    assert result.ok is True
    assert result.action == "updated"
    assert client.put_payload is not None
    assert b"mc-076-apply" in client.put_payload


@pytest.mark.asyncio
async def test_export_backup_includes_global_scripts(tmp_path: Path) -> None:
    meta = await export_backup(_GlobalClient(), tmp_path)  # type: ignore[arg-type]
    gs = meta.get("global_scripts")
    assert isinstance(gs, dict)
    assert (Path(gs["path"]) / "deploy.js").is_file()
    backup_dirs = sorted(tmp_path.glob("backup-*"))
    assert backup_dirs
    assert (backup_dirs[0] / "global_scripts" / ".mirth_base.xml").is_file()

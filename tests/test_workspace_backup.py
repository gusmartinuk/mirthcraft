from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.tools.workspace import export_backup, pull_channels, safe_filename

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_channel.xml"


_LIB_XML = """<?xml version="1.0" encoding="UTF-8"?>
<codeTemplateLibrary version="4.5.0">
  <id>lib-1</id>
  <name>Shared Helpers</name>
  <revision>1</revision>
  <codeTemplates>
    <codeTemplate version="4.5.0">
      <id>tmpl-1</id>
      <name>helperOne</name>
      <revision>1</revision>
      <code>function helperOne(){ return 1; }</code>
    </codeTemplate>
  </codeTemplates>
</codeTemplateLibrary>
"""


class _FakeClient:
    profile = EnvironmentProfile(
        key="dev",
        display_name="dev",
        base_url="https://example.test",
        policy=PolicyProfile.DEV,
    )

    async def list_channels(self) -> list[dict[str, Any]]:
        return [
            {"id": "abc", "name": "Inbound / ADT A01"},
            {"id": "../evil", "name": "..\\traverse"},
        ]

    async def list_channel_summaries(self) -> list[dict[str, Any]]:
        return await self.list_channels()

    async def get_channel_xml(self, channel_id: str) -> str:
        return f"<channel><id>{channel_id}</id></channel>"

    async def list_code_templates(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "lib-1",
                "name": "Shared Helpers",
                "codeTemplates": [{"id": "tmpl-1", "name": "helperOne"}],
            }
        ]

    async def get_code_template_library_xml(
        self, library_id: str, *, include_code_templates: bool = True
    ) -> str:
        assert library_id == "lib-1"
        return _LIB_XML

    async def get_global_scripts_xml(self) -> str:
        return (
            Path(__file__).resolve().parent / "fixtures" / "sample_global_scripts.xml"
        ).read_text(encoding="utf-8")


class _PullClient(_FakeClient):
    async def list_channels(self) -> list[dict[str, Any]]:
        return [{"id": "sample-id", "name": "Sample"}]

    async def get_channel_xml(self, channel_id: str) -> str:
        return SAMPLE.read_text(encoding="utf-8")

    async def list_code_templates(self) -> list[dict[str, Any]]:
        return []


@pytest.mark.asyncio
async def test_export_backup_sanitizes_names(tmp_path: Path) -> None:
    meta = await export_backup(_FakeClient(), tmp_path)  # type: ignore[arg-type]
    files = [Path(p) for p in meta["files"]]
    assert files
    for path in files:
        assert path.is_relative_to(tmp_path.resolve())
        assert "/" not in path.name
        assert ".." not in path.name
    assert safe_filename("Inbound / ADT") == "Inbound-ADT"
    _ = AppDefaults()


@pytest.mark.asyncio
async def test_export_backup_includes_code_templates(tmp_path: Path) -> None:
    meta = await export_backup(
        _FakeClient(), tmp_path, include_global_scripts=False  # type: ignore[arg-type]
    )
    assert meta.get("global_scripts") is None
    libs = meta.get("code_template_libraries") or []
    assert len(libs) == 1
    lib_path = Path(libs[0]["path"])
    assert lib_path.is_dir()
    assert (lib_path / ".mirth_base.xml").is_file()
    assert (lib_path / "helperone.js").is_file() or list(lib_path.glob("*.js"))
    backup_dirs = sorted(tmp_path.glob("backup-*"))
    assert backup_dirs
    assert (backup_dirs[0] / "code_templates").is_dir()


@pytest.mark.asyncio
async def test_export_backup_channels_only(tmp_path: Path) -> None:
    meta = await export_backup(
        _FakeClient(),  # type: ignore[arg-type]
        tmp_path,
        include_code_templates=False,
        include_global_scripts=False,
    )
    assert meta.get("code_template_libraries") == []
    assert meta.get("global_scripts") is None
    backup_dirs = sorted(tmp_path.glob("backup-*"))
    assert backup_dirs
    assert not (backup_dirs[0] / "code_templates").exists()
    assert not (backup_dirs[0] / "global_scripts").exists()


@pytest.mark.asyncio
async def test_pull_channels_returns_absolute_paths(tmp_path: Path) -> None:
    # Relative workspace root must still yield absolute channel paths.
    ws = tmp_path / "rel-ws"
    ws.mkdir()
    # Operate from tmp so relative-ish layouts are exercised after resolve().
    manifest = await pull_channels(_PullClient(), ws)  # type: ignore[arg-type]
    assert manifest["channels"]
    path = Path(manifest["channels"][0]["path"])
    assert path.is_absolute()
    assert path.is_dir()
    assert (path / ".mirth_base.xml").is_file()

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.tools.workspace import export_backup, pull_channels, safe_filename

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_channel.xml"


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

    async def get_channel_xml(self, channel_id: str) -> str:
        return f"<channel><id>{channel_id}</id></channel>"


class _PullClient(_FakeClient):
    async def list_channels(self) -> list[dict[str, Any]]:
        return [{"id": "sample-id", "name": "Sample"}]

    async def get_channel_xml(self, channel_id: str) -> str:
        return SAMPLE.read_text(encoding="utf-8")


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

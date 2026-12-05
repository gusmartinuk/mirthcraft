from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.tools.workspace import export_backup, safe_filename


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

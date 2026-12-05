from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.tools.authoring import diff_channel

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_channel.xml"


def _profile() -> EnvironmentProfile:
    return EnvironmentProfile(
        key="dev",
        display_name="test",
        base_url="https://mirth.test",
        username="admin",
        password_env="MIRTHCRAFT_PASSWORD",
        verify_ssl=True,
        policy=PolicyProfile.DEV,
    )


@pytest.mark.asyncio
async def test_diff_against_base_identical(tmp_path: Path) -> None:
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    result = await diff_channel(
        None,
        tmp_path,
        channel_dir=str(channel_dir),
        against_server=False,
    )
    assert result.ok
    assert result.compared_to == "base"
    assert result.identical is True
    assert result.script_changes == []


@pytest.mark.asyncio
async def test_diff_against_base_detects_edit(tmp_path: Path) -> None:
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    deploy = channel_dir / "scripts" / "deploy.js"
    deploy.write_text(deploy.read_text(encoding="utf-8") + "\n// patched\n", encoding="utf-8")
    result = await diff_channel(
        None,
        tmp_path,
        channel_dir=str(channel_dir),
        against_server=False,
    )
    assert result.ok
    assert result.identical is False
    assert any(c.change == "changed" and "deploy.js" in c.path for c in result.script_changes)


@pytest.mark.asyncio
@respx.mock
async def test_diff_against_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    import json

    channel_id = json.loads((channel_dir / "channel.meta.json").read_text(encoding="utf-8"))["id"]
    remote_xml = SAMPLE.read_text(encoding="utf-8")

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get(f"https://mirth.test/api/channels/{channel_id}").mock(
        return_value=httpx.Response(200, text=remote_xml)
    )

    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await diff_channel(
            client,
            tmp_path,
            channel_dir=str(channel_dir),
            against_server=True,
        )
    assert result.ok
    assert result.compared_to == "server"
    assert result.identical is True

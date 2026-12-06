from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.core.channel_compat import (
    assess_channel_readback,
    find_legacy_bad_fqcns,
    parse_mirth_version,
    template_newer_than_server,
)
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.tools.authoring import prepare_channel_push, push_channel

ROOT = Path(__file__).resolve().parents[1]
STANDARDS = ROOT / "config" / "coding_standards.yaml"
SAMPLE = ROOT / "tests" / "fixtures" / "sample_channel.xml"


def test_sample_fixture_is_452_safe() -> None:
    xml = SAMPLE.read_text(encoding="utf-8")
    assert 'version="4.5.2"' in xml
    assert "plugins.javascriptstep.JavaScriptStep" in xml
    assert not find_legacy_bad_fqcns(xml)
    assert assess_channel_readback(xml).ok is True


def test_template_newer_than_server() -> None:
    assert parse_mirth_version("4.7.0") == (4, 7, 0)
    assert template_newer_than_server(channel_version="4.7.0", server_version="4.5.2")
    assert not template_newer_than_server(channel_version="4.5.2", server_version="4.7.0")


def test_prepare_blocks_zero_destinations(tmp_path: Path) -> None:
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    base = channel_dir / ".mirth_base.xml"
    text = base.read_text(encoding="utf-8")
    # Collapse destinations to empty element.
    start = text.index("<destinationConnectors>")
    end = text.index("</destinationConnectors>") + len("</destinationConnectors>")
    text = text[:start] + "<destinationConnectors/>" + text[end:]
    base.write_text(text, encoding="utf-8")
    result, compiled = prepare_channel_push(
        tmp_path,
        standards_path=STANDARDS,
        channel_dir=str(channel_dir),
        dry_run=True,
    )
    assert not result.ok
    assert result.action == "blocked"
    assert compiled is None
    lint_hit = bool(
        result.lint
        and any(f.rule == "require_destination_connector" for f in result.lint.findings)
    )
    detail_hit = bool(result.detail and "zero destinations" in result.detail)
    assert lint_hit or detail_hit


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
@respx.mock
async def test_push_rejects_when_server_returns_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    import json

    channel_id = json.loads((channel_dir / "channel.meta.json").read_text(encoding="utf-8"))[
        "id"
    ]
    compiled_xml = (channel_dir / ".mirth_base.xml").read_text(encoding="utf-8")

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"mirthVersion": "4.5.2"})
    )
    respx.get(f"https://mirth.test/api/channels/{channel_id}").mock(
        return_value=httpx.Response(200, text=compiled_xml)
    )
    respx.put(f"https://mirth.test/api/channels/{channel_id}").mock(
        return_value=httpx.Response(200, text="false")
    )

    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await push_channel(
            client,
            tmp_path,
            standards_path=STANDARDS,
            channel_dir=str(channel_dir),
            dry_run=False,
            override=False,
        )
    assert not result.ok
    assert result.action == "rejected"
    assert result.server_accepted is False
    assert result.next_step


@pytest.mark.asyncio
@respx.mock
async def test_push_rejects_when_readback_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MC-107: server_accepted=True but invalid read-back must not report success."""
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    import json

    channel_id = json.loads((channel_dir / "channel.meta.json").read_text(encoding="utf-8"))[
        "id"
    ]
    compiled_xml = (channel_dir / ".mirth_base.xml").read_text(encoding="utf-8")
    invalid_readback = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<channel version="4.5.2">'
        f"<id>{channel_id}</id><name>Broken</name><revision>1</revision>"
        "<sourceConnector/><destinationConnectors/>"
        "</channel>"
    )

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"mirthVersion": "4.5.2"})
    )
    respx.get(f"https://mirth.test/api/channels/{channel_id}").mock(
        side_effect=[
            httpx.Response(200, text=compiled_xml),
            httpx.Response(200, text=invalid_readback),
        ]
    )
    respx.put(f"https://mirth.test/api/channels/{channel_id}").mock(
        return_value=httpx.Response(200, text="true")
    )

    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await push_channel(
            client,
            tmp_path,
            standards_path=STANDARDS,
            channel_dir=str(channel_dir),
            dry_run=False,
            override=True,
        )
    assert not result.ok
    assert result.action == "rejected"
    assert result.server_accepted is True
    assert result.readback_ok is False
    assert result.next_step


@pytest.mark.asyncio
@respx.mock
async def test_push_blocks_newer_template_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    base = channel_dir / ".mirth_base.xml"
    base.write_text(
        base.read_text(encoding="utf-8").replace('version="4.5.2"', 'version="4.7.0"'),
        encoding="utf-8",
    )
    import json

    channel_id = json.loads((channel_dir / "channel.meta.json").read_text(encoding="utf-8"))[
        "id"
    ]

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"mirthVersion": "4.5.2"})
    )
    respx.get(f"https://mirth.test/api/channels/{channel_id}").mock(
        return_value=httpx.Response(404)
    )

    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await push_channel(
            client,
            tmp_path,
            standards_path=STANDARDS,
            channel_dir=str(channel_dir),
            dry_run=False,
        )
    assert not result.ok
    assert result.action == "blocked"
    assert result.detail and "newer than server" in result.detail

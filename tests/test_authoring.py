from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.tools.authoring import prepare_channel_push, push_channel, push_code_template

STANDARDS = Path(__file__).resolve().parents[1] / "config" / "coding_standards.yaml"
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


def test_prepare_channel_push_dry_run(tmp_path: Path) -> None:
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    result, compiled = prepare_channel_push(
        tmp_path,
        standards_path=STANDARDS,
        channel_dir=str(channel_dir),
        dry_run=True,
        target="dev",
    )
    assert result.ok
    assert result.action == "dry_run"
    assert compiled is not None
    assert result.compiled_bytes == len(compiled)
    assert result.channel_id


def test_prepare_channel_push_blocked_on_lint(tmp_path: Path) -> None:
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    bad = channel_dir / "scripts" / "deploy.js"
    bad.write_text("System.exit(1);\n", encoding="utf-8")
    result, compiled = prepare_channel_push(
        tmp_path,
        standards_path=STANDARDS,
        channel_dir=str(channel_dir),
        dry_run=True,
    )
    assert not result.ok
    assert result.action == "blocked"
    assert compiled is None


@pytest.mark.asyncio
@respx.mock
async def test_push_channel_updates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    channel_dir = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    meta = (channel_dir / "channel.meta.json").read_text(encoding="utf-8")
    # Ensure we know the id from decompile
    import json

    channel_id = json.loads(meta)["id"]

    compiled_xml = (channel_dir / ".mirth_base.xml").read_text(encoding="utf-8")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"mirthVersion": "4.5.2"})
    )
    respx.get(f"https://mirth.test/api/channels/{channel_id}").mock(
        return_value=httpx.Response(200, text=compiled_xml)
    )
    put = respx.put(f"https://mirth.test/api/channels/{channel_id}").mock(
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
    assert result.ok
    assert result.action == "updated"
    assert result.readback_ok is True
    assert put.called
    assert put.calls.last.request.url.params.get("override") == "true"


@pytest.mark.asyncio
@respx.mock
async def test_push_code_template_dry_and_apply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    lib = tmp_path / "code_templates" / "shared-utils"
    lib.mkdir(parents=True)
    template_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<codeTemplate version='4.5.0'>\n"
        "  <id>tmpl-1</id>\n"
        "  <name>Helper</name>\n"
        "  <revision>1</revision>\n"
        "  <code>function helper() { return 1; }</code>\n"
        "</codeTemplate>\n"
    )
    (lib / ".mirth_base.xml").write_text(template_xml, encoding="utf-8")
    (lib / "library.meta.json").write_text(
        '{"id":"lib-1","templates":[{"id":"tmpl-1","slug":"helper","name":"Helper"}]}\n',
        encoding="utf-8",
    )
    (lib / "helper.js").write_text(
        "function helper() {\n  logger.info('ok');\n  return 2;\n}\n",
        encoding="utf-8",
    )

    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        dry = await push_code_template(
            client,
            tmp_path,
            standards_path=STANDARDS,
            library_slug="shared-utils",
            template_slug="helper",
            dry_run=True,
        )
    assert dry.ok
    assert dry.action == "dry_run"
    assert dry.template_id == "tmpl-1"

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    put = respx.put("https://mirth.test/api/codeTemplates/tmpl-1").mock(
        return_value=httpx.Response(200, text="true")
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        applied = await push_code_template(
            client,
            tmp_path,
            standards_path=STANDARDS,
            library_slug="shared-utils",
            template_slug="helper",
            dry_run=False,
        )
    assert applied.ok
    assert applied.action == "updated"
    assert put.called
    body = put.calls.last.request.content.decode("utf-8")
    assert "return 2" in body


@respx.mock
async def test_push_channel_optimistic_revision_lock_refuses_stale_base(tmp_path: Path) -> None:
    """Refuse overwriting a channel if server revision advanced since local pull."""
    xml_rev1 = SAMPLE.read_text(encoding="utf-8")
    xml_rev5 = xml_rev1.replace("<revision>1</revision>", "<revision>5</revision>", 1)
    engine = XmlEngine()
    ch_dir = engine.decompile_channel(xml_rev1, tmp_path)

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"version": "4.7.0"})
    )
    respx.get("https://mirth.test/api/channels/11111111-1111-1111-1111-111111111111").mock(
        return_value=httpx.Response(200, text=xml_rev5)
    )
    put = respx.put("https://mirth.test/api/channels/11111111-1111-1111-1111-111111111111").mock(
        return_value=httpx.Response(200, text="true")
    )

    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        blocked = await push_channel(
            client,
            tmp_path,
            standards_path=STANDARDS,
            channel_dir=str(ch_dir),
            dry_run=False,
            override=False,
        )
    assert blocked.ok is False
    assert blocked.action == "rejected"
    assert "Optimistic revision lock" in (blocked.detail or "")
    assert not put.called

    # With override=True, push proceeds
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        forced = await push_channel(
            client,
            tmp_path,
            standards_path=STANDARDS,
            channel_dir=str(ch_dir),
            dry_run=False,
            override=True,
        )
    assert forced.ok is True
    assert put.called

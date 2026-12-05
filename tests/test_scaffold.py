from __future__ import annotations

import json
from pathlib import Path

import pytest

from mirthcraft.cli import main
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.tools.scaffold import retarget_channel_xml, scaffold_channel

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_channel.xml"


def test_retarget_only_top_level_id_name() -> None:
    xml = SAMPLE.read_bytes()
    out = retarget_channel_xml(
        xml,
        name="Scaffolded Demo",
        channel_id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
    )
    text = out.decode("utf-8")
    assert "<name>Scaffolded Demo</name>" in text
    assert "<id>aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee</id>" in text
    # Nested connector name must remain.
    assert "<name>sourceConnector</name>" in text


def test_scaffold_from_fixture(tmp_path: Path) -> None:
    result = scaffold_channel(
        tmp_path,
        name="From Fixture",
        from_xml=SAMPLE,
        channel_id="22222222-2222-2222-2222-222222222222",
    )
    assert result["ok"] is True
    channel_dir = Path(result["path"])
    assert channel_dir.is_dir()
    assert (channel_dir / ".mirth_base.xml").is_file()
    assert (channel_dir / "channel.meta.json").is_file()
    meta = json.loads((channel_dir / "channel.meta.json").read_text(encoding="utf-8"))
    assert meta["id"] == "22222222-2222-2222-2222-222222222222"
    assert meta["name"] == "From Fixture"
    # Round-trip compile must succeed (patch base is real channel XML).
    compiled = XmlEngine().compile_channel(channel_dir)
    assert b"<name>From Fixture</name>" in compiled


def test_scaffold_from_channel_dir(tmp_path: Path) -> None:
    first = scaffold_channel(
        tmp_path,
        name="Base Clone",
        from_xml="sample_channel.xml",
    )
    second = scaffold_channel(
        tmp_path,
        name="Child Clone",
        from_channel_dir=Path(first["path"]).name,
        channel_id="33333333-3333-3333-3333-333333333333",
    )
    assert Path(second["path"]).is_dir()
    meta = json.loads(
        (Path(second["path"]) / "channel.meta.json").read_text(encoding="utf-8")
    )
    assert meta["name"] == "Child Clone"
    assert meta["id"] == "33333333-3333-3333-3333-333333333333"


def test_scaffold_refuses_overwrite_by_default(tmp_path: Path) -> None:
    first = scaffold_channel(
        tmp_path,
        name="Same Name",
        from_xml=SAMPLE,
        channel_id="55555555-5555-5555-5555-555555555555",
    )
    with pytest.raises(FileExistsError):
        scaffold_channel(
            tmp_path,
            name="Same Name",
            from_xml=SAMPLE,
            channel_id="55555555-5555-5555-5555-555555555555",
        )
    again = scaffold_channel(
        tmp_path,
        name="Same Name",
        from_xml=SAMPLE,
        channel_id="55555555-5555-5555-5555-555555555555",
        overwrite=True,
    )
    assert again["path"] == first["path"]


def test_cli_scaffold_from_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    monkeypatch.setenv("MIRTHCRAFT_WORKSPACE", str(tmp_path))
    code = main(
        [
            "scaffold",
            "--name",
            "CLI Scaffold",
            "--from-xml",
            str(SAMPLE),
            "--channel-id",
            "44444444-4444-4444-4444-444444444444",
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["channel_name"] == "CLI Scaffold"
    assert (Path(payload["path"]) / "scripts" / "deploy.js").is_file()

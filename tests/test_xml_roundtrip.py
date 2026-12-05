from __future__ import annotations

from pathlib import Path

from mirthcraft.core.xml_engine import XmlEngine

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "sample_channel.xml"


def test_decompile_creates_workspace_layout(tmp_path: Path) -> None:
    engine = XmlEngine()
    xml = FIXTURE.read_text(encoding="utf-8")
    channel_dir = engine.decompile_channel(xml, tmp_path)

    assert (channel_dir / ".mirth_base.xml").exists()
    assert (channel_dir / "channel.meta.json").exists()
    assert (channel_dir / "scripts" / "deploy.js").read_text(encoding="utf-8")
    assert "deploy sample" in (channel_dir / "scripts" / "deploy.js").read_text(encoding="utf-8")
    assert (channel_dir / "scripts" / "source_transformer" / "steps.json").exists()
    assert not (channel_dir / "scripts" / "source_transformer.js").exists()
    dest = next((channel_dir / "scripts" / "destinations").iterdir())
    assert (dest / "transformer" / "steps.json").exists()
    assert not (dest / "transformer.js").exists()
    assert (dest / "connector.json").exists()


def test_pull_preserves_base_xml_bytes(tmp_path: Path) -> None:
    engine = XmlEngine()
    xml = FIXTURE.read_text(encoding="utf-8")
    assert engine.roundtrip_identical(xml, tmp_path) is True

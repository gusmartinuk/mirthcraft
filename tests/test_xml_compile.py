from __future__ import annotations

from pathlib import Path

from mirthcraft.core.xml_engine import XmlEngine, collect_editable_scripts
from mirthcraft.core.xml_safe import fromstring_safe, local_name

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "tests" / "fixtures" / "sample_channel.xml"
OIELAB = ROOT / "tests" / "fixtures" / "oielab-hl7-adt-mllp.xml"


def test_compile_roundtrip_scripts_sample(tmp_path: Path) -> None:
    engine = XmlEngine()
    assert engine.roundtrip_scripts_identical(SAMPLE.read_bytes(), tmp_path) is True


def test_compile_roundtrip_scripts_oielab(tmp_path: Path) -> None:
    engine = XmlEngine()
    assert engine.roundtrip_scripts_identical(OIELAB.read_bytes(), tmp_path) is True


def test_compile_applies_deploy_script_edit(tmp_path: Path) -> None:
    engine = XmlEngine()
    channel_dir = engine.decompile_channel(SAMPLE.read_bytes(), tmp_path)
    deploy = channel_dir / "scripts" / "deploy.js"
    deploy.write_text("logger.info('patched-by-test');\n", encoding="utf-8")
    compiled = engine.compile_channel(channel_dir)
    root = fromstring_safe(compiled)
    texts = [
        (elem.text or "")
        for elem in root.iter()
        if local_name(elem.tag) == "deployScript"
    ]
    assert any("patched-by-test" in t for t in texts)


def test_compile_applies_transformer_step_edit(tmp_path: Path) -> None:
    engine = XmlEngine()
    channel_dir = engine.decompile_channel(SAMPLE.read_bytes(), tmp_path)
    step_files = list((channel_dir / "scripts" / "source_transformer").glob("*.js"))
    assert step_files
    step_files[0].write_text("channelMap.put('msgType', 'PATCHED');\n", encoding="utf-8")
    compiled = engine.compile_channel(channel_dir)
    assert b"PATCHED" in compiled


def test_collect_editable_scripts_keys(tmp_path: Path) -> None:
    engine = XmlEngine()
    channel_dir = engine.decompile_channel(SAMPLE.read_bytes(), tmp_path)
    scripts = collect_editable_scripts(channel_dir)
    assert "deploy.js" in scripts
    assert any("source_transformer" in key for key in scripts)

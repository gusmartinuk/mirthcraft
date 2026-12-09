from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from mirthcraft.core.xml_engine import XmlEngine, _fs_path, slugify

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


def test_long_channel_destination_and_step_names_stay_windows_safe_and_roundtrip(
    tmp_path: Path,
) -> None:
    """Long channel/destination/filter-rule names are deterministically bounded for Windows."""
    long_channel = "Synthetic Enterprise Clinical Integration Inbound ADT Feed Production v4"
    long_dest = "Destination 04 Encounter Filter And Routing Validation Pipeline"
    long_rule_a = (
        "Accept message if msg['MSH']['MSH.9']['MSH.9.2'].toString() equals "
        "'A01' or 'A02' or 'A03' or 'A05' or 'A12' or 'A13' or 'A38' or 'A45' or 'A50'"
    )
    long_rule_b = (
        "Accept message if msg['MSH']['MSH.9']['MSH.9.2'].toString() equals "
        "'A01' or 'A02' or 'A03' or 'A05' or 'A12' or 'A13' or 'A38' or 'A45' or 'A99'"
    )
    long_js_step = (
        "Map patient encounter identifier and normalize HL7 segment values "
        "across multiple inbound message event types with fallback defaults"
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.5.2">
  <id>11111111-2222-3333-4444-555555555555</id>
  <name>{long_channel}</name>
  <revision>7</revision>
  <sourceConnector>
    <transportName>TCP Listener</transportName>
    <mode>SOURCE</mode>
    <enabled>true</enabled>
    <filter><elements/></filter>
    <transformer><elements/></transformer>
  </sourceConnector>
  <destinationConnectors>
    <connector>
      <name>{long_dest}</name>
      <transportName>Channel Writer</transportName>
      <mode>DESTINATION</mode>
      <enabled>true</enabled>
      <filter>
        <elements>
          <com.mirth.connect.plugins.rulebuilder.RuleBuilderRule>
            <name>{long_rule_a}</name>
            <enabled>true</enabled>
            <field>msg['MSH']['MSH.9']['MSH.9.2'].toString()</field>
          </com.mirth.connect.plugins.rulebuilder.RuleBuilderRule>
          <com.mirth.connect.plugins.rulebuilder.RuleBuilderRule>
            <name>{long_rule_b}</name>
            <enabled>true</enabled>
            <field>msg['MSH']['MSH.9']['MSH.9.2'].toString()</field>
          </com.mirth.connect.plugins.rulebuilder.RuleBuilderRule>
        </elements>
      </filter>
      <transformer>
        <elements>
          <com.mirth.connect.plugins.javascriptstep.JavaScriptStep>
            <name>{long_js_step}</name>
            <enabled>true</enabled>
            <script>var ok = true;</script>
          </com.mirth.connect.plugins.javascriptstep.JavaScriptStep>
        </elements>
      </transformer>
      <responseTransformer><elements/></responseTransformer>
    </connector>
  </destinationConnectors>
</channel>
"""
    engine = XmlEngine()
    channel_dir = engine.decompile_channel(xml, tmp_path)

    # Every relative path under workspace root stays comfortably below Windows MAX_PATH budget
    for file_path in channel_dir.rglob("*"):
        if file_path.is_file():
            rel = str(file_path.relative_to(tmp_path))
            assert len(rel) < 190, f"Relative path too long ({len(rel)} chars): {rel}"

    # Two long rules with identical 80-char prefixes get distinct hashed filenames
    dest_dir = next((channel_dir / "scripts" / "destinations").iterdir())
    filter_manifest = json.loads((dest_dir / "filter" / "steps.json").read_text(encoding="utf-8"))
    files = [s["file"] for s in filter_manifest["steps"]]
    assert len(files) == 2
    assert files[0] != files[1]
    assert files[0].endswith(".json")
    assert files[1].endswith(".json")

    # Editing the truncated JS step file compiles cleanly back into XML
    tf_manifest = json.loads((dest_dir / "transformer" / "steps.json").read_text(encoding="utf-8"))
    js_file = dest_dir / "transformer" / tf_manifest["steps"][0]["file"]
    js_file.write_text("var ok = 'updated';", encoding="utf-8")
    compiled = engine.compile_channel(channel_dir)
    assert b"var ok = 'updated';" in compiled

    # Unmodified script roundtrip is identical
    assert engine.roundtrip_scripts_identical(xml, tmp_path / "rt") is True


def test_slugify_bounded_is_deterministic_and_collision_resistant() -> None:
    s1 = slugify("a" * 60 + "-one", max_len=40)
    s2 = slugify("a" * 60 + "-two", max_len=40)
    assert len(s1) <= 40
    assert len(s2) <= 40
    assert s1 != s2
    assert s1 == slugify("a" * 60 + "-one", max_len=40)
    assert slugify("short-name", max_len=40) == "short-name"


def test_fs_path_adds_windows_extended_prefix_when_long(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "name", "nt")
    short_p = Path("/tmp/short.txt")
    assert _fs_path(short_p) == short_p

    long_p = Path("/" + "/".join(["segment1234567890"] * 18) + "/file.json")
    win_p = _fs_path(long_p)
    assert str(win_p).startswith("\\\\?\\")

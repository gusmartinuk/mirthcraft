from __future__ import annotations

from pathlib import Path

from mirthcraft.core.topology import TopologyBuilder
from mirthcraft.core.xml_engine import XmlEngine

ROOT = Path(__file__).resolve().parents[1]
OIELAB = ROOT / "tests" / "fixtures" / "oielab-hl7-adt-mllp.xml"


def test_oielab_fixture_decompiles_with_steps(tmp_path: Path) -> None:
    engine = XmlEngine()
    xml = OIELAB.read_bytes()
    channel_dir = engine.decompile_channel(xml, tmp_path)
    assert (channel_dir / ".mirth_base.xml").read_bytes() == xml
    assert (channel_dir / "channel.meta.json").exists()
    # Per-step layout (ADR-0007 Option A)
    assert (channel_dir / "scripts" / "source_transformer" / "steps.json").exists()
    dest_dirs = list((channel_dir / "scripts" / "destinations").iterdir())
    assert dest_dirs
    assert (dest_dirs[0] / "transformer" / "steps.json").exists()
    assert (dest_dirs[0] / "connector.json").exists()


def test_oielab_topology_extracts_socket_endpoint() -> None:
    xml = OIELAB.read_text(encoding="utf-8")
    graph = TopologyBuilder().build_from_channel_xml(
        {"ca3ba3d7-9188-45ee-a230-4c2a7af2a12e": xml}
    )
    assert graph["nodes"][0]["name"] == "oielab-hl7-adt-mllp"
    sockets = [e for e in graph["external_endpoints"] if e["type"] == "socket"]
    assert any(":6661" in e["value"] or e["value"].endswith("6661") for e in sockets)

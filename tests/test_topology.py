from __future__ import annotations

from pathlib import Path

from mirthcraft.core.topology import TopologyBuilder

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "sample_channel.xml"


def test_topology_extracts_config_map_keys() -> None:
    xml = FIXTURE.read_text(encoding="utf-8")
    graph = TopologyBuilder().build_from_channel_xml(
        {"11111111-1111-1111-1111-111111111111": xml}
    )
    assert graph["nodes"][0]["name"] == "Sample ADT Inbound"
    assert "outputPath" in graph["configuration_map_keys"]

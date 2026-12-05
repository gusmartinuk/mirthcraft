"""Offline wheel demo walkthrough (`mirthcraft demo`)."""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Any

from mirthcraft.config import bundled_config_dir
from mirthcraft.core.paths import bundled_demo_dir
from mirthcraft.core.topology import TopologyBuilder
from mirthcraft.core.xml_engine import XmlEngine
from mirthcraft.tools.authoring import diff_channel
from mirthcraft.tools.workspace import validate_workspace


def run_demo(
    *,
    out: Path | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """Copy bundled fixtures and run decompile → validate → topology → diff → compile."""
    demo_src = bundled_demo_dir()
    channel_xml = demo_src / "sample_channel.xml"
    hl7 = demo_src / "sample_adt_a01.hl7"
    if not channel_xml.is_file() or not hl7.is_file():
        raise FileNotFoundError(f"Bundled demo fixtures missing under {demo_src}")

    out_dir = (out or Path("mirthcraft-demo")).expanduser().resolve()
    if out_dir.exists() and any(out_dir.iterdir()) and not force:
        raise FileExistsError(
            f"Demo output exists: {out_dir} (pass --force to overwrite)"
        )
    if out_dir.exists() and force:
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    fixtures_dir = out_dir / "fixtures"
    fixtures_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(channel_xml, fixtures_dir / "sample_channel.xml")
    shutil.copy2(hl7, fixtures_dir / "sample_adt_a01.hl7")

    workspace = out_dir / "workspace"
    workspace.mkdir(parents=True, exist_ok=True)

    engine = XmlEngine()
    channel_dir = engine.decompile_channel(
        (fixtures_dir / "sample_channel.xml").read_bytes(), workspace
    ).resolve()

    scripts_dir = channel_dir / "scripts"
    script_path = None
    if scripts_dir.is_dir():
        js_files = sorted(scripts_dir.glob("*.js"))
        script_path = js_files[0] if js_files else None
    if script_path is not None and script_path.is_file():
        original = script_path.read_text(encoding="utf-8")
        script_path.write_text(
            original.rstrip() + "\n// mirthcraft demo tweak\n",
            encoding="utf-8",
        )

    # Offline demo must not depend on environments.yaml / active target.
    standards = bundled_config_dir() / "coding_standards.yaml"
    validate = validate_workspace(workspace, standards_path=standards)

    base_xml = channel_dir / ".mirth_base.xml"
    topo = TopologyBuilder().build_from_channel_xml(
        {"demo": base_xml.read_text(encoding="utf-8")}
    )
    topo_summary = {
        "channel_count": len(topo.get("channels") or topo.get("nodes") or []),
        "keys": sorted(topo.keys()),
    }

    rel = str(channel_dir.relative_to(workspace))

    async def _diff() -> dict[str, Any]:
        result = await diff_channel(
            None,
            workspace,
            channel_dir=rel,
            against_server=False,
        )
        return result.as_dict()

    diff_result = asyncio.run(_diff())
    compiled = engine.compile_channel(channel_dir)
    ok = bool(validate.get("ok")) and bool(diff_result.get("ok")) and len(compiled) > 0

    return {
        "ok": ok,
        "out": str(out_dir),
        "channel_dir": str(channel_dir),
        "fixtures": {
            "channel_xml": str(fixtures_dir / "sample_channel.xml"),
            "hl7": str(fixtures_dir / "sample_adt_a01.hl7"),
        },
        "validate": validate,
        "topology": topo_summary,
        "diff": diff_result,
        "compile_bytes": len(compiled),
        "next_steps": [
            "mirthcraft init  # connect a real Mirth/OIE server",
            "mirthcraft doctor",
            'MCP: {"command":"uvx","args":["mirthcraft","serve"]}',
        ],
    }


def format_demo_text(result: dict[str, Any]) -> str:
    lines = [
        "mirthcraft demo — offline walkthrough",
        f"  out:         {result.get('out')}",
        f"  channel_dir: {result.get('channel_dir')}",
        f"  validate_ok: {(result.get('validate') or {}).get('ok')}",
        f"  diff_identical: {(result.get('diff') or {}).get('identical')}",
        f"  compile:     {result.get('compile_bytes')} bytes",
        "",
        "Steps completed: decompile → validate → topology → diff/base → compile",
        "",
        "Next:",
    ]
    for step in result.get("next_steps") or []:
        lines.append(f"  - {step}")
    return "\n".join(lines)

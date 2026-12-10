"""Guardrail test: ensure every registered MCP tool and built-in workflow is documented."""

from __future__ import annotations

from pathlib import Path

from mirthcraft.config import REGISTERED_TOOLS
from mirthcraft.core.workflows import WorkflowStore

ROOT = Path(__file__).resolve().parents[1]
REF_DIR = ROOT / "docs" / "reference"


def test_every_mcp_tool_is_documented_in_reference_book() -> None:
    expected_tools = set(REGISTERED_TOOLS) | {"list_targets"}
    combined_ref = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(REF_DIR.glob("*.md"))
    )
    missing = [
        tool for tool in sorted(expected_tools) if f"## `{tool}`" not in combined_ref
    ]
    assert not missing, f"MCP tools missing from docs/reference/*.md: {missing}"


def test_every_builtin_workflow_is_documented_in_workflows_reference(tmp_path: Path) -> None:
    wf_doc = (REF_DIR / "workflows.md").read_text(encoding="utf-8")
    store = WorkflowStore(tmp_path)
    missing_codes = [w.code for w in store.list_all() if f"`{w.code}`" not in wf_doc]
    missing_ids = [w.id for w in store.list_all() if f"`{w.id}`" not in wf_doc]
    assert not missing_codes, f"Workflow codes missing from workflows.md: {missing_codes}"
    assert not missing_ids, f"Workflow IDs missing from workflows.md: {missing_ids}"


def test_llms_txt_files_exist_and_cover_reference_book() -> None:
    llms_txt = (ROOT / "docs" / "llms.txt").read_text(encoding="utf-8")
    llms_full = (ROOT / "docs" / "llms-full.txt").read_text(encoding="utf-8")
    assert "MirthCraft" in llms_txt
    assert "llms-full.txt" in llms_txt
    assert "get_connection_map" in llms_full
    assert "analyze_impact" in llms_full
    assert "synthesize_test_message" in llms_full

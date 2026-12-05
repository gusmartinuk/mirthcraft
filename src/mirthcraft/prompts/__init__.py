"""MCP prompt templates for common MirthCraft agent workflows."""

from __future__ import annotations

from typing import Any

from mcp.server.mcpserver import MCPServer


def register_prompts(mcp: MCPServer[Any]) -> None:
    """Register Phase 3 workflow prompts on the MCP server."""

    @mcp.prompt(
        name="full_flow_code_review",
        title="Full-flow channel code review",
        description=(
            "Guided DEV workflow: validate → diff → dry-run push → optional MLLP test "
            "for a workspace channel."
        ),
    )
    def full_flow_code_review(channel_dir: str) -> str:
        return (
            "You are reviewing a Mirth/OIE channel in the MirthCraft workspace.\n\n"
            f"Channel directory / slug: `{channel_dir}`\n\n"
            "Follow this safe order (do not skip lint/diff before any live mutation):\n"
            "1. Call `validate_workspace` and fix every lint **error** before continuing.\n"
            "2. Call `diff_channel` with this channel (prefer `against_server=true` on DEV).\n"
            "3. Summarize script changes; flag PHI risk, hardcoded hosts, Rhino-unsafe JS.\n"
            "4. Call `push_channel` with `dry_run=true` only. Do **not** set dry_run=false "
            "unless the operator explicitly asks to apply.\n"
            "5. If scenarios exist, call `run_test_scenario` against an allowlisted host/port.\n"
            "6. Report findings with concrete file paths under the channel scripts tree.\n\n"
            "Rules: never invent XStream XML; patch via `.mirth_base.xml` + per-step files. "
            "Never return unredacted message payloads. PROD must never receive write tools."
        )

    @mcp.prompt(
        name="investigate_channel_errors",
        title="Investigate channel errors",
        description="Guided diagnostics workflow using redacted error search and message traces.",
    )
    def investigate_channel_errors(channel_id: str = "") -> str:
        channel_hint = (
            f"Focus on channel_id `{channel_id}`.\n"
            if channel_id.strip()
            else "Ask which channel_id to focus on if not obvious from topology.\n"
        )
        return (
            "Investigate Mirth/OIE channel failures with MirthCraft diagnostics tools.\n\n"
            f"{channel_hint}"
            "Workflow:\n"
            "1. `get_channel_stats` for recent error/filtered counts.\n"
            "2. `search_error_messages` (results are redacted — do not ask to disable redaction).\n"
            "3. Pick a message id and call `get_message_trace` for connector-level detail.\n"
            "4. Optionally `get_channel_topology` to understand source/destination endpoints.\n"
            "5. Propose a root cause and a workspace fix plan (scripts / connector.json), "
            "then use `full_flow_code_review` before any push.\n\n"
            "Never paste raw PHI. Treat redacted tokens as intentional."
        )

    @mcp.prompt(
        name="safe_channel_change",
        title="Safe channel change",
        description="Author a scoped channel change with lint gate and dry-run push.",
    )
    def safe_channel_change(channel_dir: str, change_goal: str) -> str:
        return (
            "Implement a scoped Mirth/OIE channel change using MirthCraft.\n\n"
            f"Channel: `{channel_dir}`\n"
            f"Goal: {change_goal}\n\n"
            "Constraints:\n"
            "- Edit only per-step JS/JSON and channel scripts under the channel directory.\n"
            "- Do not edit `.mirth_base.xml` by hand; compile/push patches it.\n"
            "- Do not create convenience concatenated transformer `.js` views.\n"
            "- Keep changes minimal and reversible.\n\n"
            "Steps:\n"
            "1. Read relevant scripts / `steps.json` / `connector.json`.\n"
            "2. Apply the change.\n"
            "3. `validate_workspace` → fix errors.\n"
            "4. `diff_channel` to confirm intended deltas.\n"
            "5. `push_channel` with `dry_run=true`; stop for operator approval before apply.\n"
        )

    @mcp.prompt(
        name="prepare_release_review",
        title="Prepare PROD release review",
        description=(
            "Offline DEV vs PROD tree review using prepare_prod_release "
            "(no second live PROD session)."
        ),
    )
    def prepare_release_review(prod_tree: str, channel_id: str = "") -> str:
        channel_line = (
            f"- Limit to channel_id `{channel_id}` when calling the tool.\n"
            if channel_id.strip()
            else "- Compare all channels unless the operator narrows scope.\n"
        )
        return (
            "Prepare a PROD release review with MirthCraft zero-trust isolation.\n\n"
            f"Offline PROD tree path: `{prod_tree}`\n\n"
            "Important: do **not** open a second live Mirth session to PROD from this process. "
            "The PROD artifacts must already be on disk (separate PROD-locked pull or backup).\n\n"
            "Steps:\n"
            "1. Confirm the path is a pull workspace (`channels/<slug>/`) or an "
            "`export_backup` directory (`channels/*.xml` + `backup.meta.json`).\n"
            "2. Call `prepare_prod_release` with that `prod_tree`.\n"
            f"{channel_line}"
            "3. Summarize channels/templates that are `dev_only`, `prod_only`, or have "
            "script changes.\n"
            "4. For each mismatch, map to workspace files and recommend merge/rollback steps.\n"
            "5. Do not push/deploy to PROD from this session.\n"
        )

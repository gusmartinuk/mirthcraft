"""Tests for MC-149: Workflow catalog (Menu A + MCP Prompts B + Control Center UI C)."""

from __future__ import annotations

from pathlib import Path

import pytest
from starlette.testclient import TestClient

from mirthcraft.core.control_center import CSRF_HEADER, create_control_center_app
from mirthcraft.core.hub_mcp import create_hub_mcp_server
from mirthcraft.core.workflows import WorkflowStore


def test_workflow_store_builtins_custom_crud_and_reset(tmp_path: Path) -> None:
    store = WorkflowStore(tmp_path)
    items = store.list_all()
    codes = {w.code for w in items}
    assert {"1A", "1B", "1C", "2A", "3A", "3B", "3C", "4A", "4B", "4C"}.issubset(codes)

    # Menu tree (no code) and guided lookup by short code or slug id
    tree = store.menu_payload()
    assert tree["ok"] is True
    assert "1. Discovery & Inventory" in tree["groups"]

    one_b = store.menu_payload("1b")
    assert one_b["ok"] is True
    assert one_b["workflow"]["id"] == "mirth-connection-map"
    assert len(one_b["workflow"]["questions"]) >= 2

    missing = store.menu_payload("9Z")
    assert missing["ok"] is False

    # Create custom workflow 5A
    created = store.upsert(
        {
            "id": "custom-sftp-check",
            "code": "5A",
            "title": "Nightly SFTP Audit",
            "description": "Check all SFTP writers.",
            "prompt_template": "Check SFTP writers on {target}.",
            "fields": [{"name": "target", "label": "Server", "kind": "server"}],
        }
    )
    assert created.builtin is False
    assert created.customized is True
    assert store.render_prompt("5A", {"target": "oielab"}) == "Check SFTP writers on oielab."

    # Duplicate code rejected
    with pytest.raises(ValueError, match="already used"):
        store.upsert(
            {
                "id": "another-custom",
                "code": "5A",
                "title": "Duplicate",
                "prompt_template": "Hi",
            }
        )

    # Override built-in 1B, then reset to default
    edited = store.upsert(
        {
            "id": "mirth-connection-map",
            "code": "1B",
            "title": "My Custom Connection Map",
            "prompt_template": "Custom map on {target}",
        }
    )
    assert edited.builtin is True
    assert edited.customized is True
    assert store.get("1B") is not None
    assert store.get("1B").title == "My Custom Connection Map"  # type: ignore[union-attr]

    reset = store.delete_or_reset("mirth-connection-map")
    assert reset["action"] == "reset"
    assert store.get("1B").customized is False  # type: ignore[union-attr]

    # Delete custom workflow
    deleted = store.delete_or_reset("custom-sftp-check")
    assert deleted["action"] == "deleted"
    assert store.get("5A") is None


async def test_hub_mcp_registers_menu_tool_and_native_prompts(tmp_path: Path) -> None:
    _, state = create_control_center_app(home_dir=tmp_path)
    mcp = create_hub_mcp_server(state.hub)

    # Even while vault is locked, mirthcraft_menu is advertised alongside list_targets
    locked_tools = {t.name for t in await mcp.list_tools()}
    assert "list_targets" in locked_tools
    assert "mirthcraft_menu" in locked_tools

    # Native MCP Prompts are registered for every workflow
    prompts = await mcp.list_prompts()
    prompt_names = {p.name for p in prompts}
    assert "mirth-connection-map" in prompt_names
    assert "mirth-debug-errors" in prompt_names
    assert "mirth-migrate-channel" in prompt_names

    rendered = await mcp.get_prompt(
        "mirth-connection-map", {"target": "dev", "details": "FTP only"}
    )
    assert hasattr(rendered, "messages")
    text = " ".join(
        str(m.content.text) for m in rendered.messages if hasattr(m.content, "text")
    )
    assert "get_connection_map" in text
    assert "FTP only" in text


def test_control_center_workflow_admin_endpoints_and_csrf(tmp_path: Path) -> None:
    app, state = create_control_center_app(home_dir=tmp_path)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        # Unauthenticated admin blocked
        assert client.get("/api/admin/workflows").status_code == 401

        r_login = client.get(f"/?token={state.launch_token}", follow_redirects=False)
        assert r_login.status_code == 302
        hdrs = {CSRF_HEADER: state.csrf_token}

        # GET workflows
        r_list = client.get("/api/admin/workflows")
        assert r_list.status_code == 200
        assert len(r_list.json()["workflows"]) >= 10

        # POST without CSRF blocked
        assert (
            client.post(
                "/api/admin/workflows",
                json={"id": "my-wf", "code": "5A", "title": "T", "prompt_template": "P"},
            ).status_code
            == 403
        )

        # POST with CSRF succeeds
        r_save = client.post(
            "/api/admin/workflows",
            json={
                "id": "my-wf",
                "code": "5A",
                "title": "My Custom Audit",
                "prompt_template": "Run audit on {target}",
            },
            headers=hdrs,
        )
        assert r_save.status_code == 200
        assert r_save.json()["workflow"]["code"] == "5A"

        # DELETE with CSRF succeeds
        r_del = client.delete("/api/admin/workflows/my-wf", headers=hdrs)
        assert r_del.status_code == 200
        assert r_del.json()["action"] == "deleted"

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from mirthcraft.server import create_mcp_server


def test_prod_server_omits_write_tools(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "prod")
    monkeypatch.delenv("MIRTHCRAFT_VERIFY_SSL", raising=False)
    settings = settings_factory(target="prod")
    server = create_mcp_server(settings)
    tools = asyncio.run(server.list_tools())
    names = {tool.name for tool in tools}
    assert "list_channels" in names
    assert "search_server_events" in names
    assert "list_messages" in names
    assert "count_messages" in names
    assert "search_server_logs" not in names  # PROD opt-in via allow_server_logs
    assert "pull_channels" in names
    assert "validate_workspace" in names
    assert "scaffold_channel" in names
    assert "diff_channel" in names
    assert "prepare_prod_release" in names
    assert "search_workspace" in names
    assert "audit_certificates" in names
    assert "audit_ssl_posture" in names
    assert "plan_certificate_rotation" in names
    assert "push_channel" not in names
    assert "push_code_template" not in names
    assert "push_global_scripts" not in names
    assert "deploy_channels" not in names
    assert "control_channel" not in names
    assert "run_test_scenario" not in names
    assert "apply_certificate_rotation" not in names


def test_dev_server_registers_discovery(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    settings = settings_factory(target="dev")
    server = create_mcp_server(settings)
    tools = asyncio.run(server.list_tools())
    names = {tool.name for tool in tools}
    assert "get_server_info" in names
    assert "search_server_events" in names
    assert "list_messages" in names
    assert "count_messages" in names
    assert "search_server_logs" in names
    assert "export_backup" in names
    assert "validate_workspace" in names
    assert "diff_channel" in names
    assert "push_channel" in names
    assert "push_code_template" in names
    assert "push_global_scripts" in names
    assert "deploy_channels" in names
    assert "control_channel" in names
    assert "run_test_scenario" in names
    assert "pull_code_templates" in names
    assert "pull_global_scripts" in names
    assert "prepare_prod_release" in names
    assert "search_workspace" in names
    assert "audit_certificates" in names
    assert "audit_ssl_posture" in names
    assert "plan_certificate_rotation" in names
    assert "apply_certificate_rotation" in names


def test_test_profile_omits_push(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "test")
    settings = settings_factory(target="test")
    server = create_mcp_server(settings)
    names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert "pull_channels" in names
    assert "validate_workspace" in names
    assert "diff_channel" in names
    assert "prepare_prod_release" not in names
    assert "push_channel" not in names
    assert "push_code_template" not in names
    assert "deploy_channels" not in names
    assert "control_channel" not in names
    assert "apply_certificate_rotation" not in names
    assert "run_test_scenario" in names
    assert "search_workspace" in names
    assert "audit_certificates" in names
    assert "audit_ssl_posture" in names
    assert "plan_certificate_rotation" in names

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from mirthcraft.config import Settings
from mirthcraft.server import create_mcp_server


def test_prod_server_omits_write_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "prod")
    monkeypatch.delenv("MIRTHCRAFT_VERIFY_SSL", raising=False)
    settings = Settings(
        target="prod",
        workspace=tmp_path / "workspace",
        audit_dir=tmp_path / "audit",
        _env_file=None,
    )
    server = create_mcp_server(settings)
    tools = asyncio.run(server.list_tools())
    names = {tool.name for tool in tools}
    assert "list_channels" in names
    assert "pull_channels" in names
    assert "validate_workspace" in names
    assert "push_channel" not in names
    assert "push_code_template" not in names
    assert "deploy_channels" not in names
    assert "control_channel" not in names
    assert "run_test_scenario" not in names


def test_dev_server_registers_discovery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    settings = Settings(
        target="dev",
        workspace=tmp_path / "workspace",
        audit_dir=tmp_path / "audit",
        _env_file=None,
    )
    server = create_mcp_server(settings)
    tools = asyncio.run(server.list_tools())
    names = {tool.name for tool in tools}
    assert "get_server_info" in names
    assert "export_backup" in names
    assert "validate_workspace" in names
    assert "push_channel" in names
    assert "push_code_template" in names
    assert "deploy_channels" in names
    assert "control_channel" in names
    assert "run_test_scenario" in names
    assert "pull_code_templates" in names


def test_test_profile_omits_push(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "test")
    settings = Settings(
        target="test",
        workspace=tmp_path / "workspace",
        audit_dir=tmp_path / "audit",
        _env_file=None,
    )
    server = create_mcp_server(settings)
    names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert "pull_channels" in names
    assert "validate_workspace" in names
    assert "push_channel" not in names
    assert "push_code_template" not in names
    assert "deploy_channels" not in names
    assert "control_channel" not in names
    assert "run_test_scenario" in names

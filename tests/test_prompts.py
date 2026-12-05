from __future__ import annotations

import asyncio
from typing import Any

import pytest

from mirthcraft.server import create_mcp_server

EXPECTED_PROMPTS = {
    "full_flow_code_review",
    "investigate_channel_errors",
    "safe_channel_change",
    "prepare_release_review",
}


def test_prompts_registered_on_all_profiles(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    for target in ("dev", "test", "prod"):
        monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
        monkeypatch.setenv("MIRTHCRAFT_TARGET", target)
        if target == "prod":
            monkeypatch.delenv("MIRTHCRAFT_VERIFY_SSL", raising=False)
        settings = settings_factory(target=target)
        server = create_mcp_server(settings)
        names = {p.name for p in asyncio.run(server.list_prompts())}
        assert names >= EXPECTED_PROMPTS


def test_full_flow_prompt_renders(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    server = create_mcp_server(settings_factory(target="dev"))
    result = asyncio.run(
        server.get_prompt("full_flow_code_review", {"channel_dir": "demo-channel"})
    )
    messages = getattr(result, "messages", None)
    assert messages is not None and len(messages) >= 1
    content = messages[0].content
    assert getattr(content, "type", None) == "text"
    text = getattr(content, "text", "")
    assert "demo-channel" in text
    assert "validate_workspace" in text
    assert "dry_run=true" in text

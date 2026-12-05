from __future__ import annotations

from typing import Any

import pytest

from mirthcraft.cli import main
from mirthcraft.server import create_mcp_server


def test_streamable_http_app_builds(
    settings_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    server = create_mcp_server(settings_factory(target="dev"))
    app = server.streamable_http_app(streamable_http_path="/mcp")
    assert app is not None
    # MCP streamable HTTP app exposes routes for the MCP path.
    paths = {getattr(route, "path", None) for route in app.routes}
    assert any(path and "/mcp" in path for path in paths)


def test_cli_rejects_unknown_transport() -> None:
    with pytest.raises(SystemExit) as exc:
        main(["serve", "--transport", "not-a-transport"])
    assert exc.value.code == 2

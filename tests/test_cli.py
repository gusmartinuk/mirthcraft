from __future__ import annotations

import pytest

from mirthcraft.cli import main


def test_cli_info_json(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    code = main(["info", "--json"])
    assert code == 0
    out = capsys.readouterr().out
    assert '"registered_tools"' in out
    registered_block = out.split('"registered_tools"')[1].split("]")[0]
    assert "push_channel" in registered_block
    assert "diff_channel" in registered_block
    assert "deploy_channels" in registered_block
    assert "run_test_scenario" in registered_block

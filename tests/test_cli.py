from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from mirthcraft.cli import main
from mirthcraft.core.xml_engine import XmlEngine

SAMPLE = Path(__file__).resolve().parent / "fixtures" / "sample_channel.xml"


def test_module_entry_version() -> None:
    """`python -m mirthcraft` must work for PyPI / MCP hosts without PATH scripts."""
    proc = subprocess.run(
        [sys.executable, "-m", "mirthcraft", "--version"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
    assert "mirthcraft" in proc.stdout.lower() or "0." in proc.stdout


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


def test_cli_target_flag_overrides_env(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    code = main(["--target", "mirth_oss", "info", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["target"] == "mirth_oss"


def test_cli_help_lists_parity_commands(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for name in ("list-channels", "pull", "backup", "topology", "deploy", "control"):
        assert name in out


def test_cli_deploy_dry_run_no_network(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    code = main(["deploy", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"])
    assert code == 0
    out = capsys.readouterr().out
    assert "dry_run=True" in out
    assert "action=deploy" in out


def test_cli_control_dry_run_no_network(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    code = main(["control", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "start"])
    assert code == 0
    assert "dry_run=True" in capsys.readouterr().out


def test_cli_deploy_apply_denied_on_prod(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "prod")
    code = main(["deploy", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "--apply"])
    assert code == 2
    assert "DEV only" in capsys.readouterr().err


def test_cli_control_apply_denied_on_prod(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "prod")
    code = main(["control", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "stop", "--apply"])
    assert code == 2
    assert "DEV only" in capsys.readouterr().err


def test_cli_topology_from_channel_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    monkeypatch.setenv("MIRTHCRAFT_WORKSPACE", str(tmp_path))
    channel = XmlEngine().decompile_channel(SAMPLE.read_bytes(), tmp_path)
    code = main(["topology", "--channel-dir", str(channel), "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload.get("nodes")
    assert isinstance(payload["nodes"], list)

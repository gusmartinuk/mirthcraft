from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from mirthcraft.cli import main
from mirthcraft.core.paths import bundled_demo_dir
from mirthcraft.tools.demo import run_demo
from mirthcraft.tools.scaffold import scaffold_channel

FORBIDDEN_MARKERS = (
    "password=",
    "BEGIN RSA PRIVATE KEY",
    "AKIA",
)

CURSOR_DEEPLINK_CONFIG_B64 = "eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJtaXJ0aGNyYWZ0Iiwic2VydmUiXX0="


def test_cursor_deeplink_payload() -> None:
    raw = base64.urlsafe_b64decode(CURSOR_DEEPLINK_CONFIG_B64 + "==")
    payload = json.loads(raw.decode("utf-8"))
    assert payload == {"command": "uvx", "args": ["mirthcraft", "serve"]}


def test_bundled_demo_fixtures_are_synthetic() -> None:
    demo = bundled_demo_dir()
    assert (demo / "sample_channel.xml").is_file()
    assert (demo / "sample_adt_a01.hl7").is_file()
    xml = (demo / "sample_channel.xml").read_text(encoding="utf-8")
    hl7 = (demo / "sample_adt_a01.hl7").read_text(encoding="utf-8")
    assert "Synthetic" in xml or "synthetic" in xml.lower() or "Sample" in xml
    assert "DEMO" in hl7
    blob = xml + hl7
    for marker in FORBIDDEN_MARKERS:
        assert marker not in blob


def test_demo_walkthrough(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "demo-out"
    result = run_demo(out=out, force=True)
    assert result["ok"] is True
    assert Path(result["channel_dir"]).is_dir()
    assert (Path(result["channel_dir"]) / ".mirth_base.xml").is_file()
    assert result["compile_bytes"] > 0
    assert result["validate"]["ok"] is True
    assert result["diff"]["identical"] is False  # demo tweak


def test_cli_demo_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "cli-demo"
    code = main(["demo", "--out", str(out), "--force", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True


def test_scaffold_from_bundled_demo_xml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    payload = scaffold_channel(ws, name="SmokeClone", from_xml="sample_channel.xml")
    assert payload["ok"] is True
    assert (Path(payload["path"]) / ".mirth_base.xml").is_file()


def test_demo_works_without_dev_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MC-098: demo must not require environments.yaml target=dev."""
    from mirthcraft.config import user_environments_path, user_home_dir
    from mirthcraft.tools.init_wizard import run_init

    monkeypatch.chdir(tmp_path)
    run_init(
        non_interactive=True,
        profile="staging",
        policy="DEV",
        preset="custom",
        url="https://127.0.0.1:8443",
        password_value="pw",
        insecure=True,
        no_test=True,
    )
    raw = user_environments_path().read_text(encoding="utf-8")
    assert "staging" in raw
    # Ensure no bundled fallback is needed for demo itself.
    assert user_home_dir().joinpath("environments.yaml").is_file()
    result = run_demo(out=tmp_path / "demo-staging", force=True)
    assert result["ok"] is True

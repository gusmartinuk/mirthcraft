from __future__ import annotations

from pathlib import Path

import pytest

from mirthcraft.cli import main
from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.core.paths import ensure_under
from mirthcraft.tools.authoring import resolve_channel_dir
from mirthcraft.tools.testing import assert_allowed_test_host, resolve_scenario_file


def test_ensure_under_blocks_escape(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    with pytest.raises(PermissionError):
        ensure_under(outside, workspace, label="file")


def test_resolve_channel_dir_rejects_outside(tmp_path: Path) -> None:
    workspace = tmp_path / "ws"
    (workspace / "channels").mkdir(parents=True)
    outside = tmp_path / "other"
    outside.mkdir()
    with pytest.raises(FileNotFoundError):
        resolve_channel_dir(workspace, channel_dir=str(outside))


def test_assert_allowed_test_host() -> None:
    assert assert_allowed_test_host("127.0.0.1") == "127.0.0.1"
    with pytest.raises(PermissionError):
        assert_allowed_test_host("evil.example.com")


def test_resolve_scenario_file_under_workspace(tmp_path: Path) -> None:
    channel = tmp_path / "channels" / "demo"
    tests = channel / "tests"
    tests.mkdir(parents=True)
    scenarios = tests / "scenarios.yaml"
    scenarios.write_text("scenarios: []\n", encoding="utf-8")
    path = resolve_scenario_file(tmp_path, channel_dir="demo")
    assert path == scenarios.resolve()


def test_cli_push_apply_denied_on_prod(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "prod")
    monkeypatch.chdir(tmp_path)
    # Minimal config so resolve_active_profile works from foreign CWD via package fallback
    code = main(["push", "missing-channel", "--apply"])
    assert code == 2
    err = capsys.readouterr().err
    assert "DEV only" in err or "policy" in err.lower()


@pytest.mark.asyncio
async def test_mirth_client_blocks_prod_mutation() -> None:
    profile = EnvironmentProfile(
        key="prod",
        display_name="prod",
        base_url="https://mirth.test",
        username="ro",
        password_env="MIRTHCRAFT_PROD_PASSWORD",
        verify_ssl=True,
        policy=PolicyProfile.PROD,
    )
    client = MirthClient(profile, AppDefaults(), password="x")
    with pytest.raises(PermissionError, match="DEV"):
        await client.update_channel("abc", b"<channel/>")
    await client.aclose()

from __future__ import annotations

import json
import os
import shutil
import stat
import sys
from pathlib import Path

import pytest
import yaml

from mirthcraft.cli import main
from mirthcraft.config import (
    Settings,
    resolve_active_profile,
    user_environments_path,
    user_home_dir,
)
from mirthcraft.tools.doctor import run_doctor
from mirthcraft.tools.init_wizard import (
    build_mcp_snippet,
    format_init_text,
    merge_cursor_mcp,
    normalize_profile_key,
    run_init,
)


def test_run_init_api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    home = user_home_dir()
    pw = tmp_path / "in.pass"
    pw.write_text("demo-secret\n", encoding="utf-8")
    result = run_init(
        non_interactive=True,
        profile="dev",
        policy="DEV",
        preset="standard",
        url="https://127.0.0.1:8443",
        password_file=pw,
        no_test=True,
        insecure=True,
    )
    assert result.ok is True
    assert result.config_path == user_environments_path()
    assert result.secret_path is not None and result.secret_path.is_file()
    if os.name == "posix":
        mode = stat.S_IMODE(result.secret_path.stat().st_mode)
        assert mode & 0o077 == 0
    raw = yaml.safe_load(result.config_path.read_text(encoding="utf-8"))
    assert "password" not in raw["profiles"]["dev"]
    assert raw["profiles"]["dev"]["password_file"] == "secrets/dev.pass"
    assert raw["profiles"]["dev"]["base_url"] == "https://127.0.0.1:8443"
    assert (home / "workspace").is_dir()
    snippet = result.mcp_snippet["mcpServers"]["mirthcraft"]
    assert snippet["command"] != "uvx"  # bare name forbidden; use absolute which() path
    assert snippet["args"][-1] == "serve"
    assert "env" not in snippet
    assert result.mcp_snippet.get("_launcher") in {"uvx", "mirthcraft", "python -m"}


def test_init_prod_refuses_insecure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    pw = tmp_path / "in.pass"
    pw.write_text("x\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="PROD"):
        run_init(
            non_interactive=True,
            profile="prod",
            policy="PROD",
            preset="custom",
            url="https://mirth.example.invalid",
            password_file=pw,
            insecure=True,
            no_test=True,
        )


def test_init_preserves_existing_profiles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    home = user_home_dir()
    home.mkdir(parents=True, exist_ok=True)
    cfg = user_environments_path()
    cfg.write_text(
        """
defaults:
  audit_enabled: true
profiles:
  keepme:
    display_name: Keep
    base_url: https://127.0.0.1:9
    password_env: MIRTHCRAFT_KEEPME_PASSWORD
    password_file_env: MIRTHCRAFT_KEEPME_PASSWORD_FILE
    verify_ssl: false
    policy: DEV
""",
        encoding="utf-8",
    )
    pw = tmp_path / "in.pass"
    pw.write_text("x\n", encoding="utf-8")
    run_init(
        non_interactive=True,
        profile="dev",
        password_file=pw,
        no_test=True,
        insecure=True,
    )
    raw = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    assert "keepme" in raw["profiles"]
    assert "dev" in raw["profiles"]


def test_merge_cursor_mcp_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cursor = tmp_path / "mcp.json"
    cursor.write_text(
        json.dumps({"mcpServers": {"other": {"command": "echo"}}}),
        encoding="utf-8",
    )
    path = merge_cursor_mcp(build_mcp_snippet(profile="dev"), cursor_config=cursor)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "other" in data["mcpServers"]
    assert "mirthcraft" in data["mcpServers"]
    baks = list(tmp_path.glob("mcp.json.*.bak"))
    assert baks


def test_cli_init_password_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    pw = tmp_path / "stdin-like.pass"
    pw.write_text("stdin-secret\n", encoding="utf-8")
    code = main(
        [
            "init",
            "--non-interactive",
            "--no-test",
            "--preset",
            "standard",
            "--url",
            "https://127.0.0.1:8443",
            "--insecure",
            "--password-file",
            str(pw),
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert Path(payload["secret_path"]).read_text(encoding="utf-8").strip() == "stdin-secret"


def test_init_password_stdin_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from io import StringIO

    monkeypatch.chdir(tmp_path)
    result = run_init(
        non_interactive=True,
        preset="standard",
        url="https://127.0.0.1:8443",
        password_stdin=True,
        insecure=True,
        no_test=True,
        stdin=StringIO("from-stdin\n"),
    )
    assert result.ok is True
    assert result.secret_path is not None
    assert result.secret_path.read_text(encoding="utf-8").strip() == "from-stdin"


def test_init_rejects_path_traversal_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValueError, match="Invalid profile"):
        run_init(
            non_interactive=True,
            profile="../../escaped",
            password_value="pw",
            insecure=True,
            no_test=True,
        )
    secrets = user_home_dir() / "secrets"
    assert not any(secrets.rglob("escaped.pass")) if secrets.exists() else True
    assert not (tmp_path / "escaped.pass").exists()


def test_init_lowercases_profile_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = run_init(
        non_interactive=True,
        profile="Prod",
        policy="PROD",
        preset="custom",
        url="https://mirth.example.invalid",
        password_value="pw",
        no_test=True,
    )
    assert result.profile == "prod"
    raw = yaml.safe_load(result.config_path.read_text(encoding="utf-8"))
    assert "prod" in raw["profiles"]
    assert "Prod" not in raw["profiles"]
    settings, profile, _ = resolve_active_profile(
        Settings(target="prod", config=result.config_path)
    )
    assert profile.key == "prod"
    assert profile.policy.value == "PROD"
    assert settings.config == result.config_path


def test_init_secrets_dir_mode_and_atomic_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = run_init(
        non_interactive=True,
        profile="dev",
        password_value="pw",
        insecure=True,
        no_test=True,
    )
    secrets = user_home_dir() / "secrets"
    if os.name == "posix":
        assert stat.S_IMODE(secrets.stat().st_mode) & 0o077 == 0
        assert result.secret_path is not None
        assert stat.S_IMODE(result.secret_path.stat().st_mode) & 0o077 == 0


def test_init_doctor_uses_written_config_not_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MC-097: post-init doctor must load ~/.mirthcraft even if CWD has ./config."""
    monkeypatch.chdir(tmp_path)
    repo_cfg = tmp_path / "config"
    repo_cfg.mkdir()
    (repo_cfg / "environments.yaml").write_text(
        (Path(__file__).resolve().parents[1] / "config" / "environments.yaml").read_text(
            encoding="utf-8"
        ),
        encoding="utf-8",
    )
    result = run_init(
        non_interactive=True,
        profile="staging",
        policy="DEV",
        preset="custom",
        url="https://127.0.0.1:8443",
        password_value="pw",
        insecure=True,
        no_test=True,
    )
    assert result.profile == "staging"
    doctor = run_doctor(Settings(target="staging", config=result.config_path), offline=True)
    assert doctor.ok is True
    assert doctor.target == "staging"
    assert result.warnings  # CWD config shadow note


def test_format_init_text_wraps_mcp_servers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = run_init(
        non_interactive=True,
        profile="prod",
        policy="PROD",
        preset="custom",
        url="https://mirth.example.invalid",
        password_value="pw",
        no_test=True,
    )
    text = format_init_text(result)
    assert '"mcpServers"' in text
    assert "--target" in text and "prod" in text
    snippet = result.mcp_snippet["mcpServers"]["mirthcraft-prod"]
    assert "--target" in snippet["args"]
    assert "prod" in snippet["args"]
    assert snippet["args"][-1] == "serve"
    assert snippet["command"] != "uvx"


def test_init_setdefault_preserves_custom_defaults_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    home = user_home_dir()
    home.mkdir(parents=True, exist_ok=True)
    custom_ws = str(home / "custom-ws")
    cfg = user_environments_path()
    cfg.write_text(
        f"""
defaults:
  audit_enabled: true
  workspace: {custom_ws}
  audit_dir: {home / "audit"}
profiles: {{}}
""",
        encoding="utf-8",
    )
    run_init(
        non_interactive=True,
        profile="dev",
        password_value="pw",
        insecure=True,
        no_test=True,
    )
    raw = yaml.safe_load(cfg.read_text(encoding="utf-8"))
    assert raw["defaults"]["workspace"] == custom_ws


def test_normalize_profile_key() -> None:
    assert normalize_profile_key("Dev") == "dev"
    with pytest.raises(ValueError):
        normalize_profile_key("../x")
    with pytest.raises(ValueError):
        normalize_profile_key("")


def test_noninteractive_oielab_keeps_verify_ssl_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """MC-100: preset default must win when --insecure is omitted."""
    monkeypatch.chdir(tmp_path)
    result = run_init(
        non_interactive=True,
        preset="oielab",
        password_value="pw",
        no_test=True,
    )
    raw = yaml.safe_load(result.config_path.read_text(encoding="utf-8"))
    assert raw["profiles"]["dev"]["verify_ssl"] is False
    assert raw["profiles"]["dev"]["base_url"] == "https://127.0.0.1:18443"


def test_noninteractive_mirth_oss_keeps_verify_ssl_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = run_init(
        non_interactive=True,
        profile="mirth_oss",
        preset="mirth_oss",
        password_value="pw",
        no_test=True,
    )
    raw = yaml.safe_load(result.config_path.read_text(encoding="utf-8"))
    assert raw["profiles"]["mirth_oss"]["verify_ssl"] is False


def test_noninteractive_bridgelink_keeps_verify_ssl_false(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = run_init(
        non_interactive=True,
        profile="bridgelink",
        preset="bridgelink",
        password_value="pw",
        no_test=True,
    )
    raw = yaml.safe_load(result.config_path.read_text(encoding="utf-8"))
    assert raw["profiles"]["bridgelink"]["verify_ssl"] is False
    assert raw["profiles"]["bridgelink"]["base_url"] == "https://127.0.0.1:20443"


def test_build_mcp_snippet_falls_back_without_uvx(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MC-101: never emit bare 'uvx' when uvx is missing from PATH."""

    def fake_which(name: str) -> str | None:
        if name == "uvx":
            return None
        if name == "mirthcraft":
            return "/opt/venvs/mirthcraft/bin/mirthcraft"
        return None

    monkeypatch.setattr(shutil, "which", fake_which)
    snippet = build_mcp_snippet(profile="dev")
    entry = snippet["mcpServers"]["mirthcraft"]
    assert entry["command"] == "/opt/venvs/mirthcraft/bin/mirthcraft"
    assert entry["args"] == ["serve"]
    assert snippet["_launcher"] == "mirthcraft"


def test_build_mcp_snippet_uses_absolute_uvx(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_which(name: str) -> str | None:
        if name == "uvx":
            return "/home/user/.local/bin/uvx"
        if name == "mirthcraft":
            return "/opt/bin/mirthcraft"
        return None

    monkeypatch.setattr(shutil, "which", fake_which)
    snippet = build_mcp_snippet(profile="prod")
    entry = snippet["mcpServers"]["mirthcraft-prod"]
    assert entry["command"] == "/home/user/.local/bin/uvx"
    assert entry["args"] == ["mirthcraft", "--target", "prod", "serve"]
    assert snippet["_launcher"] == "uvx"


def test_build_mcp_snippet_module_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    snippet = build_mcp_snippet(profile="dev")
    entry = snippet["mcpServers"]["mirthcraft"]
    assert entry["command"] == sys.executable
    assert entry["args"] == ["-m", "mirthcraft", "serve"]
    assert snippet["_launcher"] == "python -m"

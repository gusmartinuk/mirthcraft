from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from pydantic_settings import SettingsConfigDict

from mirthcraft.config import (
    EnvironmentProfile,
    PolicyProfile,
    Settings,
    bundled_config_dir,
    bundled_environments_path,
    resolve_active_profile,
    resolve_runtime_password,
)
from mirthcraft.core.linter import WorkspaceLinter
from mirthcraft.core.redactor import Redactor
from tests.settings_util import TestSettings

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_NAMES = ("environments.yaml", "coding_standards.yaml", "redaction_rules.yaml")


def test_env_aliases_target_when_target_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MIRTHCRAFT_TARGET", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_ENV", "test")
    settings = TestSettings()
    assert settings.target == "test"


def test_env_target_conflict_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_ENV", "prod")
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    with pytest.raises(ValueError, match="conflicts"):
        TestSettings()


def test_explicit_target_kwarg_wins_over_env(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("MIRTHCRAFT_TARGET", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_ENV", "dev")
    settings = TestSettings(target="prod", workspace=tmp_path / "w", audit_dir=tmp_path / "a")
    assert settings.target == "prod"


def test_dotenv_env_target_conflict_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`.env` ENV/TARGET mismatch must raise (not silent via model_fields_set)."""
    monkeypatch.delenv("MIRTHCRAFT_ENV", raising=False)
    monkeypatch.delenv("MIRTHCRAFT_TARGET", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "MIRTHCRAFT_ENV=dev\nMIRTHCRAFT_TARGET=prod\n",
        encoding="utf-8",
    )

    class DotEnvSettings(Settings):
        model_config = SettingsConfigDict(
            env_prefix="MIRTHCRAFT_",
            env_file=env_file,
            env_file_encoding="utf-8",
            extra="ignore",
        )

    with pytest.raises(ValueError, match="conflicts"):
        DotEnvSettings()


def test_cli_target_overrides_env_without_mutating_process(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from mirthcraft.cli import main

    monkeypatch.delenv("MIRTHCRAFT_TARGET", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_ENV", "dev")
    code = main(["--target", "mirth_oss", "info", "--json"])
    assert code == 0
    assert "MIRTHCRAFT_TARGET" not in os.environ
    payload = json.loads(capsys.readouterr().out)
    assert payload["target"] == "mirth_oss"


def test_prod_password_does_not_fall_back_to_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "dev-secret")
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD_FILE", "/tmp/dev-password")
    monkeypatch.delenv("MIRTHCRAFT_PROD_PASSWORD", raising=False)
    monkeypatch.delenv("MIRTHCRAFT_PROD_PASSWORD_FILE", raising=False)
    profile = EnvironmentProfile(
        key="prod",
        display_name="prod",
        base_url="https://example.invalid",
        password_env="MIRTHCRAFT_PROD_PASSWORD",
        password_file_env="MIRTHCRAFT_PROD_PASSWORD_FILE",
        policy=PolicyProfile.PROD,
    )
    assert profile.resolve_password() is None


def test_password_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    secret = tmp_path / "pw"
    secret.write_text("from-file\n", encoding="utf-8")
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD_FILE", str(secret))
    profile = EnvironmentProfile(
        key="dev",
        display_name="dev",
        base_url="https://127.0.0.1:18443",
        policy=PolicyProfile.DEV,
    )
    assert profile.resolve_password() == "from-file"


def test_scoped_profile_password_ignores_default_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    secret = tmp_path / "mirth-pw"
    secret.write_text("mirth-lab\n", encoding="utf-8")
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "oie-dev-secret")
    monkeypatch.setenv("MIRTHCRAFT_MIRTH_PASSWORD_FILE", str(secret))
    profile = EnvironmentProfile(
        key="mirth_oss",
        display_name="mirth",
        base_url="https://127.0.0.1:19443",
        password_env="MIRTHCRAFT_MIRTH_PASSWORD",
        password_file_env="MIRTHCRAFT_MIRTH_PASSWORD_FILE",
        policy=PolicyProfile.DEV,
    )
    settings = TestSettings(password="oie-dev-secret")
    assert resolve_runtime_password(settings, profile) == "mirth-lab"


def test_prod_refuses_verify_ssl_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "prod")
    monkeypatch.setenv("MIRTHCRAFT_VERIFY_SSL", "false")
    with pytest.raises(RuntimeError, match="TLS"):
        resolve_active_profile(TestSettings())


def test_bundled_environments_shipped() -> None:
    path = bundled_environments_path()
    assert path.is_file()
    assert path.name == "environments.yaml"


def test_resolve_falls_back_to_bundled_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    settings, profile, _defaults = resolve_active_profile(
        TestSettings(config=Path("config/environments.yaml"))
    )
    assert settings.config == bundled_environments_path()
    assert profile.key == "dev"


def test_bundled_yaml_matches_repo_config() -> None:
    for name in CONFIG_NAMES:
        repo = REPO_ROOT / "config" / name
        bundled = bundled_config_dir() / name
        assert repo.is_file() and bundled.is_file()
        assert repo.read_bytes() == bundled.read_bytes(), f"drift: {name}"


def test_custom_config_sidecars_fall_back_to_bundled(tmp_path: Path) -> None:
    custom = tmp_path / "environments.yaml"
    custom.write_text(
        (REPO_ROOT / "config" / "environments.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    settings = Settings(config=custom, target="dev")
    assert not (tmp_path / "redaction_rules.yaml").exists()
    assert not (tmp_path / "coding_standards.yaml").exists()
    assert settings.redaction_rules_path() == bundled_config_dir() / "redaction_rules.yaml"
    assert settings.coding_standards_path() == bundled_config_dir() / "coding_standards.yaml"
    Redactor.from_yaml(settings.redaction_rules_path())
    WorkspaceLinter.from_yaml(settings.coding_standards_path())

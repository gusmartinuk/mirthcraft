from __future__ import annotations

from pathlib import Path

import pytest

from mirthcraft.config import EnvironmentProfile, PolicyProfile, Settings, resolve_active_profile


def test_env_aliases_target_when_target_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MIRTHCRAFT_TARGET", raising=False)
    monkeypatch.setenv("MIRTHCRAFT_ENV", "test")
    settings = Settings(_env_file=None)
    assert settings.target == "test"


def test_env_target_conflict_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_ENV", "prod")
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "dev")
    with pytest.raises(ValueError, match="conflicts"):
        Settings(_env_file=None)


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


def test_prod_refuses_verify_ssl_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_TARGET", "prod")
    monkeypatch.setenv("MIRTHCRAFT_VERIFY_SSL", "false")
    with pytest.raises(RuntimeError, match="TLS"):
        resolve_active_profile(Settings(_env_file=None))

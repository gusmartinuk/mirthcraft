from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from mirthcraft.cli import main
from mirthcraft.config import user_home_dir
from mirthcraft.tools.doctor import run_doctor
from tests.settings_util import TestSettings


def test_doctor_offline_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    secret = tmp_path / "pw"
    secret.write_text("x\n", encoding="utf-8")
    os.chmod(secret, 0o600)
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD_FILE", str(secret))
    code = main(["doctor", "--offline", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["offline"] is True
    names = {c["name"] for c in payload["checks"]}
    assert {"config", "paths", "credentials", "connectivity"} <= names


def test_doctor_warns_on_loose_secret_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    secret = tmp_path / "pw"
    secret.write_text("x\n", encoding="utf-8")
    os.chmod(secret, 0o644)
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD_FILE", str(secret))
    report = run_doctor(TestSettings(), offline=True)
    cred = next(c for c in report.checks if c.name == "credentials")
    assert cred.ok is True
    assert cred.severity == "warning"
    assert cred.hint and "chmod 600" in cred.hint


def test_doctor_hints_missing_user_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("MIRTHCRAFT_PASSWORD_FILE", raising=False)
    monkeypatch.delenv("MIRTHCRAFT_PASSWORD", raising=False)
    report = run_doctor(TestSettings(), offline=True)
    cfg = next(c for c in report.checks if c.name == "config")
    assert cfg.ok is True
    assert not user_home_dir().joinpath("environments.yaml").is_file()
    assert cfg.hint and "mirthcraft init" in cfg.hint


def test_doctor_does_not_create_cwd_dirs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    secret = tmp_path / "pw"
    secret.write_text("x\n", encoding="utf-8")
    os.chmod(secret, 0o600)
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD_FILE", str(secret))
    before = {p.name for p in tmp_path.iterdir()}
    run_doctor(TestSettings(), offline=True)
    after = {p.name for p in tmp_path.iterdir()}
    assert "workspace" not in after - before
    assert "audit" not in after - before


def test_doctor_tls_wrapped_in_connect_error() -> None:
    import ssl

    import httpx

    from mirthcraft.tools.doctor import _is_tls_cert_error

    cause = ssl.SSLCertVerificationError("CERTIFICATE_VERIFY_FAILED")
    wrapped = httpx.ConnectError("connection failed")
    wrapped.__cause__ = cause
    assert _is_tls_cert_error(wrapped) is True
    assert _is_tls_cert_error(httpx.ConnectError("connection refused")) is False


def test_format_doctor_text_includes_engine_and_channels() -> None:
    from mirthcraft.tools.doctor import DoctorCheck, DoctorReport, format_doctor_text

    report = DoctorReport(ok=True, target="dev")
    report.add(
        DoctorCheck(
            name="connectivity",
            ok=True,
            message="Connected to https://127.0.0.1:18443",
            details={"engine_version": "4.7.0", "channel_count": 3},
        )
    )
    text = format_doctor_text(report)
    assert "engine=4.7.0" in text
    assert "channels=3" in text


def test_doctor_skips_file_mode_when_env_password_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    loose = tmp_path / "unused.pass"
    loose.write_text("file-secret\n", encoding="utf-8")
    os.chmod(loose, 0o644)
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "env-secret")
    monkeypatch.delenv("MIRTHCRAFT_PASSWORD_FILE", raising=False)
    # Profile YAML password_file would be unused when env password wins —
    # use Settings with no file env.
    report = run_doctor(TestSettings(password="env-secret"), offline=True)
    cred = next(c for c in report.checks if c.name == "credentials")
    assert cred.ok is True
    assert cred.severity == "info"
    assert cred.details.get("source") == "env_or_inline"

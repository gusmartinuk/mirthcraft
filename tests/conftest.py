from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mirthcraft.config import Settings
from tests.settings_util import CONFIG_YAML, TestSettings


@pytest.fixture(autouse=True)
def isolate_mirthcraft_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Prevent a developer's real ~/.mirthcraft / lab env from leaking into pytest."""
    home = tmp_path / ".mirthcraft_home"
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MIRTHCRAFT_HOME", str(home))
    for key in (
        "MIRTHCRAFT_TARGET",
        "MIRTHCRAFT_ENV",
        "MIRTHCRAFT_CONFIG",
        "MIRTHCRAFT_PASSWORD",
        "MIRTHCRAFT_PASSWORD_FILE",
        "MIRTHCRAFT_MIRTH_PASSWORD",
        "MIRTHCRAFT_MIRTH_PASSWORD_FILE",
        "MIRTHCRAFT_PROD_PASSWORD",
        "MIRTHCRAFT_PROD_PASSWORD_FILE",
        "MIRTHCRAFT_VERIFY_SSL",
        "MIRTHCRAFT_WORKSPACE",
        "MIRTHCRAFT_AUDIT_DIR",
    ):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def settings_factory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Any:
    """Build TestSettings under an isolated CWD."""

    monkeypatch.chdir(tmp_path)

    def _make(**kwargs: Any) -> Settings:
        return TestSettings(
            config=CONFIG_YAML,
            workspace=tmp_path / "workspace",
            audit_dir=tmp_path / "audit",
            **kwargs,
        )

    return _make

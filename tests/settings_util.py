from __future__ import annotations

from pathlib import Path

from pydantic_settings import SettingsConfigDict

from mirthcraft.config import Settings

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_YAML = REPO_ROOT / "config" / "environments.yaml"


class TestSettings(Settings):  # noqa: N801 — not a pytest test class
    """Settings that never auto-load the repo `.env` file."""

    __test__ = False

    model_config = SettingsConfigDict(
        env_prefix="MIRTHCRAFT_",
        env_file=None,
        env_file_encoding="utf-8",
        extra="ignore",
    )

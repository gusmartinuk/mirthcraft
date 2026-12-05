from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from mirthcraft.config import Settings
from tests.settings_util import CONFIG_YAML, TestSettings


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

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parents[1]


def _load_smoke_module() -> ModuleType:
    path = ROOT / "scripts" / "smoke_bridgelink.py"
    spec = importlib.util.spec_from_file_location("smoke_bridgelink", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_smoke_bridgelink_exits_zero() -> None:
    """Live lab OK, or SKIP when password/lab unavailable; never crash."""
    module = _load_smoke_module()
    main: Callable[[list[str] | None], int] = module.main
    assert main([]) == 0

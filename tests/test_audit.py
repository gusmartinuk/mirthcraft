from __future__ import annotations

import json
from pathlib import Path

from mirthcraft.core.audit import AuditLogger


def test_audit_logger_writes_jsonl(tmp_path: Path) -> None:
    logger = AuditLogger(tmp_path / "audit", enabled=True)
    logger.log(
        tool="list_channels",
        environment="dev",
        policy="DEV",
        status="ok",
        params_summary={"limit": 1},
        actor="Composer (Cursor)",
    )
    lines = (tmp_path / "audit" / "audit.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    record = json.loads(lines[0])
    assert record["tool"] == "list_channels"
    assert record["status"] == "ok"
    assert "ts" in record


def test_audit_logger_disabled(tmp_path: Path) -> None:
    logger = AuditLogger(tmp_path / "audit", enabled=False)
    logger.log(
        tool="x",
        environment="dev",
        policy="DEV",
        status="ok",
    )
    assert not (tmp_path / "audit" / "audit.jsonl").exists()

"""Structured JSONL audit logging (never write raw PHI payloads)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


class AuditLogger:
    def __init__(self, audit_dir: Path, *, enabled: bool = True) -> None:
        self.enabled = enabled
        self.audit_dir = audit_dir
        self.path = audit_dir / "audit.jsonl"
        if enabled:
            audit_dir.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        *,
        tool: str,
        environment: str,
        policy: str,
        status: str,
        params_summary: dict[str, Any] | None = None,
        detail: str | None = None,
        actor: str | None = None,
    ) -> None:
        if not self.enabled:
            return
        record = {
            "ts": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            "tool": tool,
            "environment": environment,
            "policy": policy,
            "status": status,
            "params": params_summary or {},
            "detail": detail,
            "actor": actor,
        }
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

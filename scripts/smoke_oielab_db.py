#!/usr/bin/env python3
# Run: .venv/bin/python scripts/smoke_oielab_db.py
"""Skip-friendly smoke: oielab Postgres d_channels → map-channel-ids (no PHI payloads)."""

from __future__ import annotations

import argparse
import csv
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mirthcraft.tools.db_bridge import load_channel_id_map, resolve_local_channel_id  # noqa: E402

DEFAULT_CONTAINER = "oielab-db"
DEFAULT_USER = "oie"
DEFAULT_DB = "mirthdb"


def _docker_available() -> bool:
    return shutil.which("docker") is not None


def _container_running(name: str) -> bool:
    proc = subprocess.run(
        ["docker", "inspect", "-f", "{{.State.Running}}", name],
        check=False,
        capture_output=True,
        text=True,
    )
    return proc.returncode == 0 and proc.stdout.strip().lower() == "true"


def _psql_copy_d_channels(*, container: str, user: str, database: str) -> str:
    """Return CSV text (with header) for d_channels via docker exec + psql."""
    sql = (
        "COPY (SELECT channel_id, local_channel_id FROM d_channels "
        "ORDER BY local_channel_id) TO STDOUT WITH CSV HEADER"
    )
    proc = subprocess.run(
        [
            "docker",
            "exec",
            container,
            "psql",
            "-U",
            user,
            "-d",
            database,
            "-v",
            "ON_ERROR_STOP=1",
            "-c",
            sql,
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "psql failed")
    return proc.stdout


def run(*, strict: bool, container: str, user: str, database: str) -> int:
    if not _docker_available():
        print("SKIP: docker not on PATH")
        return 0
    if not _container_running(container):
        print(f"SKIP: container {container} not running")
        return 0

    try:
        csv_text = _psql_copy_d_channels(container=container, user=user, database=database)
    except RuntimeError as exc:
        if strict:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        print(f"SKIP: {exc}")
        return 0

    rows = list(csv.DictReader(csv_text.splitlines()))
    print(f"OK d_channels rows={len(rows)} container={container}")
    if not rows:
        print("WARN: d_channels empty (engine never deployed a channel?)")
        return 0

    with tempfile.TemporaryDirectory(prefix="mc078-") as tmp:
        map_path = Path(tmp) / "d_channels.csv"
        map_path.write_text(csv_text, encoding="utf-8")
        mapping = load_channel_id_map(map_path)
        sample_id = next(iter(mapping))
        local_id = resolve_local_channel_id(sample_id, mapping)
        print(f"OK map-channel-ids sample channel_id={sample_id} local={local_id}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Smoke oielab Postgres for db-mcp wiring")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--container", default=DEFAULT_CONTAINER)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--database", default=DEFAULT_DB)
    args = parser.parse_args(argv)
    return run(
        strict=args.strict,
        container=args.container,
        user=args.user,
        database=args.database,
    )


if __name__ == "__main__":
    raise SystemExit(main())

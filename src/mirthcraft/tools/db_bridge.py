"""Offline helpers for Mirth message-store id mapping (no live DB session)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def load_channel_id_map(path: Path) -> dict[str, int]:
    """
    Load channel_id → local_channel_id from a CSV or JSON dump of d_channels.

    CSV: header must include channel_id and local_channel_id.
    JSON: list of objects, or {"channels": [...]} / {"rows": [...]}.
    """
    path = path.expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"channel map file not found: {path}")

    if path.suffix.lower() == ".json":
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            rows = raw.get("channels") or raw.get("rows") or raw.get("d_channels")
            if rows is None and "channel_id" in raw and "local_channel_id" in raw:
                rows = [raw]
        elif isinstance(raw, list):
            rows = raw
        else:
            raise ValueError(f"Unsupported JSON shape in {path}")
        if not isinstance(rows, list):
            raise ValueError(f"Expected list of channel rows in {path}")
        return _rows_to_map(rows)

    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        return _rows_to_map(list(reader))


def _rows_to_map(rows: list[Any]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Each channel map row must be an object/dict")
        channel_id = str(row.get("channel_id") or "").strip()
        local_raw = row.get("local_channel_id")
        if not channel_id or local_raw is None or local_raw == "":
            continue
        mapping[channel_id] = int(local_raw)
    return mapping


def resolve_local_channel_id(channel_id: str, mapping: dict[str, int]) -> int:
    cid = channel_id.strip()
    if cid not in mapping:
        raise KeyError(f"channel_id not found in map: {cid}")
    return mapping[cid]


def resolve_channel_id(local_channel_id: int, mapping: dict[str, int]) -> str:
    for channel_id, local_id in mapping.items():
        if local_id == local_channel_id:
            return channel_id
    raise KeyError(f"local_channel_id not found in map: {local_channel_id}")

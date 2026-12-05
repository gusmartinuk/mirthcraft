from __future__ import annotations

import json
from pathlib import Path

import pytest

from mirthcraft.cli import main
from mirthcraft.tools.db_bridge import (
    load_channel_id_map,
    resolve_channel_id,
    resolve_local_channel_id,
)


def test_load_csv_and_resolve(tmp_path: Path) -> None:
    path = tmp_path / "d_channels.csv"
    path.write_text(
        "local_channel_id,channel_id\n1,ca3ba3d7-9188-45ee-a230-4c2a7af2a12e\n",
        encoding="utf-8",
    )
    mapping = load_channel_id_map(path)
    assert resolve_local_channel_id("ca3ba3d7-9188-45ee-a230-4c2a7af2a12e", mapping) == 1
    assert resolve_channel_id(1, mapping) == "ca3ba3d7-9188-45ee-a230-4c2a7af2a12e"


def test_load_json(tmp_path: Path) -> None:
    path = tmp_path / "d_channels.json"
    path.write_text(
        json.dumps(
            {
                "channels": [
                    {"channel_id": "aaa", "local_channel_id": 2},
                    {"channel_id": "bbb", "local_channel_id": 3},
                ]
            }
        ),
        encoding="utf-8",
    )
    mapping = load_channel_id_map(path)
    assert mapping == {"aaa": 2, "bbb": 3}


def test_missing_channel_raises(tmp_path: Path) -> None:
    path = tmp_path / "d_channels.csv"
    path.write_text("channel_id,local_channel_id\nx,9\n", encoding="utf-8")
    mapping = load_channel_id_map(path)
    with pytest.raises(KeyError):
        resolve_local_channel_id("missing", mapping)


def test_cli_map_channel_ids(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "map.csv"
    path.write_text(
        "channel_id,local_channel_id\nca3ba3d7-9188-45ee-a230-4c2a7af2a12e,1\n",
        encoding="utf-8",
    )
    code = main(
        [
            "map-channel-ids",
            str(path),
            "--channel-id",
            "ca3ba3d7-9188-45ee-a230-4c2a7af2a12e",
            "--json",
        ]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["local_channel_id"] == 1

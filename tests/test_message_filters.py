"""Unit tests for fail-closed message filters (ADR-0012)."""

from __future__ import annotations

import pytest

from mirthcraft.core.message_filters import (
    MessageFilterError,
    build_message_filters,
    resolve_time_bound,
)


def test_today_renders_mirth_offset_format() -> None:
    value = resolve_time_bound("today")
    assert value is not None
    assert value.endswith("+0000")
    assert "T00:00:00.000+0000" in value


def test_unknown_key_rejected() -> None:
    with pytest.raises(MessageFilterError, match="Unsupported filter|Unknown filter"):
        build_message_filters(
            channel_id="abc",
            extra={"start_date": "2026-12-06"},
        )


def test_start_date_alias_rejected() -> None:
    with pytest.raises(MessageFilterError, match="start_date"):
        build_message_filters(channel_id="abc", start_date="2026-12-06")


def test_invalid_status_rejected() -> None:
    with pytest.raises(MessageFilterError, match="Invalid status"):
        build_message_filters(channel_id="abc", status=["NOPE"])


def test_prod_requires_since() -> None:
    with pytest.raises(MessageFilterError, match="since is required"):
        build_message_filters(channel_id="abc", require_since=True)


def test_limit_capped_and_params() -> None:
    filters = build_message_filters(
        channel_id="chan-1",
        status=["ERROR", "SENT"],
        since="24h",
        limit=1000,
        include_content=False,
    )
    assert filters.limit == 100
    params = dict(filters.as_httpx_params())
    assert params["includeContent"] == "false"
    assert "startDate" in params
    assert params["startDate"].endswith("+0000")
    statuses = [v for k, v in filters.as_httpx_params() if k == "status"]
    assert statuses == ["ERROR", "SENT"]


@pytest.mark.parametrize("bad_limit", [0, -1, -5])
def test_non_positive_limit_rejected(bad_limit: int) -> None:
    with pytest.raises(MessageFilterError, match="limit must be >= 1"):
        build_message_filters(channel_id="c", limit=bad_limit)


@pytest.mark.parametrize("bad_offset", [-1, -5, -100])
def test_negative_offset_rejected(bad_offset: int) -> None:
    with pytest.raises(MessageFilterError, match="offset must be >= 0"):
        build_message_filters(channel_id="c", offset=bad_offset)


def test_inverted_range_rejected() -> None:
    with pytest.raises(MessageFilterError, match="until must be on or after since"):
        build_message_filters(
            channel_id="c",
            since="yesterday",
            until="2020-01-01",
        )


def test_control_id_maps_to_text_search() -> None:
    filters = build_message_filters(channel_id="c", control_id="CTRL-1")
    assert filters.text_search == "CTRL-1"
    assert ("textSearch", "CTRL-1") in filters.as_count_params()

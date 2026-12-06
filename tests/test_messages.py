"""MCP list_messages / count_messages behavior."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import (
    MirthClient,
    parse_message_count_payload,
    parse_message_list_payload,
)
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.core.redactor import Redactor
from mirthcraft.tools.messages import count_messages, list_messages

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "config" / "redaction_rules.yaml"


def _profile() -> EnvironmentProfile:
    return EnvironmentProfile(
        key="dev",
        display_name="Dev",
        base_url="https://mirth.test",
        policy=PolicyProfile.DEV,
        verify_ssl=True,
    )


def test_parse_message_list_single_and_multi() -> None:
    one = parse_message_list_payload({"list": {"message": {"messageId": 1, "status": "SENT"}}})
    assert len(one) == 1
    many = parse_message_list_payload(
        {"list": {"message": [{"messageId": 2}, {"messageId": 1}]}}
    )
    assert [m["messageId"] for m in many] == [2, 1]


def test_parse_message_count_shapes() -> None:
    assert parse_message_count_payload(23) == 23
    assert parse_message_count_payload({"long": 7}) == 7


@pytest.mark.asyncio
@respx.mock
async def test_count_messages_sends_mirth_dates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    route = respx.get("https://mirth.test/api/channels/c1/messages/count").mock(
        return_value=httpx.Response(200, json=0)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await count_messages(
            client, channel_id="c1", since="today", status=["ERROR"]
        )
    assert result["ok"] is True
    assert result["total"] == 0
    assert route.called
    params = route.calls.last.request.url.params
    assert "startDate" in params
    assert params.get("status") == "ERROR"
    assert "start_date" not in params


@pytest.mark.asyncio
@respx.mock
async def test_list_messages_summary_redacts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    payload = {
        "list": {
            "message": [
                {
                    "messageId": 23,
                    "connectorMessages": {
                        "entry": {
                            "connectorMessage": {
                                "status": "SENT",
                                "receivedDate": {"time": 1},
                            }
                        }
                    },
                },
                {
                    "messageId": 22,
                    "connectorMessages": {
                        "entry": {
                            "connectorMessage": {
                                "status": "ERROR",
                                "raw": {"content": "NHS_NUMBER 9990000018"},
                            }
                        }
                    },
                },
            ]
        }
    }
    route = respx.get("https://mirth.test/api/channels/c1/messages").mock(
        return_value=httpx.Response(200, json=payload)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await list_messages(
            client,
            Redactor.from_yaml(RULES),
            channel_id="c1",
            limit=5,
            include_content=False,
        )
    assert result["ok"] is True
    assert result["matched"] == 2
    assert result["include_content"] is False
    assert route.calls.last.request.url.params.get("includeContent") == "false"
    blob = str(result["items"])
    assert "9990000018" not in blob


@pytest.mark.asyncio
@respx.mock
async def test_list_messages_rejects_unknown_via_extra_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        # Direct filter builder path is covered in unit tests; tool uses named args only.
        result = await list_messages(
            client,
            Redactor.from_yaml(RULES),
            channel_id="",
        )
    assert result["ok"] is False
    assert "channel_id" in result["detail"]


@pytest.mark.asyncio
@respx.mock
async def test_list_messages_limit_cap_sets_truncated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    rows = [{"messageId": i, "status": "SENT"} for i in range(100, 0, -1)]
    respx.get("https://mirth.test/api/channels/c1/messages").mock(
        return_value=httpx.Response(200, json={"list": {"message": rows}})
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await list_messages(
            client,
            Redactor.from_yaml(RULES),
            channel_id="c1",
            limit=1000,
            include_content=False,
        )
    assert result["ok"] is True
    assert result["limit"] == 100
    assert result["truncated"] is True  # request was capped above MAX_LIMIT
    assert result["window_full"] is True


@pytest.mark.asyncio
@respx.mock
async def test_list_messages_rejects_start_date_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await list_messages(
            client,
            Redactor.from_yaml(RULES),
            channel_id="c1",
            start_date="2026-12-06",
            limit=3,
        )
    assert result["ok"] is False
    assert "start_date" in result["detail"]
    assert "since" in result["detail"]


@pytest.mark.asyncio
@respx.mock
async def test_exact_page_is_window_full_not_truncated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    rows = [{"messageId": i, "status": "SENT"} for i in range(25, 0, -1)]
    respx.get("https://mirth.test/api/channels/c1/messages").mock(
        return_value=httpx.Response(200, json={"list": {"message": rows}})
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await list_messages(
            client,
            Redactor.from_yaml(RULES),
            channel_id="c1",
            limit=25,
            include_content=False,
        )
    assert result["ok"] is True
    assert result["matched"] == 25
    assert result["window_full"] is True
    assert result["truncated"] is False


@pytest.mark.asyncio
@respx.mock
async def test_list_messages_rejects_limit_offset_and_inverted_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """MC-128 / MC-129: validation fails before Mirth is called."""
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    route = respx.get("https://mirth.test/api/channels/c1/messages").mock(
        return_value=httpx.Response(200, json={"list": {"message": []}})
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        redactor = Redactor.from_yaml(RULES)
        bad_limit = await list_messages(client, redactor, channel_id="c1", limit=0)
        bad_offset = await list_messages(client, redactor, channel_id="c1", offset=-5)
        inverted = await list_messages(
            client,
            redactor,
            channel_id="c1",
            since="yesterday",
            until="2020-01-01",
        )
    assert bad_limit["ok"] is False
    assert "limit" in str(bad_limit.get("detail"))
    assert bad_offset["ok"] is False
    assert "offset" in str(bad_offset.get("detail"))
    assert inverted["ok"] is False
    assert "until" in str(inverted.get("detail"))
    assert not route.called

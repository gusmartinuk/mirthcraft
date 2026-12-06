from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import MirthClient, parse_server_log_payload
from mirthcraft.config import (
    AppDefaults,
    EnvironmentProfile,
    PolicyProfile,
    registered_tools_for_profile,
)
from mirthcraft.core.redactor import Redactor, is_valid_nhs_number
from mirthcraft.tools.server_logs import sanitize_log_item, search_server_logs

_FQCN = "com.mirth.connect.plugins.serverlog.ServerLogItem"

RULES = Path(__file__).resolve().parents[1] / "config" / "redaction_rules.yaml"


def _profile(
    policy: PolicyProfile = PolicyProfile.DEV,
    *,
    allow_server_logs: bool = False,
) -> EnvironmentProfile:
    return EnvironmentProfile(
        key="dev",
        display_name="test",
        base_url="https://mirth.test",
        username="admin",
        password_env="MIRTHCRAFT_PASSWORD",
        verify_ssl=True,
        policy=policy,
        allow_server_logs=allow_server_logs,
    )


def test_nhs_modulus11() -> None:
    assert is_valid_nhs_number("9434765919")
    assert is_valid_nhs_number("9990000018")
    assert not is_valid_nhs_number("9990000019")
    assert not is_valid_nhs_number("1234567890")


def test_prod_omits_server_logs_without_opt_in() -> None:
    names = set(registered_tools_for_profile(_profile(PolicyProfile.PROD)))
    assert "search_server_logs" not in names
    names_on = set(
        registered_tools_for_profile(_profile(PolicyProfile.PROD, allow_server_logs=True))
    )
    assert "search_server_logs" in names_on


def test_parse_server_log_fqcn_envelope() -> None:
    rows = [
        {"id": 1, "level": "INFO", "message": "a", "threadName": "t"},
        {"id": 2, "level": "ERROR", "message": "b", "threadName": "t2"},
    ]
    items, err = parse_server_log_payload({"list": {_FQCN: rows}})
    assert err is None
    assert len(items) == 2
    assert items[0]["id"] == 1


def test_parse_server_log_nested_list_variant() -> None:
    rows = [{"id": 7, "message": "x", "level": "WARN"}]
    items, err = parse_server_log_payload({"list": {"list": {_FQCN: rows}}})
    assert err is None
    assert len(items) == 1


def test_parse_server_log_rejects_unknown_envelope() -> None:
    items, err = parse_server_log_payload({"list": {"notALogRow": {"foo": 1}}})
    assert items == []
    assert err and "Unrecognized" in err


def test_sanitize_fail_closed() -> None:
    class Boom(Redactor):
        def redact_text(self, text: str) -> str:
            raise RuntimeError("boom")

    out = sanitize_log_item(
        {"id": 1, "message": "secret", "level": "ERROR"},
        Boom(Redactor.from_yaml(RULES).rules),
    )
    assert out is None


@pytest.mark.asyncio
@respx.mock
async def test_search_server_logs_fetchsize_and_scope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    channel = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    other = "ffffffff-1111-2222-3333-444444444444"
    payload = [
        {
            "id": 10,
            "level": "ERROR",
            "category": "transformer",
            "threadName": f"pool-1-thread-1 on NHS Validators ({channel})",
            "message": (
                'validators response: {"fields":{"NHS_NUMBER":{"value":"9990000018"}}}'
            ),
            "throwableInformation": "java.lang.Exception: DOE^JOHN\n\tat x.y(z.java:1)",
        },
        {
            "id": 11,
            "level": "INFO",
            "category": "TcpReceiver",
            "threadName": "TcpReceiver",
            "message": "accept connection",
        },
        {
            "id": 12,
            "level": "WARN",
            "category": "transformer",
            "threadName": f"pool-1-thread-2 on Other ({other})",
            "message": "other channel nhs 9434765919",
        },
    ]
    route = respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(200, json=payload)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))

    redactor = Redactor.from_yaml(RULES)
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await search_server_logs(
            client,
            redactor,
            channel_id=channel,
            limit=50,
            include_system=False,
            include_trace=True,
        )
    assert route.called
    # Channel/system filters trigger a wide fetch of Mirth's ~100-line buffer.
    assert route.calls.last.request.url.params.get("fetchSize") == "100"
    assert result["ok"] is True
    assert result["count"] == 1
    assert result["matched"] == 1
    assert result["scanned"] == 3
    assert result["newest_id"] == 12
    assert result["oldest_id"] == 10
    assert result["window_full"] is False
    assert result["truncated"] is False
    item = result["items"][0]
    blob = str(item)
    assert "9990000018" not in blob
    assert "DOE^JOHN" not in blob
    assert "REDACTED" in blob
    assert item.get("untrusted_log_content") is True
    assert "throwable" in item


@pytest.mark.asyncio
@respx.mock
async def test_search_server_logs_requires_channel_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    redactor = Redactor.from_yaml(RULES)
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        missing = await search_server_logs(
            client, redactor, require_channel_id=True, channel_id=None
        )
        blank = await search_server_logs(
            client, redactor, require_channel_id=True, channel_id="   "
        )
    assert missing["ok"] is False
    assert blank["ok"] is False
    assert "channel_id" in (missing.get("detail") or "")


@pytest.mark.asyncio
@respx.mock
async def test_search_server_logs_cursor_advances_past_filtered_rows(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    channel = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    payload = [
        {
            "id": 10,
            "level": "ERROR",
            "threadName": f"t on Target ({channel})",
            "message": "hit",
        },
        {
            "id": 11,
            "level": "INFO",
            "threadName": "TcpReceiver",
            "message": "system",
        },
        {
            "id": 50,
            "level": "WARN",
            "threadName": "pool on Other (ffffffff-1111-2222-3333-444444444444)",
            "message": "other",
        },
    ]
    respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(200, json=payload)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await search_server_logs(
            client,
            Redactor.from_yaml(RULES),
            channel_id=channel,
            include_system=False,
            limit=10,
        )
    assert result["ok"] is True
    assert result["count"] == 1
    assert result["next_log_id"] == 50


@pytest.mark.asyncio
@respx.mock
async def test_search_server_logs_missing_plugin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(404, text="Not Found")
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await search_server_logs(client, Redactor.from_yaml(RULES), limit=10)
    assert result["ok"] is False
    assert "Server Log" in (result.get("detail") or "")


@pytest.mark.asyncio
@respx.mock
async def test_list_server_logs_client_slices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    oversized = [{"id": i, "message": f"m{i}"} for i in range(20)]
    route = respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(200, json=oversized)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        items = await client.list_server_logs(fetch_size=3)
    assert route.calls.last.request.url.params.get("fetchSize") == "3"
    assert len(items) == 3


@pytest.mark.asyncio
@respx.mock
async def test_search_server_logs_mirth452_fqcn_envelope(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Live Mirth 4.5.2 shape: list.<FQCN ServerLogItem> = [...]."""
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    channel = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
    payload = {
        "list": {
            _FQCN: [
                {
                    "id": 101,
                    "level": "ERROR",
                    "category": "transformer",
                    "threadName": f"pool-1 on NHS Validators ({channel})",
                    "message": (
                        'validators response: {"fields":{"NHS_NUMBER":{"value":"9990000018"}}}'
                    ),
                },
                {
                    "id": 102,
                    "level": "INFO",
                    "category": "TcpReceiver",
                    "threadName": "TcpReceiver",
                    "message": "accept",
                },
            ]
        }
    }
    route = respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(200, json=payload)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await search_server_logs(
            client,
            Redactor.from_yaml(RULES),
            channel_id=channel,
            limit=10,
            include_system=False,
        )
    assert route.called
    assert result["ok"] is True
    assert result["count"] == 1
    assert "9990000018" not in str(result["items"])
    assert result["next_log_id"] == 102
    assert result["newest_id"] == 102
    assert result["oldest_id"] == 101


@pytest.mark.asyncio
@respx.mock
async def test_level_filter_scans_beyond_limit_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ERROR deeper than ``limit`` still matches when wide-scan is used (MC-116)."""
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    # Newest-first: ids 30..1; only id=5 is ERROR (outside a naive fetchSize=limit=3).
    payload = [
        {
            "id": i,
            "level": "INFO",
            "threadName": "TcpReceiver",
            "message": f"m{i}",
        }
        for i in range(30, 0, -1)
    ]
    payload[25] = {
        "id": 5,
        "level": "ERROR",
        "threadName": "TcpReceiver",
        "message": "boom",
    }
    route = respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(200, json=payload)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await search_server_logs(
            client,
            Redactor.from_yaml(RULES),
            level="ERROR",
            limit=3,
            include_system=True,
        )
    assert route.calls.last.request.url.params.get("fetchSize") == "100"
    assert result["ok"] is True
    assert result["matched"] == 1
    assert result["scanned"] == 30
    assert result["items"][0]["id"] == 5
    assert result["newest_id"] == 30
    assert result["oldest_id"] == 1


@pytest.mark.asyncio
@respx.mock
async def test_before_log_id_pages_older(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    payload = [
        {"id": 54, "level": "INFO", "threadName": "TcpReceiver", "message": "a"},
        {"id": 53, "level": "INFO", "threadName": "TcpReceiver", "message": "b"},
        {"id": 52, "level": "INFO", "threadName": "TcpReceiver", "message": "c"},
        {"id": 51, "level": "INFO", "threadName": "TcpReceiver", "message": "d"},
        {"id": 50, "level": "INFO", "threadName": "TcpReceiver", "message": "e"},
    ]
    respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(200, json=payload)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await search_server_logs(
            client,
            Redactor.from_yaml(RULES),
            before_log_id=52,
            limit=10,
            include_system=True,
        )
    assert result["ok"] is True
    assert [i["id"] for i in result["items"]] == [51, 50]
    assert result["oldest_id"] == 50


@pytest.mark.asyncio
@respx.mock
async def test_zero_match_reports_scanned_detail(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    payload = [
        {"id": 3, "level": "INFO", "threadName": "TcpReceiver", "message": "a"},
        {"id": 2, "level": "WARN", "threadName": "TcpReceiver", "message": "b"},
    ]
    respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(200, json=payload)
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await search_server_logs(
            client,
            Redactor.from_yaml(RULES),
            level="ERROR",
            limit=20,
            include_system=True,
        )
    assert result["ok"] is True
    assert result["matched"] == 0
    assert result["scanned"] == 2
    assert result["detail"] and "scanned window" in result["detail"]


@pytest.mark.asyncio
@respx.mock
async def test_search_server_logs_unknown_envelope_is_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.get("https://mirth.test/api/extensions/serverlog/").mock(
        return_value=httpx.Response(200, json={"list": {"weirdType": {"x": 1}}})
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await search_server_logs(client, Redactor.from_yaml(RULES), limit=5)
    assert result["ok"] is False
    assert "Unrecognized" in (result.get("detail") or "")

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import (
    AppDefaults,
    EnvironmentProfile,
    PolicyProfile,
    registered_tools_for_profile,
)
from mirthcraft.core.redactor import Redactor, is_valid_nhs_number
from mirthcraft.tools.server_logs import sanitize_log_item, search_server_logs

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
    assert route.calls.last.request.url.params.get("fetchSize") == "50"
    assert result["ok"] is True
    assert result["count"] == 1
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

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile, is_tool_allowed
from mirthcraft.core.redactor import Redactor
from mirthcraft.tools.diagnostics import search_server_events

RULES = Path(__file__).resolve().parents[1] / "config" / "redaction_rules.yaml"


def _profile() -> EnvironmentProfile:
    return EnvironmentProfile(
        key="dev",
        display_name="test",
        base_url="https://mirth.test",
        username="admin",
        password_env="MIRTHCRAFT_PASSWORD",
        verify_ssl=True,
        policy=PolicyProfile.DEV,
    )


def test_search_server_events_allowed_on_all_policies() -> None:
    for policy in (PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD):
        assert is_tool_allowed("search_server_events", policy) is True


@pytest.mark.asyncio
@respx.mock
async def test_search_server_events_redacts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    route = respx.get("https://mirth.test/api/events").mock(
        return_value=httpx.Response(
            200,
            json={
                "list": {
                    "event": [
                        {
                            "name": "LOGIN",
                            "attributes": {
                                "message": "MSH|^~\\&|HIS|DEMO|||20260101000000||ADT^A01|1|P|2.5\r"
                                "PID|1||999999^^^HOSP^MR||DOE^JOHN||19800101|M"
                            },
                        }
                    ]
                }
            },
        )
    )
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))

    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        events = await search_server_events(client, Redactor.from_yaml(RULES), limit=10)
    assert route.called
    assert route.calls.last.request.url.params.get("maxResults") == "10"
    assert isinstance(events, list)
    blob = str(events)
    assert "DOE^JOHN" not in blob
    assert "999999" not in blob
    assert "REDACTED" in blob

from __future__ import annotations

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile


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


@pytest.mark.asyncio
@respx.mock
async def test_login_and_list_channels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(
        return_value=httpx.Response(200, json={"success": True})
    )
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/channels").mock(
        return_value=httpx.Response(
            200,
            json={"list": {"channel": [{"id": "abc", "name": "Demo", "revision": "1"}]}},
        )
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        channels = await client.list_channels()
    assert channels[0]["name"] == "Demo"


@pytest.mark.asyncio
@respx.mock
async def test_dashboard_status_alias(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/channels/statuses").mock(
        return_value=httpx.Response(
            200,
            json={
                "list": {
                    "dashboardStatus": [
                        {"channelId": "abc", "state": "STARTED", "name": "Demo"}
                    ]
                }
            },
        )
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        statuses = await client.get_channel_statuses()
    assert statuses[0]["state"] == "STARTED"


@pytest.mark.asyncio
@respx.mock
async def test_rbac_403_does_not_relogin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    login = respx.post("https://mirth.test/api/users/_login").mock(
        return_value=httpx.Response(200)
    )
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/channels").mock(
        return_value=httpx.Response(403, text="Missing permission: VIEW_CHANNEL")
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        with pytest.raises(MirthApiError) as exc:
            await client.list_channels()
    assert exc.value.status_code == 403
    assert login.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_login_failure() -> None:
    respx.post("https://mirth.test/api/users/_login").mock(
        return_value=httpx.Response(401, text="nope")
    )
    async with MirthClient(_profile(), AppDefaults(), password="bad") as client:
        with pytest.raises(MirthApiError):
            await client.login()


@pytest.mark.asyncio
@respx.mock
async def test_list_code_templates_unwraps_xstream(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/codeTemplateLibraries").mock(
        return_value=httpx.Response(
            200,
            json={
                "list": {
                    "codeTemplateLibrary": [
                        {
                            "id": "lib1",
                            "name": "Shared",
                            "codeTemplates": {
                                "codeTemplate": [
                                    {"id": "t1", "name": "Helper"},
                                    {"id": "t2", "name": "Logger"},
                                ]
                            },
                        }
                    ]
                }
            },
        )
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        libs = await client.list_code_templates()
    assert libs[0]["codeTemplates"][0]["name"] == "Helper"
    assert len(libs[0]["codeTemplates"]) == 2


@pytest.mark.asyncio
@respx.mock
async def test_create_or_update_code_template(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    route = respx.put("https://mirth.test/api/codeTemplates/tmpl-1").mock(
        return_value=httpx.Response(200, text="<boolean>true</boolean>")
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        ok = await client.create_or_update_code_template(
            "tmpl-1",
            "<codeTemplate><id>tmpl-1</id></codeTemplate>",
            override=True,
        )
    assert ok is True
    assert route.called


@pytest.mark.asyncio
@respx.mock
async def test_bulk_update_code_templates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    route = respx.post("https://mirth.test/api/codeTemplateLibraries/_bulkUpdate").mock(
        return_value=httpx.Response(200, json={"ok": True})
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await client.bulk_update_code_templates(
            libraries_xml="<list/>",
            updated_code_templates_xml="<list/>",
        )
    assert result == {"ok": True}
    assert route.called


@pytest.mark.asyncio
@respx.mock
async def test_csrf_header_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    route = respx.post("https://mirth.test/api/users/_login").mock(
        return_value=httpx.Response(200, json={})
    )
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        await client.login()
    assert route.calls[0].request.headers["X-Requested-With"] == "OpenAPI"

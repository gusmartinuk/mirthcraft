from __future__ import annotations

import httpx
import pytest
import respx

from mirthcraft.client.mirth_api import MirthClient
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.tools.lifecycle import control_channel, deploy_channels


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
async def test_deploy_and_start(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    deploy = respx.post("https://mirth.test/api/channels/abc/_deploy").mock(
        return_value=httpx.Response(204)
    )
    start = respx.post("https://mirth.test/api/channels/abc/_start").mock(
        return_value=httpx.Response(204)
    )
    respx.get("https://mirth.test/api/channels/statuses").mock(
        return_value=httpx.Response(
            200,
            json={
                "list": {
                    "dashboardStatus": [
                        {"channelId": "abc", "name": "Demo", "state": "STARTED"}
                    ]
                }
            },
        )
    )

    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        deployed = await deploy_channels(client, ["abc"], dry_run=False)
        started = await control_channel(client, "abc", "start", dry_run=False)

    assert deploy.called
    assert start.called
    assert deployed.ok and deployed.action == "deploy"
    assert started.ok and started.action == "start"
    assert started.states[0]["state"] == "STARTED"


@pytest.mark.asyncio
@respx.mock
async def test_multi_channel_deploy_sends_guid_set_xml(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    deploy = respx.post("https://mirth.test/api/channels/_deploy").mock(
        return_value=httpx.Response(204)
    )
    respx.get("https://mirth.test/api/channels/statuses").mock(
        return_value=httpx.Response(200, json={"list": {"dashboardStatus": []}})
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await deploy_channels(client, ["id-a", "id-b"], dry_run=False)
    assert result.ok
    assert deploy.called
    body = deploy.calls.last.request.content.decode("utf-8")
    assert "<set>" in body and "<string>id-a</string>" in body
    assert "<string>id-b</string>" in body
    assert deploy.calls.last.request.headers["Content-Type"] == "application/xml"


@pytest.mark.asyncio
@respx.mock
async def test_deploy_dry_run_skips_http(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MIRTHCRAFT_PASSWORD", "secret")
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    deploy = respx.post("https://mirth.test/api/channels/abc/_deploy").mock(
        return_value=httpx.Response(204)
    )
    async with MirthClient(_profile(), AppDefaults(), password="secret") as client:
        result = await deploy_channels(client, ["abc"], dry_run=True)
    assert result.ok and result.dry_run
    assert not deploy.called

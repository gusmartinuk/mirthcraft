"""Acceptance tests for MC-146: resilient health checks, idsAndNames, and MirthApiError."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from mcp.server.mcpserver.exceptions import ToolError
from starlette.testclient import TestClient

from mirthcraft.client.mirth_api import MirthClient, _parse_ids_and_names
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile, Settings
from mirthcraft.core.control_center import CSRF_HEADER, create_control_center_app
from mirthcraft.core.hub_mcp import create_hub_mcp_server
from mirthcraft.core.master_vault import ProfileCapabilities
from mirthcraft.tools.discovery import get_server_info, list_channels
from mirthcraft.tools.doctor import _live_probe


def test_parse_ids_and_names_formats() -> None:
    # Plain JSON map {id: name}
    plain = _parse_ids_and_names({"id-1": "ADT_Inbound", "id-2": "ORU_Lab"})
    assert plain == [
        {"id": "id-1", "name": "ADT_Inbound"},
        {"id": "id-2", "name": "ORU_Lab"},
    ]

    # XStream map.entry list
    xstream_list = _parse_ids_and_names(
        {
            "map": {
                "entry": [
                    {"string": ["id-a", "Channel_A"]},
                    {"string": ["id-b", "Channel_B"]},
                ]
            }
        }
    )
    assert xstream_list == [
        {"id": "id-a", "name": "Channel_A"},
        {"id": "id-b", "name": "Channel_B"},
    ]

    # XStream single map.entry object
    xstream_single = _parse_ids_and_names({"map": {"entry": {"string": ["id-only", "Solo"]}}})
    assert xstream_single == [{"id": "id-only", "name": "Solo"}]

    # Empty / null payloads
    assert _parse_ids_and_names({}) == []
    assert _parse_ids_and_names({"map": None}) == []
    assert _parse_ids_and_names(None) == []


def _make_dev_profile() -> EnvironmentProfile:
    return EnvironmentProfile(
        key="dev",
        display_name="Dev Server",
        base_url="https://mirth.test",
        username="mirthcraft_dev",
        verify_ssl=True,
        policy=PolicyProfile.DEV,
    )


@respx.mock
async def test_full_channels_500_does_not_break_health_or_list() -> None:
    """When GET /api/channels returns 500, idsAndNames + statuses still succeed."""
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"version": "4.5.2"})
    )
    respx.get("https://mirth.test/api/server/status").mock(
        return_value=httpx.Response(200, json={"status": 0})
    )
    respx.get("https://mirth.test/api/system/info").mock(
        return_value=httpx.Response(200, json={"jvmVersion": "17.0.1"})
    )
    respx.get("https://mirth.test/api/channels").mock(
        return_value=httpx.Response(500, text="Invalid UTF-8 middle byte 0x3f")
    )
    respx.get("https://mirth.test/api/channels/idsAndNames").mock(
        return_value=httpx.Response(200, json={"ch-1": "ADT_Inbound", "ch-2": "ORU_Lab"})
    )
    respx.get("https://mirth.test/api/channels/statuses").mock(
        return_value=httpx.Response(
            200,
            json={
                "list": {
                    "dashboardStatus": [
                        {"channelId": "ch-1", "state": "STARTED", "statistics": {"received": 12}},
                    ]
                }
            },
        )
    )

    async with MirthClient(_make_dev_profile(), password="dev-password") as client:
        info = await get_server_info(client)
        assert info["about"] == {"version": "4.5.2"}
        assert info["channel_summary"] == {
            "ok": True,
            "source": "idsAndNames",
            "channel_count": 2,
            "deployed_count": 1,
            "started_count": 1,
        }

        listed = await list_channels(client)
        assert len(listed) == 2
        by_id = {c["id"]: c for c in listed}
        assert by_id["ch-1"]["name"] == "ADT_Inbound"
        assert by_id["ch-1"]["state"] == "STARTED"
        assert by_id["ch-1"]["revision"] is None
        assert by_id["ch-2"]["name"] == "ORU_Lab"
        assert by_id["ch-2"]["state"] is None
        assert by_id["ch-2"]["revision"] is None


@respx.mock
async def test_ids_and_names_500_preserves_partial_server_info_and_doctor_connectivity() -> None:
    """When idsAndNames fails with 500, server info and doctor connectivity still pass."""
    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"version": "4.5.2"})
    )
    respx.get("https://mirth.test/api/server/status").mock(
        return_value=httpx.Response(200, json={"status": 0})
    )
    respx.get("https://mirth.test/api/system/info").mock(
        return_value=httpx.Response(200, json={"jvmVersion": "17.0.1"})
    )
    respx.get("https://mirth.test/api/channels/idsAndNames").mock(
        return_value=httpx.Response(500, text="Server serialization error")
    )
    respx.get("https://mirth.test/api/channels/statuses").mock(
        return_value=httpx.Response(200, json={"list": {"dashboardStatus": []}})
    )

    profile = _make_dev_profile()
    async with MirthClient(profile, password="dev-password") as client:
        info = await get_server_info(client)
        assert info["about"] == {"version": "4.5.2"}
        assert info["status"] == {"status": 0}
        assert info["system_info"] == {"jvmVersion": "17.0.1"}
        summary = info["channel_summary"]
        assert summary["ok"] is False
        assert summary["method"] == "GET"
        assert summary["path"] == "/api/channels/idsAndNames"
        assert summary["status_code"] == 500
        assert "/api/channels/idsAndNames" in summary["detail"]

    checks = await _live_probe(Settings(password="dev-password"), profile, AppDefaults())
    by_name = {c.name: c for c in checks}
    assert by_name["connectivity"].ok is True
    assert by_name["connectivity"].details["engine_version"] == "4.5.2"
    assert "channel_summary" in by_name
    assert by_name["channel_summary"].severity == "warning"
    assert "/api/channels/idsAndNames" in by_name["channel_summary"].message
    assert "500" in by_name["channel_summary"].message


@respx.mock
def test_control_center_test_endpoint_separates_connectivity_from_channel_summary(
    tmp_path: Path,
) -> None:
    app, state = create_control_center_app(home_dir=tmp_path)
    state.session.setup_and_unlock("master-pass-123")
    state.session.upsert_profile(
        key="dev",
        display_name="Dev Server",
        base_url="https://mirth.test",
        username="mirthcraft_dev",
        password="secret-password",
        policy=PolicyProfile.DEV,
        verify_ssl=True,
        capabilities=ProfileCapabilities(read=True),
    )

    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        r_login = client.get(f"/?token={state.launch_token}", follow_redirects=False)
        assert r_login.status_code == 302
        hdrs = {CSRF_HEADER: state.csrf_token}

        # Case A: login + about 200, idsAndNames 500 -> HTTP 200 with channel_summary.ok=False
        respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
        respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
        respx.get("https://mirth.test/api/server/about").mock(
            return_value=httpx.Response(200, json={"version": "4.5.2"})
        )
        respx.get("https://mirth.test/api/channels/idsAndNames").mock(
            return_value=httpx.Response(500, text="Serialization failure")
        )
        respx.get("https://mirth.test/api/channels/statuses").mock(
            return_value=httpx.Response(200, json={"list": {"dashboardStatus": []}})
        )

        res_partial = client.post("/api/admin/profiles/dev/test", json={}, headers=hdrs)
        assert res_partial.status_code == 200
        body = res_partial.json()
        assert body["ok"] is True
        assert body["engine_version"] == "4.5.2"
        assert body["channel_summary"]["ok"] is False
        assert body["channel_summary"]["path"] == "/api/channels/idsAndNames"
        assert body["channel_summary"]["status_code"] == 500
        assert "secret-password" not in res_partial.text

        # Case B: login 401 -> HTTP 502 with path + HTTP 401
        respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(401))
        res_401 = client.post("/api/admin/profiles/dev/test", json={}, headers=hdrs)
        assert res_401.status_code == 502
        assert "POST /api/users/_login failed (HTTP 401)" in res_401.json()["detail"]

        # Case C: wrong port (web UI 8080 returning 405 on login) -> HTTP 502 with path + HTTP 405
        respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(405))
        res_405 = client.post("/api/admin/profiles/dev/test", json={}, headers=hdrs)
        assert res_405.status_code == 502
        assert "POST /api/users/_login failed (HTTP 405)" in res_405.json()["detail"]

        # Case D: about 500 -> HTTP 502 with GET /api/server/about failed (HTTP 500)
        respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
        respx.get("https://mirth.test/api/server/about").mock(return_value=httpx.Response(500))
        res_about = client.post("/api/admin/profiles/dev/test", json={}, headers=hdrs)
        assert res_about.status_code == 502
        assert "GET /api/server/about failed (HTTP 500)" in res_about.json()["detail"]


@respx.mock
async def test_hub_mcp_surfaces_mirth_api_error_as_tool_error(tmp_path: Path) -> None:
    """Hub MCP raises ToolError with method, path, and HTTP status on MirthApiError."""
    _, state = create_control_center_app(home_dir=tmp_path)
    state.session.setup_and_unlock("master-pass-123")
    state.session.upsert_profile(
        key="dev",
        display_name="Dev Server",
        base_url="https://mirth.test",
        username="mirthcraft_dev",
        password="secret-password",
        policy=PolicyProfile.DEV,
        verify_ssl=True,
        capabilities=ProfileCapabilities(read=True),
    )

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"version": "4.5.2"})
    )
    respx.get("https://mirth.test/api/server/status").mock(
        return_value=httpx.Response(200, json={"status": 0})
    )
    respx.get("https://mirth.test/api/system/info").mock(
        return_value=httpx.Response(200, json={"jvmVersion": "17.0.1"})
    )
    respx.get("https://mirth.test/api/channels/idsAndNames").mock(
        return_value=httpx.Response(200, json={"ch-1": "ADT_Inbound"})
    )
    respx.get("https://mirth.test/api/channels/statuses").mock(
        return_value=httpx.Response(200, json={"list": {"dashboardStatus": []}})
    )
    respx.get("https://mirth.test/api/channels").mock(
        return_value=httpx.Response(500, text="Invalid UTF-8 middle byte 0x3f")
    )

    mcp = create_hub_mcp_server(state.hub)

    # get_server_info succeeds even when full /api/channels is 500
    raw_info: Any = await mcp.call_tool("get_server_info", {"target": "dev"})
    if isinstance(raw_info, tuple) and isinstance(raw_info[1], dict):
        parsed = raw_info[1]
    elif hasattr(raw_info, "content"):
        text_blob = "".join(str(item.text) for item in raw_info.content if hasattr(item, "text"))
        parsed = json.loads(text_blob)
    else:
        text_blob = "".join(str(item.text) for item in raw_info if hasattr(item, "text"))
        parsed = json.loads(text_blob)
    assert parsed["about"]["version"] == "4.5.2"
    assert parsed["channel_summary"]["ok"] is True
    assert parsed["channel_summary"]["channel_count"] == 1

    # get_channel_topology still calls full GET /api/channels and surfaces explicit ToolError
    with pytest.raises(ToolError) as exc_info:
        await mcp.call_tool("get_channel_topology", {"target": "dev"})
    assert "GET /api/channels failed (HTTP 500)" in str(exc_info.value)

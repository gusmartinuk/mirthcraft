"""Security and end-to-end tests for the Unified Control Center Hub (MC-141/142/144)."""

from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import TextContent
from starlette.testclient import TestClient

from mirthcraft.config import PolicyProfile
from mirthcraft.core.control_center import CSRF_HEADER, create_control_center_app
from mirthcraft.core.hub_mcp import PINNED_TARGET_VAR
from mirthcraft.core.master_vault import ProfileCapabilities
from mirthcraft.core.tray import start_tray_icon


def test_control_center_html_has_no_dom_xss_sinks() -> None:
    html = resources.files("mirthcraft.data").joinpath("control_center.html").read_text(
        encoding="utf-8"
    )
    assert "innerHTML" not in html
    assert "onclick=" not in html
    assert "onsubmit=" not in html


def test_control_center_html_reconciles_pairings_without_wiping_input() -> None:
    html = resources.files("mirthcraft.data").joinpath("control_center.html").read_text(
        encoding="utf-8"
    )
    assert "dataset.requestId" in html
    assert "pairingDrafts" in html
    assert "lastServersSig" in html
    assert "lastIdeSig" in html
    start = html.index("function renderPairings(")
    end = html.index("function renderClients(", start)
    render_pairings_src = html[start:end]
    assert "root.replaceChildren()" not in render_pairings_src


def test_control_center_refuses_non_loopback_bind(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="loopback"):
        create_control_center_app(home_dir=tmp_path, host="0.0.0.0")


def _auth_client(tmp_path: Path) -> tuple[TestClient, str]:
    app, state = create_control_center_app(home_dir=tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    resp = client.get(f"/?token={state.launch_token}", follow_redirects=False)
    assert resp.status_code == 302
    return client, state.csrf_token


def test_admin_security_guards_host_nonce_origin_csrf(tmp_path: Path) -> None:
    app, state = create_control_center_app(home_dir=tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")

    # DNS-rebinding Host blocked everywhere
    assert client.get("/health", headers={"host": "evil.example:8765"}).status_code == 403
    assert client.post("/mcp", headers={"host": "evil.example:8765"}).status_code == 403

    # Unauthenticated admin blocked
    assert client.get("/api/admin/state").status_code == 401

    # One-time launch token consumed on first exchange
    r1 = client.get(f"/?token={state.launch_token}", follow_redirects=False)
    assert r1.status_code == 302
    fresh = TestClient(app, base_url="http://127.0.0.1:8765")
    r2 = fresh.get(f"/?token={state.launch_token}", follow_redirects=False)
    assert r2.status_code == 401

    # Cross-origin and missing CSRF blocked on mutations
    assert client.post("/api/admin/lock", json={}).status_code == 403
    assert (
        client.post(
            "/api/admin/lock",
            json={},
            headers={CSRF_HEADER: state.csrf_token, "origin": "https://evil.example"},
        ).status_code
        == 403
    )


@respx.mock
def test_control_center_master_vault_edit_toggles_pairing_and_mcp_gate(tmp_path: Path) -> None:
    app, state = create_control_center_app(home_dir=tmp_path)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        # Locked /mcp fails closed with 423 Locked
        locked_mcp = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert locked_mcp.status_code == 423
        assert locked_mcp.json()["vault_locked"] is True

        # Authenticate admin session
        login_r = client.get(f"/?token={state.launch_token}", follow_redirects=False)
        assert login_r.status_code == 302
        hdrs = {CSRF_HEADER: state.csrf_token}

        # Setup Master Vault
        setup = client.post(
            "/api/admin/setup",
            json={"passphrase": "master-secret-999", "ttl": "8h"},
            headers=hdrs,
        )
        assert setup.status_code == 200
        session_key = setup.json()["session_key"]
        assert session_key.startswith("mc_sess_")

        # Add DEV & PROD profiles
        r_dev = client.post(
            "/api/admin/profiles",
            json={
                "key": "oielab-dev",
                "display_name": "OIE 4.7",
                "base_url": "https://127.0.0.1:18443",
                "username": "mirthcraft_dev",
                "password": "dev-pw-secret",
                "policy": "DEV",
                "verify_ssl": False,
            },
            headers=hdrs,
        )
        assert r_dev.status_code == 200
        assert "password" not in r_dev.json()["profile"]

        r_prod = client.post(
            "/api/admin/profiles",
            json={
                "key": "nhs-prod",
                "display_name": "NHS PROD",
                "base_url": "https://mirth.prod:8443",
                "username": "mirthcraft_ro",
                "password": "prod-pw-secret",
                "policy": "PROD",
                "verify_ssl": True,
            },
            headers=hdrs,
        )
        assert r_prod.status_code == 200

        # Non-destructive partial edit (empty password keeps existing secret!)
        r_edit = client.post(
            "/api/admin/profiles",
            json={
                "key": "oielab-dev",
                "display_name": "OIE 4.7 Updated",
                "base_url": "https://127.0.0.1:18443",
                "username": "mirthcraft_dev",
                "password": "",
                "policy": "DEV",
                "verify_ssl": False,
            },
            headers=hdrs,
        )
        assert r_edit.status_code == 200
        assert state.session.get_runtime_profile("oielab-dev")[1] == "dev-pw-secret"

        # PROD capability clamping via Admin API
        r_pcaps = client.post(
            "/api/admin/profiles/nhs-prod/capabilities",
            json={"read": True, "write": True, "deploy": True, "test": True, "logs": False},
            headers=hdrs,
        )
        assert r_pcaps.status_code == 200
        pcaps = r_pcaps.json()["profile"]["capabilities"]
        assert pcaps["write"] is False
        assert pcaps["deploy"] is False
        assert pcaps["test"] is False

        # Live test connection (mocked Mirth)
        respx.post("https://127.0.0.1:18443/api/users/_login").mock(return_value=httpx.Response(200))
        respx.post("https://127.0.0.1:18443/api/users/_logout").mock(
            return_value=httpx.Response(204)
        )
        respx.get("https://127.0.0.1:18443/api/server/about").mock(
            return_value=httpx.Response(200, json={"version": "4.7.0"})
        )
        respx.get("https://127.0.0.1:18443/api/channels/idsAndNames").mock(
            return_value=httpx.Response(200, json={})
        )
        respx.get("https://127.0.0.1:18443/api/channels/statuses").mock(
            return_value=httpx.Response(200, json=[])
        )
        t_resp = client.post("/api/admin/profiles/oielab-dev/test", json={}, headers=hdrs)
        assert t_resp.status_code == 200
        assert t_resp.json()["engine_version"] == "4.7.0"

        # Dual-mode AI Auth: pairing request -> code-confirmed Approve -> one-time delivery
        pair_req = client.post("/api/pair/request", json={"client_name": "VS Code Copilot"})
        assert pair_req.status_code == 200
        rid = pair_req.json()["request_id"]
        pair_code = pair_req.json()["code"]
        assert "-" in pair_code
        assert client.get(f"/api/pair/poll/{rid}").json()["status"] == "pending"

        # M3: Missing or wrong verification code must be rejected with 400
        bad_code = client.post(
            f"/api/admin/pair/{rid}/approve",
            json={"ttl": "8h", "code": "000-XXX"},
            headers=hdrs,
        )
        assert bad_code.status_code == 400

        app_resp = client.post(
            f"/api/admin/pair/{rid}/approve",
            json={"ttl": "8h", "code": pair_code},
            headers=hdrs,
        )
        assert app_resp.status_code == 200

        poll_ok = client.get(f"/api/pair/poll/{rid}").json()
        assert poll_ok["status"] == "approved"
        pair_token = poll_ok["token"]
        assert pair_token.startswith("mc_pair_")

        # Second poll must NOT re-deliver token!
        poll_again = client.get(f"/api/pair/poll/{rid}").json()
        assert poll_again["status"] == "delivered"
        assert "token" not in poll_again

        # M6: MCP Bearer token alone MUST NOT grant access to Admin Plane
        unauth_client = TestClient(app, base_url="http://127.0.0.1:8765")
        assert (
            unauth_client.get(
                "/api/admin/state",
                headers={"Authorization": f"Bearer {session_key}"},
            ).status_code
            == 401
        )
        assert (
            unauth_client.get(
                "/api/admin/state",
                headers={"Authorization": f"Bearer {pair_token}"},
            ).status_code
            == 401
        )

        # Bearer token verification on /mcp
        assert client.post("/mcp", json={}).status_code == 401
        assert state.is_valid_mcp_bearer(session_key) is True
        assert state.is_valid_mcp_bearer(pair_token) is True

        # Live toggle OFF disables target immediately
        client.post("/api/admin/profiles/nhs-prod/toggle", json={"enabled": False}, headers=hdrs)
        assert state.session.active_profile_keys() == ["oielab-dev"]

        # Pinned target check refuses cross-target access
        tok_ctx = PINNED_TARGET_VAR.set("oielab-dev")
        try:
            with pytest.raises(PermissionError, match="pinned"):
                state.hub.resolve_target("nhs-prod")
        finally:
            PINNED_TARGET_VAR.reset(tok_ctx)

        # Lock Vault invalidates everything and /mcp returns 423 Locked again
        assert client.post("/api/admin/lock", json={}, headers=hdrs).status_code == 200
        assert state.is_valid_mcp_bearer(session_key) is False
        assert state.is_valid_mcp_bearer(pair_token) is False
        assert client.post("/mcp", json={}).status_code == 423


def test_tray_gracefully_skips_when_headless(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    ok, msg = start_tray_icon(open_url="http://127.0.0.1:8765", on_quit=lambda: None)
    assert ok is False
    assert "display" in msg.lower() or "tray" in msg.lower()


def test_capabilities_allow_matrix() -> None:
    caps = ProfileCapabilities(read=True, write=False, deploy=False, test=False, logs=False)
    assert caps.allows_tool("list_channels", PolicyProfile.DEV) is True
    assert caps.allows_tool("push_channel", PolicyProfile.DEV) is False
    assert caps.allows_tool("deploy_channels", PolicyProfile.DEV) is False
    assert caps.allows_tool("search_server_logs", PolicyProfile.DEV) is False


async def test_live_streamable_http_mcp_through_control_center_hub(tmp_path: Path) -> None:
    """Real MCP SDK client talks to /mcp and /mcp/<profile> with live capability enforcement."""
    import asyncio
    import json
    import socket

    import uvicorn

    app, state = create_control_center_app(home_dir=tmp_path)
    state.session.setup_and_unlock("master-secret-999")
    session_key = state.mint_session_key()
    state.session.upsert_profile(
        key="oielab-dev",
        display_name="OIE 4.7",
        base_url="https://127.0.0.1:18443",
        username="mirthcraft_dev",
        password="dev-pw-secret",
        policy=PolicyProfile.DEV,
        verify_ssl=False,
        capabilities=ProfileCapabilities(read=True, write=False, deploy=False, test=False),
    )

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve())
    try:
        # Wait briefly for server bind
        for _ in range(40):
            if server.started:
                break
            await asyncio.sleep(0.05)
        assert server.started

        headers = {"Authorization": f"Bearer {session_key}"}
        hc_raw: Any = httpx.AsyncClient(headers=headers, timeout=15.0)
        async with hc_raw as hc:
            # 1. Unified /mcp endpoint
            async with (
                streamable_http_client(
                    f"http://127.0.0.1:{port}/mcp", http_client=hc
                ) as (r, w),
                ClientSession(r, w) as mcp_sess,
            ):
                init = await mcp_sess.initialize()
                assert init.server_info.name == "mirthcraft"
                targets_res = await mcp_sess.call_tool("list_targets", {})
                first = targets_res.content[0]
                assert isinstance(first, TextContent)
                payload = json.loads(first.text)
                assert payload["ok"] is True
                assert payload["count"] == 1
                assert payload["targets"][0]["key"] == "oielab-dev"

                # Live Write=False blocks push_channel and records blocked activity!
                push_res = await mcp_sess.call_tool(
                    "push_channel", {"channel_dir": "nope", "dry_run": True}
                )
                assert push_res.is_error is True
                p_first = push_res.content[0]
                assert isinstance(p_first, TextContent)
                assert "disabled" in p_first.text.lower()
                assert any(
                    a["tool"] == "push_channel" and a["status"] == "blocked"
                    for a in state.hub.list_activity()
                )

            # 2. Pinned /mcp/oielab-dev endpoint
            async with (
                streamable_http_client(
                    f"http://127.0.0.1:{port}/mcp/oielab-dev", http_client=hc
                ) as (r, w),
                ClientSession(r, w) as pinned_sess,
            ):
                await pinned_sess.initialize()
                t_res = await pinned_sess.call_tool("list_targets", {})
                t_first = t_res.content[0]
                assert isinstance(t_first, TextContent)
                p_data = json.loads(t_first.text)
                assert p_data["pinned_target"] == "oielab-dev"

                # H1: Write=False on oielab-dev omits push/rollback from list_tools()!
                listed_tools = {t.name for t in (await pinned_sess.list_tools()).tools}
                assert "list_channels" in listed_tools
                assert "push_channel" not in listed_tools
                assert "rollback_channel_revision" not in listed_tools

            # 3. H1: PROD-only / pinned PROD omits ALL write/deploy/control/test/rollback tools!
            state.session.upsert_profile(
                key="nhs-prod",
                display_name="NHS PROD",
                base_url="https://mirth.prod:8443",
                username="mirthcraft_ro",
                password="prod-pw-secret",
                policy=PolicyProfile.PROD,
                verify_ssl=True,
            )
            state.session.set_enabled("oielab-dev", False)
            async with (
                streamable_http_client(
                    f"http://127.0.0.1:{port}/mcp", http_client=hc
                ) as (r, w),
                ClientSession(r, w) as prod_sess,
            ):
                await prod_sess.initialize()
                prod_tools = {t.name for t in (await prod_sess.list_tools()).tools}
                assert "list_channels" in prod_tools
                assert "compare_channels" in prod_tools
                assert "list_channel_revisions" in prod_tools
                for forbidden in (
                    "push_channel",
                    "push_code_template",
                    "push_global_scripts",
                    "deploy_channels",
                    "control_channel",
                    "run_test_scenario",
                    "rollback_channel_revision",
                ):
                    assert forbidden not in prod_tools

                # M6: Calling a disabled target over /mcp fails closed!
                dis_res = await prod_sess.call_tool("list_channels", {"target": "oielab-dev"})
                assert dis_res.is_error is True
                d_first = dis_res.content[0]
                assert isinstance(d_first, TextContent)
                assert "disabled" in d_first.text.lower()
    finally:
        server.should_exit = True
        await task


def test_host_docker_internal_allowed_only_on_mcp_never_on_admin(tmp_path: Path) -> None:
    app, state = create_control_center_app(home_dir=tmp_path)
    client = TestClient(app, base_url="http://127.0.0.1:8765")
    docker_hdr = {"host": "host.docker.internal:8765"}

    # Admin plane & health strictly refuse host.docker.internal (403)
    assert client.get("/health", headers=docker_hdr).status_code == 403
    assert client.get("/api/admin/state", headers=docker_hdr).status_code == 403

    # /mcp accepts host.docker.internal (fails closed 423 when locked, 401 without Bearer)
    assert client.post("/mcp", headers=docker_hdr, json={}).status_code == 423
    state.session.setup_and_unlock("master-pass-1234")
    state.mint_session_key()
    assert client.post("/mcp", headers=docker_hdr, json={}).status_code == 401


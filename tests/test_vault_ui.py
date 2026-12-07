from __future__ import annotations

import re
from pathlib import Path

import httpx
import pytest
import respx
from starlette.testclient import TestClient

from mirthcraft.config import PolicyProfile
from mirthcraft.core.vault import (
    ProfileVault,
    VaultProfilePayload,
    VaultSessionStore,
)
from mirthcraft.core.vault_ui import (
    CSRF_HEADER_NAME,
    BearerAuthMiddleware,
    create_vault_ui_app,
)

_FAST_N = 1 << 10


def _extract_csrf(html: str) -> str:
    match = re.search(r'const CSRF = "([^"]+)"', html)
    assert match is not None
    return match.group(1)


def _setup_client(tmp_path: Path) -> tuple[TestClient, str, ProfileVault, VaultSessionStore]:
    vault = ProfileVault(tmp_path / "vault")
    store = VaultSessionStore()
    app, token = create_vault_ui_app(vault, store, scrypt_n=_FAST_N)
    client = TestClient(app)
    return client, token, vault, store


def test_vault_ui_requires_launch_token_and_blocks_dns_rebinding(tmp_path: Path) -> None:
    client, token, _, _ = _setup_client(tmp_path)

    # Unauthenticated root & API rejected.
    assert client.get("/").status_code == 401
    assert client.get("/api/profiles").status_code == 401

    # DNS rebinding Host header rejected with 403.
    bad_host = client.get(f"/?token={token}", headers={"Host": "evil.attacker.example"})
    assert bad_host.status_code == 403

    # Valid launch token exchanges into HttpOnly + SameSite=Strict cookie (one-time).
    auth_res = client.get(f"/?token={token}", follow_redirects=False)
    assert auth_res.status_code == 302
    assert "httponly" in auth_res.headers.get("set-cookie", "").lower()
    assert "samesite=strict" in auth_res.headers.get("set-cookie", "").lower()
    assert auth_res.headers.get("x-frame-options") == "DENY"
    assert "frame-ancestors 'none'" in auth_res.headers.get("content-security-policy", "")

    # Reusing the launch token from a fresh client must fail (401).
    second_client = TestClient(client.app)
    reuse = second_client.get(f"/?token={token}", follow_redirects=False)
    assert reuse.status_code == 401


def test_vault_ui_html_has_no_innerhtml_sinks() -> None:
    """Guard against DOM XSS regressions in the offline Vault UI."""
    ui_html = (
        Path(__file__).resolve().parents[1] / "src" / "mirthcraft" / "data" / "vault_ui.html"
    ).read_text(encoding="utf-8")
    assert "innerHTML" not in ui_html
    assert "onclick=" not in ui_html
    assert "onsubmit=" not in ui_html


def test_vault_ui_enforces_csrf_origin_and_write_only_secrets(tmp_path: Path) -> None:
    client, token, _, _ = _setup_client(tmp_path)
    client.get(f"/?token={token}")
    html_page = client.get("/").text
    csrf = _extract_csrf(html_page)

    payload = {
        "key": "oie-dev",
        "display_name": "OIE 4.7 Lab",
        "base_url": "https://127.0.0.1:18443",
        "username": "mirthcraft_dev",
        "password": "VerySecretPassword!42",
        "policy": "DEV",
        "verify_ssl": False,
        "passphrase": "vault-master-passphrase",
        "unlock_now": True,
    }

    # Missing CSRF -> 403.
    assert client.post("/api/profiles", json=payload).status_code == 403

    # Foreign Origin -> 403.
    assert (
        client.post(
            "/api/profiles",
            json=payload,
            headers={CSRF_HEADER_NAME: csrf, "Origin": "https://evil.example"},
        ).status_code
        == 403
    )

    # Valid CSRF + localhost Origin -> 200, and response leaks ZERO secrets.
    ok_res = client.post(
        "/api/profiles",
        json=payload,
        headers={CSRF_HEADER_NAME: csrf, "Origin": "http://127.0.0.1:8765"},
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["ok"] is True

    listing = client.get("/api/profiles").text
    assert "oie-dev" in listing
    assert "VerySecretPassword!42" not in listing
    assert "mirthcraft_dev" not in listing
    assert "18443" not in listing

    # Lock -> Unlock -> Delete lifecycle.
    assert client.post("/api/profiles/oie-dev/lock", headers={CSRF_HEADER_NAME: csrf}).json()[
        "was_unlocked"
    ] is True
    bad_pw = client.post(
        "/api/profiles/oie-dev/unlock",
        json={"passphrase": "wrong-passphrase", "ttl": "1h"},
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert bad_pw.status_code == 400

    good_pw = client.post(
        "/api/profiles/oie-dev/unlock",
        json={"passphrase": "vault-master-passphrase", "ttl": "1h"},
        headers={CSRF_HEADER_NAME: csrf},
    )
    assert good_pw.status_code == 200
    assert good_pw.json()["unlocked"] is True


@respx.mock
def test_vault_ui_live_connection_test_without_leaking_secrets(tmp_path: Path) -> None:
    client, token, vault, store = _setup_client(tmp_path)
    vault.save_profile(
        VaultProfilePayload(
            key="lab",
            display_name="Lab",
            base_url="https://mirth.test",
            username="mirthcraft_dev",
            password="HiddenMirthPassword!77",
            verify_ssl=True,
            policy=PolicyProfile.DEV,
        ),
        "vault-passphrase-ok",
        scrypt_n=_FAST_N,
    )
    store.unlock(vault, "lab", "vault-passphrase-ok", ttl_seconds=300)

    respx.post("https://mirth.test/api/users/_login").mock(return_value=httpx.Response(200))
    respx.post("https://mirth.test/api/users/_logout").mock(return_value=httpx.Response(204))
    respx.get("https://mirth.test/api/server/about").mock(
        return_value=httpx.Response(200, json={"version": "4.7.0"})
    )
    respx.get("https://mirth.test/api/channels").mock(
        return_value=httpx.Response(
            200,
            json={"list": {"channel": [{"id": "uuid-1", "name": "NHS_01"}]}},
        )
    )

    client.get(f"/?token={token}")
    csrf = _extract_csrf(client.get("/").text)
    res = client.post("/api/profiles/lab/test", json={}, headers={CSRF_HEADER_NAME: csrf})
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["engine_version"] == "4.7.0"
    assert body["channel_count"] == 1
    assert "HiddenMirthPassword!77" not in res.text
    assert "mirth.test" not in res.text


def test_bearer_auth_middleware_fail_closed() -> None:
    from starlette.applications import Starlette
    from starlette.responses import JSONResponse
    from starlette.routing import Route

    async def ok_endpoint(_request: object) -> JSONResponse:
        return JSONResponse({"ok": True})

    inner = Starlette(routes=[Route("/mcp", ok_endpoint)])
    wrapped = BearerAuthMiddleware(inner, "0123456789abcdef0123456789abcdef")
    tc = TestClient(wrapped)

    assert tc.get("/mcp").status_code == 401
    assert tc.get("/mcp", headers={"Authorization": "Bearer wrong-token"}).status_code == 401
    assert (
        tc.get(
            "/mcp",
            headers={"Authorization": "Bearer 0123456789abcdef0123456789abcdef"},
        ).status_code
        == 200
    )

    with pytest.raises(ValueError, match="at least 16"):
        BearerAuthMiddleware(inner, "too-short")


def test_cli_ui_refuses_non_loopback_and_vault_list(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from mirthcraft.cli import main

    # Non-loopback bind must be refused on both ui and unlock (ADR-0013).
    code = main(["ui", "--host", "0.0.0.0", "--no-browser", "--vault-dir", str(tmp_path)])
    assert code == 2
    assert "loopback" in capsys.readouterr().err.lower()

    code_unlock = main(["unlock", "dev", "--host", "0.0.0.0", "--vault-dir", str(tmp_path)])
    assert code_unlock == 2
    assert "loopback" in capsys.readouterr().err.lower()

    code_remote_nobearer = main(
        [
            "unlock",
            "dev",
            "--host",
            "0.0.0.0",
            "--allow-remote-bind",
            "--no-bearer-auth",
            "--vault-dir",
            str(tmp_path),
        ]
    )
    assert code_remote_nobearer == 2
    assert "no-bearer-auth" in capsys.readouterr().err.lower()

    # Empty vault list returns 0 with JSON [].
    code2 = main(["vault", "list", "--vault-dir", str(tmp_path), "--json"])
    assert code2 == 0
    assert capsys.readouterr().out.strip() == "[]"


def test_create_mcp_server_from_runtime_vault_profile_respects_prod_gate(
    tmp_path: Path, settings_factory: object
) -> None:
    import asyncio

    from mirthcraft.server import create_mcp_server

    payload = VaultProfilePayload(
        key="prod-vault",
        display_name="Hospital PROD",
        base_url="https://mirth.prod.example:8443",
        username="mirthcraft_ro",
        password="ProdOnlyPassword!99",
        verify_ssl=True,
        policy=PolicyProfile.PROD,
    )
    env_prof, runtime_pw = payload.to_environment_profile()
    server = create_mcp_server(runtime_profile=(env_prof, runtime_pw))
    tool_names = {t.name for t in asyncio.run(server.list_tools())}
    assert "list_channels" in tool_names
    assert "push_channel" not in tool_names
    assert "deploy_channels" not in tool_names
    assert "control_channel" not in tool_names


def test_doctor_warns_on_prod_plaintext_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mirthcraft.config import Settings
    from mirthcraft.tools.doctor import run_doctor

    cfg = tmp_path / "environments.yaml"
    cfg.write_text(
        "profiles:\n"
        "  prod:\n"
        "    display_name: Hospital PROD\n"
        "    base_url: https://mirth.prod.example:8443\n"
        "    username: mirthcraft_ro\n"
        "    password_env: MIRTHCRAFT_PROD_PASSWORD\n"
        "    verify_ssl: true\n"
        "    policy: PROD\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("MIRTHCRAFT_PROD_PASSWORD", "ProdSecret123!")
    settings = Settings(
        config=cfg,
        target="prod",
        workspace=tmp_path / "ws",
        audit_dir=tmp_path / "audit",
    )
    report = run_doctor(settings, offline=True)
    iso = [c for c in report.checks if c.name == "credential_isolation"]
    assert len(iso) == 1
    assert iso[0].severity == "warning"
    assert "ADR-0013" in (iso[0].hint or "")

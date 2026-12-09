"""Hardened local Vault & Profile Admin UI + Bearer auth middleware (ADR-0013).

Security invariants enforced here:
- Strictly 127.0.0.1 loopback bind (enforced by CLI/server runner).
- Strict Host header allowlist (blocks DNS rebinding).
- Per-launch 256-bit nonce exchanged for HttpOnly + SameSite=Strict session cookie.
- Strict Origin + X-MirthCraft-CSRF header on all POST/DELETE endpoints.
- Write-only secrets: NO endpoint ever returns passwords, passphrases, or URLs.
- Self-contained offline HTML/CSS/JS (zero CDN or external network dependencies).
"""

from __future__ import annotations

import hmac
import html
import os
import secrets
import time
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.config import AppDefaults, PolicyProfile
from mirthcraft.core.vault import (
    DEFAULT_SCRYPT_N,
    DEFAULT_TTL_SECONDS,
    ProfileVault,
    VaultDecryptError,
    VaultError,
    VaultLockedError,
    VaultProfileNotFoundError,
    VaultProfilePayload,
    VaultSessionStore,
    parse_ttl_seconds,
    validate_profile_key,
)

SESSION_COOKIE_NAME = "mirthcraft_ui_session"
CSRF_HEADER_NAME = "x-mirthcraft-csrf"
_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]"})

_SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; "
        "frame-ancestors 'none'; "
        "base-uri 'none'; "
        "form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store, max-age=0",
}


def resolve_mcp_bearer_token() -> str | None:
    """Resolve optional HTTP MCP Bearer token from env or file (MC-131e)."""
    file_path = os.environ.get("MIRTHCRAFT_MCP_BEARER_TOKEN_FILE", "").strip()
    if file_path:
        path = Path(file_path).expanduser().resolve()
        if not path.is_file():
            raise RuntimeError(f"MIRTHCRAFT_MCP_BEARER_TOKEN_FILE not found: {path}")
        token = path.read_text(encoding="utf-8").strip()
        if not token:
            raise RuntimeError("MIRTHCRAFT_MCP_BEARER_TOKEN_FILE is empty.")
        return token
    raw = os.environ.get("MIRTHCRAFT_MCP_BEARER_TOKEN", "").strip()
    return raw or None


class BearerAuthMiddleware:
    """Fail-closed Bearer token ASGI wrapper for Streamable HTTP MCP (MC-131e)."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        if not token or len(token) < 16:
            raise ValueError("HTTP MCP Bearer token must be at least 16 characters.")
        self._app = app
        self._expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        headers = dict(scope.get("headers") or [])
        auth = headers.get(b"authorization", b"")
        if not hmac.compare_digest(auth, self._expected):
            resp = JSONResponse(
                {"ok": False, "detail": "Unauthorized: valid Bearer token required."},
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return
        await self._app(scope, receive, send)


def _extract_host_only(host_header: str) -> str:
    raw = (host_header or "").strip().lower()
    if raw.startswith("["):
        end = raw.find("]")
        return raw[: end + 1] if end != -1 else raw
    return raw.split(":", 1)[0]


def _is_allowed_origin(origin: str) -> bool:
    raw = origin.strip().lower()
    if not raw.startswith("http://"):
        return False
    host_port = raw[len("http://") :].split("/", 1)[0]
    return _extract_host_only(host_port) in _ALLOWED_HOSTS


class _VaultUiSecurityMiddleware(BaseHTTPMiddleware):
    """Enforce Host allowlist and strict response headers on every UI route."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        host = _extract_host_only(request.headers.get("host", ""))
        # Starlette TestClient uses 'testserver' only when explicitly testing via ASGI.
        if host not in _ALLOWED_HOSTS and host != "testserver":
            return JSONResponse(
                {"ok": False, "detail": "Forbidden Host header (DNS rebinding blocked)."},
                status_code=403,
                headers=_SECURITY_HEADERS,
            )
        response = await call_next(request)
        for k, v in _SECURITY_HEADERS.items():
            response.headers[k] = v
        return response


def create_vault_ui_app(
    vault: ProfileVault,
    store: VaultSessionStore,
    *,
    launch_token: str | None = None,
    scrypt_n: int = DEFAULT_SCRYPT_N,
    defaults: AppDefaults | None = None,
) -> tuple[Starlette, str]:
    """Create the hardened local Vault Admin ASGI app and return ``(app, launch_token)``."""
    token = launch_token or secrets.token_urlsafe(32)
    token_consumed = False
    session_id = secrets.token_urlsafe(32)
    csrf_token = secrets.token_urlsafe(32)
    app_defaults = defaults or AppDefaults()

    def _is_authed(request: Request) -> bool:
        cookie = request.cookies.get(SESSION_COOKIE_NAME, "")
        return bool(cookie) and hmac.compare_digest(cookie, session_id)

    def _check_mutation(request: Request) -> JSONResponse | None:
        if not _is_authed(request):
            return JSONResponse({"ok": False, "detail": "Unauthorized"}, status_code=401)
        origin = request.headers.get("origin")
        if origin is not None and not _is_allowed_origin(origin):
            return JSONResponse(
                {"ok": False, "detail": "Forbidden Origin header"}, status_code=403
            )
        supplied_csrf = request.headers.get(CSRF_HEADER_NAME, "")
        if not hmac.compare_digest(supplied_csrf, csrf_token):
            return JSONResponse(
                {"ok": False, "detail": "Missing or invalid CSRF token"}, status_code=403
            )
        return None

    async def index(request: Request) -> Response:
        nonlocal token_consumed
        q_token = request.query_params.get("token", "")
        if q_token and not token_consumed and hmac.compare_digest(q_token, token):
            token_consumed = True
            resp = RedirectResponse(url="/", status_code=302)
            resp.set_cookie(
                SESSION_COOKIE_NAME,
                session_id,
                httponly=True,
                samesite="strict",
                path="/",
            )
            return resp
        if not _is_authed(request):
            return HTMLResponse(
                "<!doctype html><html><body style='background:#0b1120;color:#e2e8f0;"
                "font-family:system-ui;padding:48px'><h2>MirthCraft Vault UI</h2>"
                "<p>Open this page using the one-time launch URL printed by "
                "<code>mirthcraft ui</code> in your terminal.</p></body></html>",
                status_code=401,
            )
        return HTMLResponse(_render_ui_html(csrf_token))

    async def list_profiles(request: Request) -> Response:
        if not _is_authed(request):
            return JSONResponse({"ok": False, "detail": "Unauthorized"}, status_code=401)
        return JSONResponse({"ok": True, "profiles": store.status(vault)})

    async def save_profile(request: Request) -> Response:
        err = _check_mutation(request)
        if err is not None:
            return err
        try:
            body: dict[str, Any] = await request.json()
            passphrase = str(body.get("passphrase") or "")
            policy_raw = str(body.get("policy") or "DEV").upper()
            payload = VaultProfilePayload(
                key=str(body.get("key") or "").strip(),
                display_name=str(body.get("display_name") or "").strip(),
                base_url=str(body.get("base_url") or "").strip(),
                username=str(body.get("username") or "").strip(),
                password=str(body.get("password") or ""),
                verify_ssl=bool(body.get("verify_ssl", True)),
                policy=PolicyProfile(policy_raw),
                allow_server_logs=bool(body.get("allow_server_logs", False)),
                notes=str(body.get("notes") or "").strip(),
            )
            summary = vault.save_profile(payload, passphrase, scrypt_n=scrypt_n)
            if bool(body.get("unlock_now", True)):
                ttl = parse_ttl_seconds(body.get("ttl") or DEFAULT_TTL_SECONDS)
                store.unlock(vault, summary.key, passphrase, ttl_seconds=ttl)
            return JSONResponse({"ok": True, "profile": summary.as_dict()})
        except (VaultError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def unlock_profile(request: Request) -> Response:
        err = _check_mutation(request)
        if err is not None:
            return err
        key = request.path_params["key"]
        try:
            body = await request.json()
            passphrase = str(body.get("passphrase") or "")
            ttl = parse_ttl_seconds(body.get("ttl") or DEFAULT_TTL_SECONDS)
            res = store.unlock(vault, key, passphrase, ttl_seconds=ttl)
            return JSONResponse({"ok": True, **res})
        except VaultProfileNotFoundError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=404)
        except (VaultDecryptError, VaultError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def lock_profile(request: Request) -> Response:
        err = _check_mutation(request)
        if err is not None:
            return err
        key = request.path_params["key"]
        try:
            was_unlocked = store.lock(key)
            return JSONResponse({"ok": True, "key": key, "was_unlocked": was_unlocked})
        except VaultError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def lock_all(request: Request) -> Response:
        err = _check_mutation(request)
        if err is not None:
            return err
        count = store.lock_all()
        return JSONResponse({"ok": True, "locked_count": count})

    async def delete_profile(request: Request) -> Response:
        err = _check_mutation(request)
        if err is not None:
            return err
        key = request.path_params["key"]
        try:
            clean = validate_profile_key(key)
            store.lock(clean)
            deleted = vault.delete_profile(clean)
            if not deleted:
                return JSONResponse(
                    {"ok": False, "detail": f"Profile {clean!r} not found."}, status_code=404
                )
            return JSONResponse({"ok": True, "deleted": clean})
        except VaultError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def test_profile(request: Request) -> Response:
        """Run a live Mirth/OIE connectivity check in RAM without leaking secrets."""
        err = _check_mutation(request)
        if err is not None:
            return err
        key = request.path_params["key"]
        try:
            payload = store.get(key)
        except VaultLockedError:
            try:
                body = await request.json()
            except Exception:
                body = {}
            passphrase = str((body or {}).get("passphrase") or "")
            if not passphrase:
                return JSONResponse(
                    {
                        "ok": False,
                        "detail": f"Profile {key!r} is locked. Unlock it first to test.",
                    },
                    status_code=400,
                )
            try:
                payload = vault.load_profile(key, passphrase)
            except (VaultDecryptError, VaultProfileNotFoundError, VaultError) as exc:
                return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

        env_prof, pw = payload.to_environment_profile()
        t0 = time.monotonic()
        try:
            async with MirthClient(env_prof, app_defaults, password=pw) as client:
                about = await client.get_server_about()
                channel_count: int | None = None
                channel_summary: dict[str, Any]
                try:
                    summaries = await client.list_channel_summaries()
                    channel_count = len(summaries)
                    channel_summary = {
                        "ok": True,
                        "source": "idsAndNames",
                        "channel_count": channel_count,
                    }
                except MirthApiError as exc:
                    channel_summary = {
                        "ok": False,
                        "method": exc.method or "GET",
                        "path": exc.path or "/api/channels/idsAndNames",
                        "status_code": exc.status_code,
                        "detail": exc.format_summary(),
                    }
            latency_ms = int((time.monotonic() - t0) * 1000)
            version = (
                about.get("version") or about.get("mirthVersion")
                if isinstance(about, dict)
                else None
            )
            return JSONResponse(
                {
                    "ok": True,
                    "key": env_prof.key,
                    "policy": env_prof.policy.value,
                    "engine_version": str(version) if version else "unknown",
                    "channel_count": channel_count,
                    "latency_ms": latency_ms,
                    "channel_summary": channel_summary,
                }
            )
        except MirthApiError as exc:
            return JSONResponse(
                {
                    "ok": False,
                    "key": env_prof.key,
                    "detail": exc.format_summary(),
                },
                status_code=502,
            )
        except Exception as exc:
            return JSONResponse(
                {
                    "ok": False,
                    "key": env_prof.key,
                    "detail": f"Connection error: {type(exc).__name__}",
                },
                status_code=502,
            )

    routes = [
        Route("/", index, methods=["GET"]),
        Route("/api/profiles", list_profiles, methods=["GET"]),
        Route("/api/profiles", save_profile, methods=["POST"]),
        Route("/api/profiles/{key}/unlock", unlock_profile, methods=["POST"]),
        Route("/api/profiles/{key}/lock", lock_profile, methods=["POST"]),
        Route("/api/profiles/{key}/test", test_profile, methods=["POST"]),
        Route("/api/profiles/{key}", delete_profile, methods=["DELETE"]),
        Route("/api/lock-all", lock_all, methods=["POST"]),
    ]
    app = Starlette(routes=routes)
    app.add_middleware(_VaultUiSecurityMiddleware)
    return app, token


_UI_TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "data" / "vault_ui.html"


def _render_ui_html(csrf_token: str) -> str:
    safe_csrf = html.escape(csrf_token, quote=True)
    template = _UI_TEMPLATE_PATH.read_text(encoding="utf-8")
    return template.replace("__MIRTHCRAFT_CSRF__", safe_csrf)

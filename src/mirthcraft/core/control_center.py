"""Unified Control Center Hub: Admin Web UI + Live Multi-Target MCP Gateway (MC-141/142)."""

from __future__ import annotations

import hmac
import secrets
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Receive, Scope, Send

from mirthcraft import __version__
from mirthcraft.client.endpoints import ApiPaths
from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.config import AppDefaults, PolicyProfile
from mirthcraft.core.hub_mcp import PINNED_TARGET_VAR, HubRuntime, create_hub_mcp_server
from mirthcraft.core.master_vault import (
    DEFAULT_SESSION_TTL,
    MasterVault,
    MasterVaultSession,
    ProfileCapabilities,
)
from mirthcraft.core.vault import (
    VaultDecryptError,
    VaultError,
    VaultProfileNotFoundError,
    validate_profile_key,
)
from mirthcraft.core.vault_ui import _ALLOWED_HOSTS, _extract_host_only, _is_allowed_origin


def _is_loopback_host(host_header: str | None) -> bool:
    if not host_header:
        return False
    return _extract_host_only(host_header) in _ALLOWED_HOSTS


def _is_loopback_origin(origin: str) -> bool:
    return _is_allowed_origin(origin)


_MCP_EXTRA_HOSTS = frozenset({"host.docker.internal"})


def _is_mcp_allowed_host(host_header: str | None) -> bool:
    """Allow loopback hosts plus host.docker.internal strictly on Bearer-gated /mcp."""
    if not host_header:
        return False
    host_only = _extract_host_only(host_header)
    return host_only in _ALLOWED_HOSTS or host_only in _MCP_EXTRA_HOSTS

COOKIE_NAME = "mirthcraft_hub_session"
CSRF_HEADER = "x-mirthcraft-csrf"
MAX_PENDING_PAIRINGS = 20
PAIRING_TTL_SECONDS = 300
PAIRED_TOKEN_DEFAULT_TTL = 8 * 3600

_TTL_MAP: dict[str, int] = {
    "1h": 3600,
    "4h": 4 * 3600,
    "8h": 8 * 3600,
}

_PAIR_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def _make_pairing_code() -> str:
    left = "".join(secrets.choice("23456789") for _ in range(3))
    right = "".join(secrets.choice(_PAIR_ALPHABET) for _ in range(3))
    return f"{left}-{right}"


@dataclass
class PairingRequest:
    request_id: str
    code: str
    client_name: str
    created_at: str
    expires_at: float
    status: str = "pending"  # pending | approved | denied | delivered
    client_id: str | None = None
    issued_token: str | None = None


@dataclass
class PairedClient:
    client_id: str
    client_name: str
    token: str
    approved_at: str
    expires_at: float


class ControlCenterState:
    """In-memory security & auth state for the unified Control Center Hub."""

    def __init__(
        self,
        session: MasterVaultSession,
        *,
        host: str = "127.0.0.1",
        port: int = 8765,
    ) -> None:
        self.session = session
        self.host = host
        self.port = port
        self.base_url = f"http://{host}:{port}"
        self.launch_token = secrets.token_urlsafe(32)
        self.launch_token_consumed = False
        self.session_cookie = secrets.token_urlsafe(32)
        self.csrf_token = secrets.token_urlsafe(24)

        # Dual-mode MCP auth (Option A): active Session Key + approved Paired Clients.
        self.mcp_session_key: str | None = None
        self.pending_pairings: dict[str, PairingRequest] = {}
        self.paired_clients: dict[str, PairedClient] = {}

        self.hub = HubRuntime(session, control_center_url=self.base_url)

    def mint_session_key(self) -> str:
        """Load or create the persistent vault-encrypted MCP session key."""
        if self.session.is_unlocked():
            self.mcp_session_key = self.session.get_or_create_session_key()
        else:
            self.mcp_session_key = f"mc_sess_{secrets.token_urlsafe(24)}"
        return self.mcp_session_key

    def rotate_session_key(self) -> str:
        """Explicitly rotate the MCP session key and persist inside vault.enc."""
        if self.session.is_unlocked():
            self.mcp_session_key = self.session.rotate_session_key()
        else:
            self.mcp_session_key = f"mc_sess_{secrets.token_urlsafe(24)}"
        return self.mcp_session_key

    def revoke_all_mcp_tokens(self) -> None:
        self.mcp_session_key = None
        self.paired_clients.clear()
        self.pending_pairings.clear()

    def _prune_pairings(self) -> None:
        now = time.monotonic()
        expired_req = [
            rid for rid, req in self.pending_pairings.items() if now >= req.expires_at
        ]
        for rid in expired_req:
            del self.pending_pairings[rid]
        expired_clients = [
            cid for cid, cl in self.paired_clients.items() if now >= cl.expires_at
        ]
        for cid in expired_clients:
            del self.paired_clients[cid]

    def create_pairing_request(self, client_name: str) -> PairingRequest:
        self._prune_pairings()
        if len(self.pending_pairings) >= MAX_PENDING_PAIRINGS:
            raise ValueError("Too many pending pairing requests; wait or clear in Control Center.")
        clean_name = (client_name or "AI Client").strip()[:64] or "AI Client"
        req = PairingRequest(
            request_id=secrets.token_urlsafe(16),
            code=_make_pairing_code(),
            client_name=clean_name,
            created_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            expires_at=time.monotonic() + PAIRING_TTL_SECONDS,
        )
        self.pending_pairings[req.request_id] = req
        return req

    def mint_launch_url(self) -> str:
        """Mint a fresh one-time launch token URL (for tray reopen without 401)."""
        self.launch_token = secrets.token_urlsafe(32)
        self.launch_token_consumed = False
        return f"{self.base_url}/?token={self.launch_token}"

    def approve_pairing(
        self,
        request_id: str,
        *,
        code: str,
        ttl_seconds: int = PAIRED_TOKEN_DEFAULT_TTL,
    ) -> PairedClient:
        self._prune_pairings()
        req = self.pending_pairings.get(request_id)
        if req is None or req.status != "pending":
            raise KeyError("Pairing request not found or no longer pending.")
        presented = (code or "").strip().upper()
        if not presented or not hmac.compare_digest(presented, req.code.upper()):
            raise ValueError("Verification code does not match.")
        client_id = secrets.token_hex(8)
        token = f"mc_pair_{secrets.token_urlsafe(24)}"
        client = PairedClient(
            client_id=client_id,
            client_name=req.client_name,
            token=token,
            approved_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
            expires_at=time.monotonic() + max(60, ttl_seconds),
        )
        self.paired_clients[client_id] = client
        req.status = "approved"
        req.client_id = client_id
        req.issued_token = token
        return client

    def deny_pairing(self, request_id: str) -> bool:
        req = self.pending_pairings.get(request_id)
        if req is None:
            return False
        req.status = "denied"
        req.issued_token = None
        return True

    def poll_pairing(self, request_id: str) -> dict[str, Any]:
        self._prune_pairings()
        req = self.pending_pairings.get(request_id)
        if req is None:
            return {"ok": False, "status": "expired"}
        if req.status == "approved" and req.issued_token is not None:
            tok = req.issued_token
            req.issued_token = None
            req.status = "delivered"
            return {
                "ok": True,
                "status": "approved",
                "client_id": req.client_id,
                "token": tok,
                "mcp_url": f"{self.base_url}/mcp",
            }
        if req.status == "delivered":
            return {"ok": True, "status": "delivered"}
        if req.status == "denied":
            return {"ok": False, "status": "denied"}
        return {"ok": True, "status": "pending", "code": req.code}

    def is_valid_mcp_bearer(self, presented: str) -> bool:
        if not presented or len(presented) < 16:
            return False
        if not self.session.is_unlocked():
            return False
        self._prune_pairings()
        if self.mcp_session_key and hmac.compare_digest(presented, self.mcp_session_key):
            return True
        for client in self.paired_clients.values():
            if hmac.compare_digest(presented, client.token):
                return True
        return False

    def list_pending_pairings_safe(self) -> list[dict[str, Any]]:
        self._prune_pairings()
        now = time.monotonic()
        return [
            {
                "request_id": r.request_id,
                "code": r.code,
                "client_name": r.client_name,
                "created_at": r.created_at,
                "expires_in": max(0, int(r.expires_at - now)),
            }
            for r in self.pending_pairings.values()
            if r.status == "pending"
        ]

    def list_active_clients_safe(self) -> list[dict[str, Any]]:
        self._prune_pairings()
        now = time.monotonic()
        return [
            {
                "client_id": c.client_id,
                "client_name": c.client_name,
                "approved_at": c.approved_at,
                "remaining_seconds": max(0, int(c.expires_at - now)),
            }
            for c in self.paired_clients.values()
        ]


def _load_control_center_html() -> str:
    pkg_file = resources.files("mirthcraft.data").joinpath("control_center.html")
    return pkg_file.read_text(encoding="utf-8")


class _HubSecurityMiddleware(BaseHTTPMiddleware):
    """Strict Host/Origin/CSRF/CSP enforcement for the Admin Plane."""

    def __init__(self, app: ASGIApp, state: ControlCenterState) -> None:
        super().__init__(app)
        self.state = state

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        if not _is_loopback_host(request.headers.get("host")):
            return JSONResponse(
                {"ok": False, "detail": "Forbidden Host header (loopback only)."},
                status_code=403,
            )

        path = request.url.path
        # Health, Pairing, and MCP Gateway planes handle their own auth; keep Host guard above.
        if path == "/health" or path.startswith("/api/pair/") or path == "/mcp" or path.startswith(
            "/mcp/"
        ):
            return await call_next(request)

        # Admin Plane
        if path == "/" and "token" in request.query_params:
            presented = request.query_params.get("token", "")
            if not self.state.launch_token_consumed and hmac.compare_digest(
                presented, self.state.launch_token
            ):
                self.state.launch_token_consumed = True
                resp = RedirectResponse(url="/", status_code=302)
                resp.set_cookie(
                    COOKIE_NAME,
                    self.state.session_cookie,
                    httponly=True,
                    samesite="strict",
                    path="/",
                )
                return self._apply_headers(resp)
            return JSONResponse(
                {"ok": False, "detail": "Invalid or already-consumed launch token."},
                status_code=401,
            )

        cookie = request.cookies.get(COOKIE_NAME, "")
        if not hmac.compare_digest(cookie, self.state.session_cookie):
            return JSONResponse(
                {
                    "ok": False,
                    "detail": (
                        "Unauthorized. Open MirthCraft Control Center using the "
                        "authenticated URL printed in your terminal."
                    ),
                },
                status_code=401,
            )

        if request.method in {"POST", "PUT", "DELETE", "PATCH"}:
            origin = request.headers.get("origin")
            if origin is not None and not _is_loopback_origin(origin):
                return JSONResponse(
                    {"ok": False, "detail": "Forbidden cross-origin request."},
                    status_code=403,
                )
            csrf = request.headers.get(CSRF_HEADER, "")
            if not hmac.compare_digest(csrf, self.state.csrf_token):
                return JSONResponse(
                    {"ok": False, "detail": "Missing or invalid CSRF token."},
                    status_code=403,
                )

        response = await call_next(request)
        return self._apply_headers(response)

    @staticmethod
    def _apply_headers(response: Response) -> Response:
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none';"
        )
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response


class _McpGatewayWrapper:
    """ASGI router gating /mcp and /mcp/<profile_key> with Bearer auth + vault lock state."""

    def __init__(
        self,
        admin_app: ASGIApp,
        mcp_app: ASGIApp,
        state: ControlCenterState,
    ) -> None:
        self.admin_app = admin_app
        self.mcp_app = mcp_app
        self.state = state

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.admin_app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        if path != "/mcp" and not path.startswith("/mcp/"):
            await self.admin_app(scope, receive, send)
            return

        # Enforce loopback (or host.docker.internal for Docker-hosted clients) on /mcp.
        headers = {k.lower(): v.decode("latin1") for k, v in scope.get("headers", [])}
        if not _is_mcp_allowed_host(headers.get(b"host")):
            resp = JSONResponse(
                {
                    "ok": False,
                    "detail": "Forbidden Host header (loopback or host.docker.internal).",
                },
                status_code=403,
            )
            await resp(scope, receive, send)
            return

        if not self.state.session.is_unlocked():
            resp = JSONResponse(
                {
                    "ok": False,
                    "vault_locked": True,
                    "control_center_url": self.state.base_url,
                    "detail": (
                        "MirthCraft Vault is locked. Unlock it in your browser at "
                        f"{self.state.base_url}"
                    ),
                },
                status_code=423,
            )
            await resp(scope, receive, send)
            return

        auth = headers.get(b"authorization", "")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not self.state.is_valid_mcp_bearer(token):
            resp = JSONResponse(
                {
                    "ok": False,
                    "detail": (
                        "Unauthorized: valid MirthCraft Session Key or Paired Client "
                        "Bearer token required."
                    ),
                    "control_center_url": self.state.base_url,
                },
                status_code=401,
                headers={"WWW-Authenticate": "Bearer"},
            )
            await resp(scope, receive, send)
            return

        # Resolve optional pinned target from /mcp/<profile_key>
        pinned: str | None = None
        if path.startswith("/mcp/"):
            remainder = path[len("/mcp/") :].strip("/")
            if not remainder or "/" in remainder:
                resp = JSONResponse(
                    {"ok": False, "detail": "Invalid pinned MCP target path."},
                    status_code=404,
                )
                await resp(scope, receive, send)
                return
            try:
                pinned = validate_profile_key(remainder)
            except ValueError as exc:
                resp = JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)
                await resp(scope, receive, send)
                return

        token_ctx = PINNED_TARGET_VAR.set(pinned)
        forwarded_scope = dict(scope)
        forwarded_scope["path"] = "/mcp"
        forwarded_scope["raw_path"] = b"/mcp"
        if not _is_loopback_host(headers.get(b"host")):
            # Normalize host.docker.internal -> 127.0.0.1:<port> for inner MCP SDK
            norm_host = f"127.0.0.1:{self.state.port}".encode("latin1")
            forwarded_scope["headers"] = [
                (b"host", norm_host) if k.lower() == b"host" else (k, v)
                for k, v in scope.get("headers", [])
            ]
        try:
            await self.mcp_app(forwarded_scope, receive, send)
        finally:
            PINNED_TARGET_VAR.reset(token_ctx)


def create_control_center_app(
    *,
    home_dir: Path | None = None,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> tuple[ASGIApp, ControlCenterState]:
    """Create the unified Control Center Hub ASGI app (Admin UI + Pairing + MCP Gateway)."""
    if not _is_loopback_host(host):
        raise ValueError(
            f"Refusing to bind Control Center on non-loopback host {host!r}; use 127.0.0.1."
        )

    vault = MasterVault(home_dir=home_dir)
    session = MasterVaultSession(vault)
    state = ControlCenterState(session, host=host, port=port)
    hub_mcp = create_hub_mcp_server(state.hub)
    mcp_asgi = hub_mcp.streamable_http_app(streamable_http_path="/mcp")
    html_template = _load_control_center_html()

    @asynccontextmanager
    async def _lifespan(_app: Starlette) -> AsyncIterator[None]:
        async with hub_mcp.session_manager.run():
            try:
                yield
            finally:
                await state.hub.close_all_clients()
                state.session.lock()
                state.revoke_all_mcp_tokens()

    async def index(_request: Request) -> Response:
        return HTMLResponse(html_template.replace("__MIRTHCRAFT_CSRF__", state.csrf_token))

    async def health(_request: Request) -> Response:
        return JSONResponse(
            {
                "ok": True,
                "app": "mirthcraft-control-center",
                "version": __version__,
                "initialized": state.session.is_initialized(),
                "unlocked": state.session.is_unlocked(),
            }
        )

    async def admin_state(_request: Request) -> Response:
        unlocked = state.session.is_unlocked()
        if unlocked and not state.mcp_session_key:
            state.mint_session_key()
        return JSONResponse(
            {
                "ok": True,
                "version": __version__,
                "initialized": state.session.is_initialized(),
                "unlocked": unlocked,
                "remaining_seconds": state.session.remaining_seconds(),
                "mcp_url": f"{state.base_url}/mcp",
                "session_key": state.mcp_session_key if unlocked else None,
                "profiles": state.session.list_profiles_safe() if unlocked else [],
                "legacy_sources": state.session.detect_legacy_sources(),
                "pending_pairings": state.list_pending_pairings_safe(),
                "active_clients": state.list_active_clients_safe(),
                "activity": state.hub.list_activity(50),
            }
        )

    async def admin_setup(request: Request) -> Response:
        try:
            body = await request.json()
            passphrase = str(body.get("passphrase") or "")
            ttl = _TTL_MAP.get(str(body.get("ttl") or "8h"), DEFAULT_SESSION_TTL)
            state.session.setup_and_unlock(passphrase, ttl_seconds=ttl)
            key = state.mint_session_key()
            return JSONResponse({"ok": True, "session_key": key})
        except (VaultError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def admin_unlock(request: Request) -> Response:
        try:
            body = await request.json()
            passphrase = str(body.get("passphrase") or "")
            ttl = _TTL_MAP.get(str(body.get("ttl") or "8h"), DEFAULT_SESSION_TTL)
            count = state.session.unlock(passphrase, ttl_seconds=ttl)
            key = state.mint_session_key()
            return JSONResponse({"ok": True, "profile_count": count, "session_key": key})
        except VaultDecryptError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=401)
        except (VaultProfileNotFoundError, VaultError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def admin_lock(_request: Request) -> Response:
        state.session.lock()
        state.revoke_all_mcp_tokens()
        await state.hub.close_all_clients()
        return JSONResponse({"ok": True})

    async def admin_rotate_key(_request: Request) -> Response:
        if not state.session.is_unlocked():
            return JSONResponse({"ok": False, "detail": "Vault is locked."}, status_code=423)
        return JSONResponse({"ok": True, "session_key": state.rotate_session_key()})

    async def admin_upsert_profile(request: Request) -> Response:
        try:
            body = await request.json()
            policy = PolicyProfile(str(body.get("policy") or "DEV").upper())
            caps_raw = body.get("capabilities")
            caps = (
                ProfileCapabilities.model_validate(caps_raw)
                if isinstance(caps_raw, dict)
                else None
            )
            saved = state.session.upsert_profile(
                key=str(body.get("key") or ""),
                display_name=str(body.get("display_name") or ""),
                base_url=str(body.get("base_url") or ""),
                username=str(body.get("username") or ""),
                password=body.get("password"),
                policy=policy,
                verify_ssl=bool(body.get("verify_ssl", True)),
                ca_bundle_path=body.get("ca_bundle_path"),
                workspace=body.get("workspace"),
                enabled=body.get("enabled"),
                capabilities=caps,
            )
            await state.hub.close_client(saved["key"])
            return JSONResponse({"ok": True, "profile": saved})
        except PermissionError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=423)
        except (VaultError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def admin_delete_profile(request: Request) -> Response:
        key = request.path_params["key"]
        try:
            removed = state.session.delete_profile(key)
            await state.hub.close_client(key)
            return JSONResponse({"ok": removed, "key": key}, status_code=200 if removed else 404)
        except PermissionError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=423)
        except ValueError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def admin_toggle_profile(request: Request) -> Response:
        key = request.path_params["key"]
        try:
            body = await request.json()
            updated = state.session.set_enabled(key, bool(body.get("enabled", True)))
            if not updated["enabled"]:
                await state.hub.close_client(key)
            return JSONResponse({"ok": True, "profile": updated})
        except PermissionError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=423)
        except (VaultProfileNotFoundError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=404)

    async def admin_capabilities(request: Request) -> Response:
        key = request.path_params["key"]
        try:
            body = await request.json()
            caps = ProfileCapabilities.model_validate(body)
            updated = state.session.set_capabilities(key, caps)
            return JSONResponse({"ok": True, "profile": updated})
        except PermissionError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=423)
        except (VaultProfileNotFoundError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def admin_test_profile(request: Request) -> Response:
        key = request.path_params["key"]
        try:
            profile, password, _caps = state.session.get_runtime_profile(
                key, require_enabled=False
            )
        except PermissionError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=423)
        except (VaultProfileNotFoundError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=404)

        started = time.perf_counter()
        try:
            async with MirthClient(profile, AppDefaults(), password=password) as client:
                about = await client.get_server_about()
                channel_count: int | None = None
                channel_summary: dict[str, Any]
                try:
                    summaries = await client.list_channel_summaries()
                    statuses = await client.get_channel_statuses()
                    started_count = sum(
                        1
                        for item in statuses
                        if str(item.get("state") or item.get("status") or "").upper() == "STARTED"
                    )
                    channel_count = len(summaries)
                    channel_summary = {
                        "ok": True,
                        "source": "idsAndNames",
                        "channel_count": channel_count,
                        "deployed_count": len(statuses),
                        "started_count": started_count,
                    }
                except MirthApiError as exc:
                    channel_summary = {
                        "ok": False,
                        "method": exc.method or "GET",
                        "path": exc.path or ApiPaths.CHANNELS_IDS_AND_NAMES,
                        "status_code": exc.status_code,
                        "detail": exc.format_summary(),
                    }
            latency_ms = int((time.perf_counter() - started) * 1000)
            version = (
                about.get("version") or about.get("mirthVersion")
                if isinstance(about, dict)
                else None
            )
            return JSONResponse(
                {
                    "ok": True,
                    "key": key,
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
                    "key": key,
                    "detail": exc.format_summary(),
                },
                status_code=502,
            )
        except Exception:  # noqa: BLE001
            return JSONResponse(
                {
                    "ok": False,
                    "key": key,
                    "detail": "Connection test failed (check URL / TLS / credentials).",
                },
                status_code=502,
            )

    async def admin_import_yaml(_request: Request) -> Response:
        try:
            result = state.session.import_legacy_yaml()
            return JSONResponse({"ok": True, **result})
        except (PermissionError, FileNotFoundError, VaultError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def admin_import_v04(request: Request) -> Response:
        try:
            body = await request.json()
            imported = state.session.import_v04_profile(
                str(body.get("key") or ""),
                str(body.get("passphrase") or ""),
            )
            return JSONResponse({"ok": True, "profile": imported})
        except VaultDecryptError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=401)
        except (PermissionError, VaultProfileNotFoundError, VaultError, ValueError) as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def admin_approve_pair(request: Request) -> Response:
        rid = request.path_params["request_id"]
        try:
            body = await request.json() if await request.body() else {}
            ttl = _TTL_MAP.get(str(body.get("ttl") or "8h"), PAIRED_TOKEN_DEFAULT_TTL)
            code = str(body.get("code") or "")
            cl = state.approve_pairing(rid, code=code, ttl_seconds=ttl)
            return JSONResponse(
                {"ok": True, "client_id": cl.client_id, "client_name": cl.client_name}
            )
        except ValueError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)
        except KeyError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=404)

    async def admin_deny_pair(request: Request) -> Response:
        rid = request.path_params["request_id"]
        ok = state.deny_pairing(rid)
        return JSONResponse({"ok": ok}, status_code=200 if ok else 404)

    async def admin_revoke_client(request: Request) -> Response:
        cid = request.path_params["client_id"]
        removed = state.paired_clients.pop(cid, None) is not None
        return JSONResponse({"ok": removed}, status_code=200 if removed else 404)

    async def admin_clear_activity(_request: Request) -> Response:
        state.hub.clear_activity()
        return JSONResponse({"ok": True})

    async def admin_list_workflows(_request: Request) -> Response:
        items = [w.model_dump() for w in state.hub.workflows.list_all()]
        return JSONResponse({"ok": True, "workflows": items})

    async def admin_upsert_workflow(request: Request) -> Response:
        try:
            body = await request.json()
            wf = state.hub.workflows.upsert(body if isinstance(body, dict) else {})
            return JSONResponse({"ok": True, "workflow": wf.model_dump()})
        except ValueError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=400)

    async def admin_delete_workflow(request: Request) -> Response:
        wid = request.path_params["workflow_id"]
        try:
            res = state.hub.workflows.delete_or_reset(wid)
            return JSONResponse(res)
        except KeyError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=404)

    # Pairing endpoints (loopback public, short TTL, no secrets leaked until human approves)
    async def pair_request(request: Request) -> Response:
        try:
            body = await request.json() if await request.body() else {}
            req = state.create_pairing_request(str(body.get("client_name") or "AI Client"))
            return JSONResponse(
                {
                    "ok": True,
                    "request_id": req.request_id,
                    "code": req.code,
                    "control_center_url": state.base_url,
                    "expires_in": PAIRING_TTL_SECONDS,
                }
            )
        except ValueError as exc:
            return JSONResponse({"ok": False, "detail": str(exc)}, status_code=429)

    async def pair_poll(request: Request) -> Response:
        rid = request.path_params["request_id"]
        return JSONResponse(state.poll_pairing(rid))

    admin_starlette = Starlette(
        routes=[
            Route("/", index, methods=["GET"]),
            Route("/health", health, methods=["GET"]),
            Route("/api/admin/state", admin_state, methods=["GET"]),
            Route("/api/admin/setup", admin_setup, methods=["POST"]),
            Route("/api/admin/unlock", admin_unlock, methods=["POST"]),
            Route("/api/admin/lock", admin_lock, methods=["POST"]),
            Route("/api/admin/session-key/rotate", admin_rotate_key, methods=["POST"]),
            Route("/api/admin/profiles", admin_upsert_profile, methods=["POST"]),
            Route("/api/admin/profiles/{key}", admin_delete_profile, methods=["DELETE"]),
            Route("/api/admin/profiles/{key}/toggle", admin_toggle_profile, methods=["POST"]),
            Route("/api/admin/profiles/{key}/capabilities", admin_capabilities, methods=["POST"]),
            Route("/api/admin/profiles/{key}/test", admin_test_profile, methods=["POST"]),
            Route("/api/admin/import/yaml", admin_import_yaml, methods=["POST"]),
            Route("/api/admin/import/v04", admin_import_v04, methods=["POST"]),
            Route("/api/admin/pair/{request_id}/approve", admin_approve_pair, methods=["POST"]),
            Route("/api/admin/pair/{request_id}/deny", admin_deny_pair, methods=["POST"]),
            Route("/api/admin/clients/{client_id}", admin_revoke_client, methods=["DELETE"]),
            Route("/api/admin/activity/clear", admin_clear_activity, methods=["POST"]),
            Route("/api/admin/workflows", admin_list_workflows, methods=["GET"]),
            Route("/api/admin/workflows", admin_upsert_workflow, methods=["POST"]),
            Route(
                "/api/admin/workflows/{workflow_id}",
                admin_delete_workflow,
                methods=["DELETE"],
            ),
            Route("/api/pair/request", pair_request, methods=["POST"]),
            Route("/api/pair/poll/{request_id}", pair_poll, methods=["GET"]),
        ],
        lifespan=_lifespan,
    )
    admin_starlette.add_middleware(_HubSecurityMiddleware, state=state)

    # Outer ASGI wrapper routes /mcp and /mcp/{profile} to mcp_asgi with Bearer + lock checks,
    # while forwarding lifespan + all other HTTP paths to admin_starlette!
    wrapped = _McpGatewayWrapper(admin_starlette, mcp_asgi, state)
    return wrapped, state

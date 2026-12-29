"""Read-only MirthCraft setup / connectivity diagnostics (`mirthcraft doctor`)."""

from __future__ import annotations

import asyncio
import os
import ssl
import stat
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from mirthcraft.client.mirth_api import MirthApiError, MirthClient
from mirthcraft.config import (
    PolicyProfile,
    Settings,
    discover_environments_path,
    expand_config_path,
    resolve_active_profile,
    resolve_runtime_password,
    user_environments_path,
)


class DoctorCheck(BaseModel):
    name: str
    ok: bool
    severity: Literal["info", "warning", "error"] = "info"
    message: str
    hint: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class DoctorReport(BaseModel):
    ok: bool
    offline: bool = False
    target: str | None = None
    checks: list[DoctorCheck] = Field(default_factory=list)

    def add(self, check: DoctorCheck) -> None:
        self.checks.append(check)
        if check.severity == "error" and not check.ok:
            self.ok = False


def _posix_mode(path: Path) -> int | None:
    try:
        return stat.S_IMODE(path.stat().st_mode)
    except OSError:
        return None


def _is_tls_cert_error(exc: BaseException) -> bool:
    """True when TLS verification failed (including httpx-wrapped SSL errors)."""
    seen: set[int] = set()
    cur: BaseException | None = exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        if isinstance(cur, ssl.SSLCertVerificationError):
            return True
        text = str(cur).upper()
        if "CERTIFICATE_VERIFY_FAILED" in text or "SSLCERTVERIFICATIONERROR" in text:
            return True
        cur = cur.__cause__ or cur.__context__
    return False


def _path_writable(path: Path) -> tuple[bool, str]:
    """Check writability without creating missing directories (read-only doctor)."""
    path = Path(path)
    if path.exists():
        if not path.is_dir():
            return False, "not a directory"
        if os.access(path, os.W_OK | os.X_OK):
            return True, "writable"
        return False, "not writable"
    # Walk up to nearest existing ancestor.
    probe = path
    while not probe.exists():
        parent = probe.parent
        if parent == probe:
            break
        probe = parent
    if probe.exists() and probe.is_dir() and os.access(probe, os.W_OK | os.X_OK):
        return True, "parent writable (path not created yet)"
    return False, f"parent not writable: {probe}"


def _resolved_password_file(
    settings: Settings,
    profile: Any,
) -> Path | None:
    """Return the file that actually supplied the password, if any."""
    file_env = os.environ.get(profile.password_file_env)
    if file_env:
        path = Path(file_env).expanduser()
        if path.is_file():
            return path
        # Env points at missing file; fall through to other sources.
    env_pw = os.environ.get(profile.password_env)
    if env_pw:
        return None  # resolved from env var, not a file
    if profile.password_file:
        path = expand_config_path(
            profile.password_file, relative_to=settings.config.parent
        )
        if path.is_file():
            return path
    if (
        profile.policy.value != "PROD"
        and profile.password_env == "MIRTHCRAFT_PASSWORD"
        and profile.password_file_env == "MIRTHCRAFT_PASSWORD_FILE"
    ):
        if settings.password_file:
            path = Path(settings.password_file).expanduser()
            if path.is_file():
                return path
        if settings.password:
            return None
    return None


async def _live_probe(
    settings: Settings,
    profile: Any,
    defaults: Any,
) -> list[DoctorCheck]:
    password = resolve_runtime_password(settings, profile)
    if not password:
        return [
            DoctorCheck(
                name="connectivity",
                ok=False,
                severity="error",
                message="No password resolved for live probe",
                hint="Run `mirthcraft init` or set the profile password_file / password env",
            )
        ]
    tls_hint = (
        "For DEV/TEST self-signed labs use verify_ssl: false or --ca-bundle. "
        "PROD must keep verify_ssl true with a trusted CA bundle."
    )
    port_hint = (
        "Standard Mirth/OIE HTTPS is often :8443; local oielab uses :18443; "
        "mirthoss uses :19443; bridgelink uses :20443."
    )
    try:
        async with MirthClient(profile, defaults, password=password) as client:
            about = await client.get_server_about()
            channel_count: int | None = None
            summary_warn: DoctorCheck | None = None
            try:
                summaries = await client.list_channel_summaries()
                channel_count = len(summaries)
            except MirthApiError as exc:
                summary_warn = DoctorCheck(
                    name="channel_summary",
                    ok=True,
                    severity="warning",
                    message=f"Channel summary failed: {exc.format_summary()}",
                    hint=(
                        "Server login and /api/server/about succeeded, but channel summary "
                        "returned an API error (check server logs for corrupted channel XML)."
                    ),
                    details={
                        "method": exc.method or "GET",
                        "path": exc.path or "/api/channels/idsAndNames",
                        "status_code": exc.status_code,
                    },
                )
        version = (
            about.get("version")
            or about.get("mirthVersion")
            or about.get("name")
            or "unknown"
        )
        details: dict[str, Any] = {
            "engine_version": version,
            "about_keys": sorted(about.keys())[:12],
        }
        if channel_count is not None:
            details["channel_count"] = channel_count
        checks = [
            DoctorCheck(
                name="connectivity",
                ok=True,
                severity="info",
                message=f"Connected to {profile.base_url}",
                details=details,
            )
        ]
        if summary_warn is not None:
            checks.append(summary_warn)
        return checks
    except Exception as exc:  # noqa: BLE001 - classify below
        if _is_tls_cert_error(exc) or isinstance(exc, ssl.SSLCertVerificationError):
            return [
                DoctorCheck(
                    name="connectivity",
                    ok=False,
                    severity="error",
                    message=f"TLS certificate verification failed: {exc}",
                    hint=tls_hint,
                )
            ]
        if isinstance(exc, httpx.ConnectError):
            return [
                DoctorCheck(
                    name="connectivity",
                    ok=False,
                    severity="error",
                    message=f"Connection failed: {exc}",
                    hint=port_hint,
                )
            ]
        if isinstance(exc, MirthApiError):
            status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
            hint = "Check username/password_file and RBAC permissions."
            if status in {401, 403}:
                hint = "Login rejected (401/403). Verify credentials and user roles."
            return [
                DoctorCheck(
                    name="connectivity",
                    ok=False,
                    severity="error",
                    message=f"Mirth API error: {exc.format_summary()}",
                    hint=hint,
                    details={"status": status, "method": exc.method, "path": exc.path},
                )
            ]
        return [
            DoctorCheck(
                name="connectivity",
                ok=False,
                severity="error",
                message=f"Unexpected probe failure: {type(exc).__name__}: {exc}",
                hint="Re-run with --offline to isolate local config issues.",
            )
        ]


def run_doctor(
    settings: Settings | None = None,
    *,
    offline: bool = False,
) -> DoctorReport:
    """Run read-only diagnostics. Never prints or returns secret values."""
    report = DoctorReport(ok=True, offline=offline)
    base = settings or Settings()

    # Check 1: config source
    try:
        config_path, source = discover_environments_path(base)
        settings, profile, defaults = resolve_active_profile(base)
        report.target = profile.key
        user_cfg = user_environments_path()
        hint = None
        if source != "user_home" and not user_cfg.is_file():
            hint = "run mirthcraft init to create ~/.mirthcraft/environments.yaml"
        report.add(
            DoctorCheck(
                name="config",
                ok=True,
                severity="info" if source in {"user_home", "cwd", "explicit"} else "warning",
                message=f"Loaded {config_path} (source={source})",
                hint=hint,
                details={
                    "source": source,
                    "target": profile.key,
                    "policy": profile.policy.value,
                    "base_url": profile.base_url,
                    "display_name": profile.display_name,
                },
            )
        )
    except Exception as exc:  # noqa: BLE001
        report.add(
            DoctorCheck(
                name="config",
                ok=False,
                severity="error",
                message=str(exc),
                hint="run mirthcraft init or set MIRTHCRAFT_CONFIG",
            )
        )
        return report

    # Check 2: workspace & audit (no mkdir)
    ws = settings.workspace
    ad = settings.audit_dir
    cwd_relative_default = (
        not settings.workspace_explicit()
        and profile.workspace is None
        and defaults.workspace is None
    )
    writable_ws, ws_msg = _path_writable(Path(ws))
    writable_ad, ad_msg = _path_writable(Path(ad))
    if not writable_ws or not writable_ad:
        report.add(
            DoctorCheck(
                name="paths",
                ok=False,
                severity="error",
                message=f"workspace/audit not writable (workspace={ws_msg}, audit={ad_msg})",
                details={"workspace": str(ws), "audit_dir": str(ad)},
                hint="Set absolute workspace/audit_dir via mirthcraft init or MIRTHCRAFT_WORKSPACE",
            )
        )
    elif cwd_relative_default:
        report.add(
            DoctorCheck(
                name="paths",
                ok=True,
                severity="warning",
                message=(
                    f"Workspace is CWD-relative ({ws}); MCP IDE hosts often start with "
                    "an unpredictable working directory"
                ),
                hint="run mirthcraft init to anchor ~/.mirthcraft/workspace",
                details={"workspace": str(ws), "audit_dir": str(ad)},
            )
        )
    else:
        report.add(
            DoctorCheck(
                name="paths",
                ok=True,
                severity="info",
                message="Workspace and audit paths look usable",
                details={"workspace": str(ws), "audit_dir": str(ad), "workspace_note": ws_msg},
            )
        )

    # Check 3: credentials (presence + permissions of the file that actually resolved)
    password = resolve_runtime_password(settings, profile)
    cred_details: dict[str, Any] = {
        "password_env": profile.password_env,
        "password_file_env": profile.password_file_env,
        "password_file": profile.password_file,
        "resolved": bool(password),
    }
    if not password:
        report.add(
            DoctorCheck(
                name="credentials",
                ok=False,
                severity="error",
                message="No password resolved for active profile",
                hint="run mirthcraft init or set password_file / env vars",
                details=cred_details,
            )
        )
    else:
        secret_path = _resolved_password_file(settings, profile)
        mode_warning = None
        if secret_path is not None and os.name == "posix":
            mode = _posix_mode(secret_path)
            cred_details["password_file_path"] = str(secret_path)
            cred_details["mode"] = oct(mode) if mode is not None else None
            if mode is not None and (mode & 0o077):
                mode_warning = f"chmod 600 {secret_path}"
        elif secret_path is None:
            cred_details["source"] = "env_or_inline"
        if mode_warning:
            report.add(
                DoctorCheck(
                    name="credentials",
                    ok=True,
                    severity="warning",
                    message="Password resolved; secret file is group/world readable",
                    hint=mode_warning,
                    details=cred_details,
                )
            )
        else:
            report.add(
                DoctorCheck(
                    name="credentials",
                    ok=True,
                    severity="info",
                    message="Password resolved (value not shown)",
                    details={k: v for k, v in cred_details.items() if k != "resolved"},
                )
            )

    # Check 3b: credential isolation guidance for PROD plaintext configs (ADR-0013 / MC-131d)
    if profile.policy == PolicyProfile.PROD and password:
        report.add(
            DoctorCheck(
                name="credential_isolation",
                ok=True,
                severity="warning",
                message=(
                    "PROD profile uses plaintext config/secret files accessible to "
                    "shell-capable AI agents running under the same OS user"
                ),
                hint=(
                    "Migrate to encrypted vault (`mirthcraft vault migrate` + "
                    "`mirthcraft unlock` or `mirthcraft ui`) or run isolated "
                    "`mirthcraft-http` with Bearer auth (see ADR-0013)."
                ),
            )
        )

    # Check 4: live connectivity
    if offline:
        report.add(
            DoctorCheck(
                name="connectivity",
                ok=True,
                severity="info",
                message="Skipped (offline mode)",
            )
        )
        return report

    for check in asyncio.run(_live_probe(settings, profile, defaults)):
        report.add(check)
    return report


def format_doctor_text(report: DoctorReport) -> str:
    lines = [
        f"mirthcraft doctor: {'OK' if report.ok else 'FAILED'}"
        + (f" (target={report.target})" if report.target else "")
        + (" [offline]" if report.offline else ""),
        "",
    ]
    for check in report.checks:
        mark = "ok" if check.ok else "FAIL"
        if check.ok and check.severity == "warning":
            mark = "WARN"
        lines.append(f"[{mark}] {check.name}: {check.message}")
        if check.name == "connectivity" and check.ok and check.details:
            version = check.details.get("engine_version")
            channels = check.details.get("channel_count")
            extras: list[str] = []
            if version is not None:
                extras.append(f"engine={version}")
            if channels is not None:
                extras.append(f"channels={channels}")
            if extras:
                lines.append(f"       {', '.join(extras)}")
        if check.hint:
            lines.append(f"       hint: {check.hint}")
    return "\n".join(lines)

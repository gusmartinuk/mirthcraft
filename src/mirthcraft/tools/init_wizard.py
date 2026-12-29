"""Interactive / non-interactive MirthCraft onboarding (`mirthcraft init`)."""

from __future__ import annotations

import getpass
import json
import os
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, TextIO

import yaml

from mirthcraft.config import (
    PolicyProfile,
    expand_config_path,
    user_environments_path,
    user_home_dir,
)
from mirthcraft.core.paths import ensure_under
from mirthcraft.tools.doctor import DoctorReport, run_doctor

PresetName = Literal["standard", "oielab", "mirth_oss", "bridgelink", "custom"]
PROFILE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

PRESETS: dict[str, dict[str, Any]] = {
    "standard": {
        "display_name": "Standard Mirth/OIE",
        "base_url": "https://localhost:8443",
        "verify_ssl": True,
    },
    "oielab": {
        "display_name": "Local OIE Lab (oielab)",
        "base_url": "https://127.0.0.1:18443",
        "verify_ssl": False,
    },
    "mirth_oss": {
        "display_name": "Local Mirth Connect (mirthoss)",
        "base_url": "https://127.0.0.1:19443",
        "verify_ssl": False,
    },
    "bridgelink": {
        "display_name": "Local BridgeLink (bridgelink)",
        "base_url": "https://127.0.0.1:20443",
        "verify_ssl": False,
    },
}


@dataclass
class InitResult:
    ok: bool
    home: Path
    config_path: Path
    secret_path: Path | None
    profile: str
    mcp_snippet: dict[str, Any]
    doctor: DoctorReport | None = None
    cursor_path: Path | None = None
    message: str = ""
    warnings: list[str] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "home": str(self.home),
            "config_path": str(self.config_path),
            "secret_path": str(self.secret_path) if self.secret_path else None,
            "profile": self.profile,
            "mcp_snippet": self.mcp_snippet,
            "cursor_path": str(self.cursor_path) if self.cursor_path else None,
            "doctor": self.doctor.model_dump() if self.doctor else None,
            "message": self.message,
            "warnings": list(self.warnings or []),
        }


def normalize_profile_key(profile: str) -> str:
    """Lowercase + validate profile keys used as filesystem / YAML keys."""
    key = profile.strip().lower()
    if not key or not PROFILE_KEY_RE.fullmatch(key):
        raise ValueError(
            f"Invalid profile key {profile!r}. "
            "Use lowercase letters, digits, '_' or '-' "
            "(must start with alphanumeric; no path separators)."
        )
    if ".." in key or "/" in key or "\\" in key:
        raise ValueError(f"Invalid profile key {profile!r}: path traversal rejected")
    return key


def _chmod_private(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, 0o600)


def _chmod_dir_private(path: Path) -> None:
    if os.name == "posix":
        os.chmod(path, 0o700)


def _write_secret_file(path: Path, password: str) -> None:
    """Create/overwrite secret with mode 0o600 on POSIX (no umask window)."""
    data = (password + "\n").encode("utf-8")
    if os.name == "posix":
        fd = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
            0o600,
        )
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
        os.chmod(path, 0o600)
    else:
        path.write_bytes(data)


def _backup_file(path: Path) -> Path | None:
    if not path.is_file():
        return None
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    bak = path.with_suffix(path.suffix + f".{stamp}.bak")
    shutil.copy2(path, bak)
    return bak


def _scoped_env_names(profile: str, policy: PolicyProfile) -> tuple[str, str]:
    if policy == PolicyProfile.PROD:
        return "MIRTHCRAFT_PROD_PASSWORD", "MIRTHCRAFT_PROD_PASSWORD_FILE"
    if profile == "mirth_oss":
        return "MIRTHCRAFT_MIRTH_PASSWORD", "MIRTHCRAFT_MIRTH_PASSWORD_FILE"
    if profile == "bridgelink":
        return "MIRTHCRAFT_BRIDGELINK_PASSWORD", "MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE"
    if profile == "dev":
        return "MIRTHCRAFT_PASSWORD", "MIRTHCRAFT_PASSWORD_FILE"
    safe = profile.upper().replace("-", "_")
    return f"MIRTHCRAFT_{safe}_PASSWORD", f"MIRTHCRAFT_{safe}_PASSWORD_FILE"


def build_mcp_snippet(*, profile: str = "dev") -> dict[str, Any]:
    """Zero-secret MCP server entry.

    Prefer absolute ``uvx`` (GUI PATH-safe), else ``mirthcraft`` console script,
    else ``sys.executable -m mirthcraft``. Never emit a bare ``uvx`` command when
    ``uvx`` is not on PATH (avoids Cursor ``spawn uvx ENOENT``).
    """
    profile = normalize_profile_key(profile)
    target_args = ["--target", profile] if profile != "dev" else []
    uvx_path = shutil.which("uvx")
    mirth_path = shutil.which("mirthcraft")

    uvx_entry: dict[str, Any] | None = (
        {"command": uvx_path, "args": ["mirthcraft", *target_args, "serve"]}
        if uvx_path
        else None
    )
    binary_entry: dict[str, Any] | None = (
        {"command": mirth_path, "args": [*target_args, "serve"]} if mirth_path else None
    )
    module_entry: dict[str, Any] = {
        "command": sys.executable,
        "args": ["-m", "mirthcraft", *target_args, "serve"],
    }

    if uvx_entry is not None:
        entry = uvx_entry
        launcher = "uvx"
    elif binary_entry is not None:
        entry = binary_entry
        launcher = "mirthcraft"
    else:
        entry = module_entry
        launcher = "python -m"

    fallbacks: list[dict[str, Any]] = []
    for candidate in (uvx_entry, binary_entry, module_entry):
        if candidate is None:
            continue
        if (
            candidate.get("command") == entry.get("command")
            and candidate.get("args") == entry.get("args")
        ):
            continue
        fallbacks.append(candidate)

    return {
        "mcpServers": {
            "mirthcraft" if profile == "dev" else f"mirthcraft-{profile}": entry
        },
        "_fallbacks": fallbacks,
        "_launcher": launcher,
    }


def default_cursor_mcp_path() -> Path:
    return Path.home() / ".cursor" / "mcp.json"


def merge_cursor_mcp(
    snippet: dict[str, Any],
    *,
    cursor_config: Path | None = None,
) -> Path:
    path = cursor_config or default_cursor_mcp_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, Any] = {}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Refusing to modify malformed Cursor MCP config {path}: {exc}"
            ) from exc
        if not isinstance(loaded, dict):
            raise ValueError(f"Refusing to modify non-object Cursor MCP config {path}")
        existing = loaded
    _backup_file(path)
    servers = dict(existing.get("mcpServers") or {})
    for name, entry in (snippet.get("mcpServers") or {}).items():
        servers[name] = entry
    existing["mcpServers"] = servers
    path.write_text(json.dumps(existing, indent=2) + "\n", encoding="utf-8")
    return path


def _read_password(
    *,
    password_file: Path | None,
    password_stdin: bool,
    interactive: bool,
    stdin: TextIO | None = None,
    password_value: str | None = None,
) -> str:
    if password_value is not None:
        text = password_value.strip()
        if not text:
            raise ValueError("Password cannot be empty")
        return text
    if password_file is not None:
        text = password_file.expanduser().read_text(encoding="utf-8").strip()
        if not text:
            raise ValueError(f"Password file is empty: {password_file}")
        return text
    if password_stdin:
        stream = stdin if stdin is not None else sys.stdin
        text = stream.read().strip()
        if not text:
            raise ValueError("No password received on stdin")
        return text
    if interactive and sys.stdin.isatty():
        text = getpass.getpass("Mirth/OIE password: ")
        if not text:
            raise ValueError("Password cannot be empty")
        return text
    raise ValueError(
        "Provide --password-file, --password-stdin, or run interactively in a TTY"
    )


def _prompt(msg: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    raw = input(f"{msg}{suffix}: ").strip()
    if not raw and default is not None:
        return default
    return raw


def run_init(
    *,
    non_interactive: bool = False,
    profile: str = "dev",
    policy: str = "DEV",
    preset: PresetName = "standard",
    url: str | None = None,
    username: str = "admin",
    password_file: Path | None = None,
    password_stdin: bool = False,
    insecure: bool = False,
    ca_bundle: str | None = None,
    workspace: Path | None = None,
    no_test: bool = False,
    write_cursor: bool = False,
    cursor_config: Path | None = None,
    interactive_in: TextIO | None = None,
    stdin: TextIO | None = None,
    password_value: str | None = None,
) -> InitResult:
    """Write ~/.mirthcraft config + secret; optionally merge Cursor mcp.json."""
    warnings: list[str] = []
    home = user_home_dir()
    home.mkdir(parents=True, exist_ok=True)
    secrets_dir = home / "secrets"
    secrets_dir.mkdir(parents=True, exist_ok=True)
    _chmod_dir_private(secrets_dir)

    policy_enum = PolicyProfile(policy.upper())
    if insecure and policy_enum == PolicyProfile.PROD:
        raise RuntimeError("Refusing to disable TLS verification for PROD policy")

    # Explicit TLS override: only --insecure (non-interactive) or interactive answer.
    # Non-interactive without --insecure leaves tls_answer=None so preset verify_ssl wins
    # (oielab/mirth_oss/bridgelink stay verify_ssl=false; MC-100).
    tls_answer: bool | None = True if (non_interactive and insecure) else None
    ask_write_cursor = False

    if not non_interactive and sys.stdin.isatty() and interactive_in is None:
        print("MirthCraft init: create ~/.mirthcraft config (no secrets in mcp.json)")
        profile = _prompt("Profile key", profile) or profile
        print("Presets:")
        print("  1) Standard Mirth/OIE https://localhost:8443")
        print("  2) Custom URL")
        print("  3) Local oielab :18443")
        print("  4) Local mirthoss :19443")
        print("  5) Local bridgelink :20443")
        choice = _prompt("Choose preset", "1")
        preset_map: dict[str, PresetName] = {
            "1": "standard",
            "2": "custom",
            "3": "oielab",
            "4": "mirth_oss",
            "5": "bridgelink",
        }
        preset = preset_map.get(choice, "custom")
        if preset == "custom":
            url = _prompt("Base URL", url or "https://localhost:8443")
        username = _prompt("Username", username) or username
        policy_raw = _prompt("Policy DEV/TEST/PROD", policy_enum.value)
        policy_enum = PolicyProfile(policy_raw.upper())
        if policy_enum == PolicyProfile.PROD and insecure:
            raise RuntimeError("Refusing to disable TLS verification for PROD policy")
        if policy_enum == PolicyProfile.PROD:
            tls_answer = False  # never disable for PROD; skip prompt
            insecure = False
        else:
            preset_verify = True
            if preset in PRESETS:
                preset_verify = bool(PRESETS[preset]["verify_ssl"])
            default_ans = "Y" if preset_verify else "n"
            yn_hint = "(Y/n)" if preset_verify else "(y/N)"
            verify_ans = _prompt(
                f"Use HTTPS certificate verification? {yn_hint}",
                default_ans,
            )
            lowered = verify_ans.strip().lower()
            if lowered in {"n", "no"}:
                use_verify = False
            elif lowered in {"y", "yes"}:
                use_verify = True
            else:
                use_verify = preset_verify
            tls_answer = not use_verify  # True ⇒ insecure
            insecure = bool(tls_answer)
        if not write_cursor:
            ask_write_cursor = True

    profile = normalize_profile_key(profile)

    if preset != "custom" and preset in PRESETS:
        meta = PRESETS[preset]
        base_url = url or str(meta["base_url"])
        display_name = str(meta["display_name"])
        if tls_answer is None:
            # Non-interactive: --insecure forces False; else use preset default.
            verify_ssl = False if insecure else bool(meta["verify_ssl"])
        else:
            verify_ssl = not tls_answer
    else:
        base_url = url or "https://localhost:8443"
        display_name = f"{profile} ({base_url})"
        verify_ssl = not insecure if tls_answer is None else not tls_answer

    if policy_enum == PolicyProfile.PROD:
        verify_ssl = True
        if insecure:
            raise RuntimeError("Refusing to disable TLS verification for PROD policy")

    password = _read_password(
        password_file=password_file,
        password_stdin=password_stdin,
        interactive=not non_interactive,
        stdin=stdin,
        password_value=password_value,
    )

    secret_path = secrets_dir / f"{profile}.pass"
    ensure_under(secret_path, secrets_dir, label="secret_path")
    _write_secret_file(secret_path, password)

    if workspace is None:
        workspace = home / "workspace" if profile == "dev" else home / f"workspace-{profile}"
    else:
        workspace = expand_config_path(workspace)
    audit_dir = home / "audit"
    workspace.mkdir(parents=True, exist_ok=True)
    audit_dir.mkdir(parents=True, exist_ok=True)

    password_env, password_file_env = _scoped_env_names(profile, policy_enum)
    rel_secret = f"secrets/{profile}.pass"
    profile_body: dict[str, Any] = {
        "display_name": display_name,
        "base_url": base_url,
        "username": username,
        "password_env": password_env,
        "password_file_env": password_file_env,
        "password_file": rel_secret,
        "workspace": str(workspace),
        "verify_ssl": verify_ssl,
        "policy": policy_enum.value,
        "enabled": True,
        "allowed_test_hosts": ["127.0.0.1", "localhost", "::1"],
        "notes": f"Created by mirthcraft init ({preset})",
    }
    if ca_bundle:
        profile_body["ca_bundle_path"] = ca_bundle

    config_path = user_environments_path()
    raw: dict[str, Any] = {"defaults": {}, "profiles": {}}
    if config_path.is_file():
        _backup_file(config_path)
        loaded = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        if isinstance(loaded, dict):
            raw = loaded
    defaults = dict(raw.get("defaults") or {})
    defaults.setdefault("request_timeout_seconds", 30)
    defaults.setdefault("csrf_header_name", "X-Requested-With")
    defaults.setdefault("csrf_header_value", "OpenAPI")
    defaults.setdefault("audit_enabled", True)
    defaults.setdefault("workspace", str(home / "workspace"))
    defaults.setdefault("audit_dir", str(audit_dir))
    profiles = dict(raw.get("profiles") or {})
    profiles[profile] = profile_body
    payload = {"defaults": defaults, "profiles": profiles}
    config_path.write_text(
        yaml.safe_dump(payload, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )
    _chmod_private(config_path)

    cwd_config = Path.cwd() / "config" / "environments.yaml"
    if cwd_config.is_file() and cwd_config.resolve() != config_path.resolve():
        warnings.append(
            f"Note: {cwd_config} exists and takes precedence over "
            f"{config_path} when running mirthcraft from this directory "
            "(unless MIRTHCRAFT_CONFIG points at the user home file)."
        )

    snippet = build_mcp_snippet(profile=profile)
    cursor_path = None
    if ask_write_cursor and not write_cursor:
        cursor_ans = _prompt("Write Cursor ~/.cursor/mcp.json now? (Y/n)", "Y")
        if cursor_ans.strip().lower() in {"", "y", "yes"}:
            write_cursor = True
    if write_cursor:
        cursor_path = merge_cursor_mcp(snippet, cursor_config=cursor_config)

    doctor_report: DoctorReport | None = None
    if not no_test:
        from mirthcraft.config import Settings

        doctor_report = run_doctor(
            Settings(target=profile, config=config_path),
            offline=False,
        )

    ok = True if no_test else bool(doctor_report and doctor_report.ok)
    return InitResult(
        ok=ok,
        home=home,
        config_path=config_path,
        secret_path=secret_path,
        profile=profile,
        mcp_snippet=snippet,
        doctor=doctor_report,
        cursor_path=cursor_path,
        message="MirthCraft init complete",
        warnings=warnings,
    )


def format_init_text(result: InitResult) -> str:
    servers = result.mcp_snippet.get("mcpServers") or {}
    mcp_json = {"mcpServers": servers}
    first_entry = next(
        iter(servers.values()),
        {"command": "uvx", "args": ["mirthcraft", "serve"]},
    )
    cmd = first_entry.get("command") or "uvx"
    args = first_entry.get("args") or ["mirthcraft", "serve"]
    launcher = result.mcp_snippet.get("_launcher") or "uvx"
    lines = [
        result.message,
        f"  home:    {result.home}",
        f"  config:  {result.config_path}",
        f"  secret:  {result.secret_path}",
        f"  profile: {result.profile}",
        "",
        "Cursor / Antigravity mcp.json (no secrets):",
        json.dumps(mcp_json, indent=2),
        "",
        f"Launcher: {launcher} → command={cmd!r} args={json.dumps(args)}",
    ]
    for warning in result.warnings or []:
        lines.append(f"warning: {warning}")
    if result.cursor_path:
        lines.append(f"Updated Cursor MCP config: {result.cursor_path}")
    if result.doctor is not None:
        from mirthcraft.tools.doctor import format_doctor_text

        lines.extend(["", format_doctor_text(result.doctor)])
    return "\n".join(lines)

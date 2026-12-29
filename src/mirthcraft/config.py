"""Environment profiles, policy gates, and settings loading."""

from __future__ import annotations

import os
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_TEST_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})
DEFAULT_CONFIG_RELATIVE = Path("config/environments.yaml")
ConfigSource = Literal["explicit", "cwd", "user_home", "bundled", "editable"]

# Tools registered by the MCP server for the active policy intersection.
REGISTERED_TOOLS: frozenset[str] = frozenset(
    {
        "get_server_info",
        "mirthcraft_menu",
        "list_channels",
        "get_channel_topology",
        "get_connection_map",
        "analyze_impact",
        "synthesize_test_message",
        "list_code_templates",
        "get_config_map_keys",
        "get_channel_stats",
        "search_error_messages",
        "list_messages",
        "count_messages",
        "get_message_trace",
        "search_server_events",
        "search_server_logs",
        "pull_channels",
        "pull_code_templates",
        "pull_global_scripts",
        "search_workspace",
        "audit_certificates",
        "audit_ssl_posture",
        "plan_certificate_rotation",
        "apply_certificate_rotation",
        "validate_workspace",
        "scaffold_channel",
        "diff_channel",
        "compare_channels",
        "list_channel_revisions",
        "diff_channel_revisions",
        "rollback_channel_revision",
        "push_channel",
        "push_code_template",
        "push_global_scripts",
        "deploy_channels",
        "control_channel",
        "run_test_scenario",
        "export_backup",
        "prepare_prod_release",
    }
)


class PolicyProfile(StrEnum):
    DEV = "DEV"
    TEST = "TEST"
    PROD = "PROD"


TOOL_POLICY: dict[str, frozenset[PolicyProfile]] = {
    "get_server_info": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "mirthcraft_menu": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "list_channels": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "get_channel_topology": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "get_connection_map": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "analyze_impact": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "synthesize_test_message": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "list_code_templates": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "get_config_map_keys": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "get_channel_stats": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "search_error_messages": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "list_messages": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "count_messages": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "get_message_trace": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "search_server_events": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    # PROD registration still requires EnvironmentProfile.allow_server_logs=True.
    "search_server_logs": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "pull_channels": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "pull_code_templates": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "pull_global_scripts": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "search_workspace": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "audit_certificates": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "audit_ssl_posture": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "plan_certificate_rotation": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "apply_certificate_rotation": frozenset({PolicyProfile.DEV}),
    "validate_workspace": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "scaffold_channel": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "diff_channel": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "compare_channels": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "list_channel_revisions": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "diff_channel_revisions": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "rollback_channel_revision": frozenset({PolicyProfile.DEV}),
    "push_channel": frozenset({PolicyProfile.DEV}),
    "push_code_template": frozenset({PolicyProfile.DEV}),
    "push_global_scripts": frozenset({PolicyProfile.DEV}),
    "deploy_channels": frozenset({PolicyProfile.DEV}),
    "control_channel": frozenset({PolicyProfile.DEV}),
    "run_test_scenario": frozenset({PolicyProfile.DEV, PolicyProfile.TEST}),
    "export_backup": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "prepare_prod_release": frozenset({PolicyProfile.DEV, PolicyProfile.PROD}),
}


class EnvironmentProfile(BaseModel):
    key: str
    display_name: str
    base_url: str
    username: str = "admin"
    password_env: str = "MIRTHCRAFT_PASSWORD"
    password_file_env: str = "MIRTHCRAFT_PASSWORD_FILE"
    password_file: str | None = None
    workspace: str | None = None
    verify_ssl: bool = True
    ca_bundle_path: str | None = None
    policy: PolicyProfile
    enabled: bool = True
    notes: str = ""
    # PROD-only opt-in for search_server_logs (still redacted; channel_id required).
    allow_server_logs: bool = False
    allowed_test_hosts: list[str] = Field(
        default_factory=lambda: sorted(DEFAULT_TEST_HOSTS)
    )

    def resolve_password(self, *, relative_to: Path | None = None) -> str | None:
        # No cross-profile fallback: PROD must not read DEV password/file env vars.
        file_env = os.environ.get(self.password_file_env)
        if file_env:
            path = Path(file_env).expanduser()
            if path.is_file():
                return path.read_text(encoding="utf-8").strip()
        env_pw = os.environ.get(self.password_env)
        if env_pw:
            return env_pw
        if self.password_file:
            path = _expand_config_path(self.password_file, relative_to=relative_to)
            if path.is_file():
                return path.read_text(encoding="utf-8").strip()
        return None

    def test_hosts(self) -> frozenset[str]:
        hosts = {h.strip().lower() for h in self.allowed_test_hosts if h and h.strip()}
        return frozenset(hosts) if hosts else DEFAULT_TEST_HOSTS


class AppDefaults(BaseModel):
    request_timeout_seconds: float = 30.0
    csrf_header_name: str = "X-Requested-With"
    csrf_header_value: str = "OpenAPI"
    audit_enabled: bool = True
    workspace: str | None = None
    audit_dir: str | None = None


class EnvironmentsFile(BaseModel):
    defaults: AppDefaults = Field(default_factory=AppDefaults)
    profiles: dict[str, EnvironmentProfile]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MIRTHCRAFT_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str | None = None
    target: str = "dev"
    # Set True only via Settings(target=...) / CLI --target (not from .env).
    target_kwarg: bool = Field(default=False, exclude=True, repr=False)
    config_kwarg: bool = Field(default=False, exclude=True, repr=False)
    workspace_kwarg: bool = Field(default=False, exclude=True, repr=False)
    audit_dir_kwarg: bool = Field(default=False, exclude=True, repr=False)
    config: Path = DEFAULT_CONFIG_RELATIVE
    workspace: Path = Path("./workspace")
    audit_dir: Path = Path("./audit")
    base_url: str | None = None
    username: str | None = None
    password: str | None = None
    password_file: str | None = None
    verify_ssl: bool | None = None
    ca_bundle: str | None = None

    @field_validator("env", "target", mode="before")
    @classmethod
    def _lower(cls, value: Any) -> Any:
        return value.lower() if isinstance(value, str) else value

    def __init__(self, **data: Any) -> None:
        # Pydantic BaseSettings puts .env keys into model_fields_set, so track
        # explicit Python kwargs via injected flags (not loaded from MIRTHCRAFT_*).
        injected = dict(data)
        if "target" in data:
            injected["target_kwarg"] = True
        if "config" in data:
            injected["config_kwarg"] = True
        if "workspace" in data:
            injected["workspace_kwarg"] = True
        if "audit_dir" in data:
            injected["audit_dir_kwarg"] = True
        super().__init__(**injected)

    @model_validator(mode="after")
    def _env_matches_target(self) -> Settings:
        """Resolve MIRTHCRAFT_ENV vs MIRTHCRAFT_TARGET.

        - Explicit ``Settings(target=...)`` (CLI ``--target``) always wins.
        - ``MIRTHCRAFT_ENV`` alone (no TARGET from process env or .env) aliases to target.
        - Conflicting ENV/TARGET from process env or ``.env`` always raises.
        """
        if self.target_kwarg:
            return self

        target_from_process = "MIRTHCRAFT_TARGET" in os.environ
        target_was_set = "target" in self.model_fields_set or target_from_process

        if self.env is not None and not target_was_set:
            self.target = self.env
            return self

        if self.env is not None and self.env != self.target:
            raise ValueError(
                f"MIRTHCRAFT_ENV={self.env!r} conflicts with MIRTHCRAFT_TARGET={self.target!r}. "
                "Set them to the same profile key, omit MIRTHCRAFT_ENV and use TARGET only, "
                "or pass Settings(target=...) / mirthcraft --target to override."
            )
        return self

    def config_explicit(self) -> bool:
        """True when config came from kwargs, process env, or non-default .env value."""
        if self.config_kwarg or "MIRTHCRAFT_CONFIG" in os.environ:
            return True
        if "config" in self.model_fields_set:
            return Path(self.config) != DEFAULT_CONFIG_RELATIVE
        return False

    def workspace_explicit(self) -> bool:
        return (
            self.workspace_kwarg
            or "MIRTHCRAFT_WORKSPACE" in os.environ
            or "workspace" in self.model_fields_set
        )

    def audit_dir_explicit(self) -> bool:
        return (
            self.audit_dir_kwarg
            or "MIRTHCRAFT_AUDIT_DIR" in os.environ
            or "audit_dir" in self.model_fields_set
        )

    def config_dir(self) -> Path:
        return self.config.expanduser().resolve().parent

    def _sidecar_path(self, name: str) -> Path:
        """Prefer sibling YAML next to environments.yaml; else packaged defaults."""
        local = self.config_dir() / name
        if local.is_file():
            return local
        bundled = bundled_config_dir() / name
        if bundled.is_file():
            return bundled
        return local

    def redaction_rules_path(self) -> Path:
        return self._sidecar_path("redaction_rules.yaml")

    def coding_standards_path(self) -> Path:
        """Resolve coding standards: explicit env > workspace file > config sidecar > bundled."""
        override = os.environ.get("MIRTHCRAFT_STANDARDS_FILE", "").strip()
        if override:
            candidate = Path(override).expanduser().resolve()
            if candidate.is_file():
                return candidate
        ws_file = self.workspace.expanduser().resolve() / "mirth_standards.yaml"
        if ws_file.is_file():
            return ws_file
        return self._sidecar_path("coding_standards.yaml")


def user_home_dir() -> Path:
    """Operator home (~/.mirthcraft or MIRTHCRAFT_HOME)."""
    override = os.environ.get("MIRTHCRAFT_HOME", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".mirthcraft").resolve()


def user_environments_path() -> Path:
    return user_home_dir() / "environments.yaml"


def bundled_config_dir() -> Path:
    """Directory of YAML defaults shipped inside the installed package."""
    return Path(__file__).resolve().parent / "data"


def bundled_environments_path() -> Path:
    return bundled_config_dir() / "environments.yaml"


def editable_environments_path() -> Path:
    return Path(__file__).resolve().parents[2] / "config" / "environments.yaml"


def expand_config_path(value: str | Path, *, relative_to: Path | None = None) -> Path:
    """Expand ``~`` and resolve relative paths against ``relative_to`` or CWD."""
    path = Path(value).expanduser()
    if path.is_absolute():
        return path.resolve()
    if relative_to is not None:
        return (relative_to / path).resolve()
    return (Path.cwd() / path).resolve()


# Back-compat alias used by older call sites / tests.
_expand_config_path = expand_config_path


def _is_default_relative_config(settings: Settings) -> bool:
    """Default relative config path keeps silent discovery / bundled fallback."""
    if "MIRTHCRAFT_CONFIG" in os.environ:
        return False
    raw = Path(settings.config)
    return not raw.is_absolute() and raw == DEFAULT_CONFIG_RELATIVE


def discover_environments_path(
    settings: Settings | None = None,
) -> tuple[Path, ConfigSource]:
    """Locate environments.yaml with ADR-0010 discovery order.

    Explicit ``MIRTHCRAFT_CONFIG`` / non-default ``Settings(config=...)`` that
    point at a missing file raise ``FileNotFoundError`` (no silent fallback).
    The default relative ``config/environments.yaml`` still discovers user home
    and bundled defaults when the CWD copy is absent.
    """
    settings = settings or Settings()
    requested = Path(settings.config).expanduser()
    if not requested.is_absolute():
        requested = Path.cwd() / requested

    if requested.is_file():
        if settings.config_explicit() and not _is_default_relative_config(settings):
            return requested.resolve(), "explicit"
        if (Path.cwd() / "config" / "environments.yaml").resolve() == requested.resolve():
            return requested.resolve(), "cwd"
        if settings.config_explicit():
            return requested.resolve(), "explicit"
        return requested.resolve(), "cwd"

    # Missing path: strict for explicit non-default / MIRTHCRAFT_CONFIG.
    if settings.config_explicit() and not _is_default_relative_config(settings):
        raise FileNotFoundError(f"Config not found: {settings.config}")

    cwd_candidate = Path.cwd() / "config" / "environments.yaml"
    if cwd_candidate.is_file():
        return cwd_candidate.resolve(), "cwd"

    user_candidate = user_environments_path()
    if user_candidate.is_file():
        return user_candidate.resolve(), "user_home"

    bundled = bundled_environments_path()
    if bundled.is_file():
        return bundled.resolve(), "bundled"

    editable = editable_environments_path()
    if editable.is_file():
        return editable.resolve(), "editable"

    raise FileNotFoundError(f"Config not found: {settings.config}")


def load_environments(path: Path) -> EnvironmentsFile:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    defaults = AppDefaults.model_validate(raw.get("defaults") or {})
    profiles: dict[str, EnvironmentProfile] = {}
    for key, data in (raw.get("profiles") or {}).items():
        payload = dict(data or {})
        if "password" in payload:
            raise ValueError(
                f"Plaintext 'password' keys are not allowed in environments.yaml "
                f"(profile {key!r}). Use password_file / password_env / password_file_env."
            )
        payload["key"] = key
        profiles[key] = EnvironmentProfile.model_validate(payload)
    return EnvironmentsFile(defaults=defaults, profiles=profiles)


def allowed_tools(policy: PolicyProfile) -> list[str]:
    return sorted(name for name, allowed in TOOL_POLICY.items() if policy in allowed)


def registered_tools_for_policy(policy: PolicyProfile) -> list[str]:
    return sorted(name for name in REGISTERED_TOOLS if is_tool_allowed(name, policy))


def registered_tools_for_profile(profile: EnvironmentProfile) -> list[str]:
    """Policy intersection plus profile-level gates (e.g. PROD server logs opt-in)."""
    names = registered_tools_for_policy(profile.policy)
    if (
        "search_server_logs" in names
        and profile.policy == PolicyProfile.PROD
        and not profile.allow_server_logs
    ):
        names = [name for name in names if name != "search_server_logs"]
    return names


def is_tool_allowed(tool_name: str, policy: PolicyProfile) -> bool:
    allowed = TOOL_POLICY.get(tool_name)
    if allowed is None:
        return False
    return policy in allowed


def resolve_runtime_password(
    settings: Settings, profile: EnvironmentProfile
) -> str | None:
    """Resolve password without cross-profile credential bleed.

    Profiles with dedicated env names (e.g. mirth_oss → MIRTHCRAFT_MIRTH_PASSWORD*,
    bridgelink → MIRTHCRAFT_BRIDGELINK_PASSWORD*) only read those vars. Default DEV
    profiles may also use Settings.password(_file).
    PROD never reads Settings.password / password_file.
    """
    config_dir = settings.config.expanduser().resolve().parent
    scoped = profile.resolve_password(relative_to=config_dir)
    if profile.policy == PolicyProfile.PROD:
        return scoped
    uses_default_names = (
        profile.password_env == "MIRTHCRAFT_PASSWORD"
        and profile.password_file_env == "MIRTHCRAFT_PASSWORD_FILE"
    )
    if not uses_default_names:
        return scoped
    if settings.password_file:
        path = Path(settings.password_file).expanduser()
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return settings.password or scoped


def resolve_active_profile(
    settings: Settings | None = None,
) -> tuple[Settings, EnvironmentProfile, AppDefaults]:
    settings = settings or Settings()
    config_path, _source = discover_environments_path(settings)
    settings = settings.model_copy(update={"config": config_path})

    env_file = load_environments(config_path)
    if settings.target not in env_file.profiles:
        known = ", ".join(sorted(env_file.profiles))
        raise KeyError(f"Unknown MIRTHCRAFT_TARGET={settings.target!r}. Known: {known}")
    profile = env_file.profiles[settings.target]
    if not profile.enabled:
        raise RuntimeError(f"Profile {settings.target!r} is disabled in {config_path}")

    path_updates: dict[str, Path] = {}
    config_dir = config_path.parent
    if not settings.workspace_explicit():
        ws = profile.workspace or env_file.defaults.workspace
        if ws:
            path_updates["workspace"] = _expand_config_path(ws, relative_to=config_dir)
    if not settings.audit_dir_explicit():
        ad = env_file.defaults.audit_dir
        if ad:
            path_updates["audit_dir"] = _expand_config_path(ad, relative_to=config_dir)
    if path_updates:
        settings = settings.model_copy(update=path_updates)

    if settings.base_url:
        profile = profile.model_copy(update={"base_url": settings.base_url})
    if settings.username:
        profile = profile.model_copy(update={"username": settings.username})
    if settings.ca_bundle:
        profile = profile.model_copy(update={"ca_bundle_path": settings.ca_bundle})

    # TLS: PROD always verifies; never allow override to false.
    if profile.policy == PolicyProfile.PROD:
        if settings.verify_ssl is False:
            raise RuntimeError("Refusing to disable TLS verification for PROD policy")
        profile = profile.model_copy(update={"verify_ssl": True})
    elif settings.verify_ssl is not None:
        profile = profile.model_copy(update={"verify_ssl": settings.verify_ssl})

    return settings, profile, env_file.defaults

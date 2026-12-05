"""Environment profiles, policy gates, and settings loading."""

from __future__ import annotations

import os
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_TEST_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})

# Tools registered by the MCP server for the active policy intersection.
REGISTERED_TOOLS: frozenset[str] = frozenset(
    {
        "get_server_info",
        "list_channels",
        "get_channel_topology",
        "list_code_templates",
        "get_config_map_keys",
        "get_channel_stats",
        "search_error_messages",
        "get_message_trace",
        "pull_channels",
        "pull_code_templates",
        "pull_global_scripts",
        "validate_workspace",
        "scaffold_channel",
        "diff_channel",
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
    "list_channels": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "get_channel_topology": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "list_code_templates": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "get_config_map_keys": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "get_channel_stats": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "search_error_messages": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "get_message_trace": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "pull_channels": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "pull_code_templates": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "pull_global_scripts": frozenset(
        {PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}
    ),
    "validate_workspace": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "scaffold_channel": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
    "diff_channel": frozenset({PolicyProfile.DEV, PolicyProfile.TEST, PolicyProfile.PROD}),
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
    verify_ssl: bool = True
    ca_bundle_path: str | None = None
    policy: PolicyProfile
    enabled: bool = True
    notes: str = ""
    allowed_test_hosts: list[str] = Field(
        default_factory=lambda: sorted(DEFAULT_TEST_HOSTS)
    )

    def resolve_password(self) -> str | None:
        # No cross-profile fallback: PROD must not read DEV password/file env vars.
        file_env = os.environ.get(self.password_file_env)
        if file_env:
            path = Path(file_env)
            if path.is_file():
                return path.read_text(encoding="utf-8").strip()
        return os.environ.get(self.password_env)

    def test_hosts(self) -> frozenset[str]:
        hosts = {h.strip().lower() for h in self.allowed_test_hosts if h and h.strip()}
        return frozenset(hosts) if hosts else DEFAULT_TEST_HOSTS


class AppDefaults(BaseModel):
    request_timeout_seconds: float = 30.0
    csrf_header_name: str = "X-Requested-With"
    csrf_header_value: str = "OpenAPI"
    audit_enabled: bool = True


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
    config: Path = Path("config/environments.yaml")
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
        # explicit Python kwargs via an injected flag (not loaded from MIRTHCRAFT_*).
        if "target" in data:
            data = {**data, "target_kwarg": True}
        super().__init__(**data)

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
        return self._sidecar_path("coding_standards.yaml")


def bundled_config_dir() -> Path:
    """Directory of YAML defaults shipped inside the installed package."""
    return Path(__file__).resolve().parent / "data"


def bundled_environments_path() -> Path:
    return bundled_config_dir() / "environments.yaml"


def load_environments(path: Path) -> EnvironmentsFile:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    defaults = AppDefaults.model_validate(raw.get("defaults") or {})
    profiles: dict[str, EnvironmentProfile] = {}
    for key, data in (raw.get("profiles") or {}).items():
        payload = dict(data or {})
        payload["key"] = key
        profiles[key] = EnvironmentProfile.model_validate(payload)
    return EnvironmentsFile(defaults=defaults, profiles=profiles)


def allowed_tools(policy: PolicyProfile) -> list[str]:
    return sorted(name for name, allowed in TOOL_POLICY.items() if policy in allowed)


def registered_tools_for_policy(policy: PolicyProfile) -> list[str]:
    return sorted(name for name in REGISTERED_TOOLS if is_tool_allowed(name, policy))


def is_tool_allowed(tool_name: str, policy: PolicyProfile) -> bool:
    allowed = TOOL_POLICY.get(tool_name)
    if allowed is None:
        return False
    return policy in allowed


def resolve_runtime_password(
    settings: Settings, profile: EnvironmentProfile
) -> str | None:
    """Resolve password without cross-profile credential bleed.

    Profiles with dedicated env names (e.g. mirth_oss → MIRTHCRAFT_MIRTH_PASSWORD*)
    only read those vars. Default DEV profiles may also use Settings.password(_file).
    PROD never reads Settings.password / password_file.
    """
    scoped = profile.resolve_password()
    if profile.policy == PolicyProfile.PROD:
        return scoped
    uses_default_names = (
        profile.password_env == "MIRTHCRAFT_PASSWORD"
        and profile.password_file_env == "MIRTHCRAFT_PASSWORD_FILE"
    )
    if not uses_default_names:
        return scoped
    if settings.password_file:
        path = Path(settings.password_file)
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return settings.password or scoped


def resolve_active_profile(
    settings: Settings | None = None,
) -> tuple[Settings, EnvironmentProfile, AppDefaults]:
    settings = settings or Settings()
    config_path = settings.config.expanduser()
    if not config_path.is_absolute():
        config_path = Path.cwd() / config_path
    if not config_path.exists():
        # Installed wheel: packaged defaults. Editable checkout: repo ./config.
        candidates = [
            bundled_environments_path(),
            Path(__file__).resolve().parents[2] / "config" / "environments.yaml",
        ]
        for alt in candidates:
            if alt.exists():
                config_path = alt
                settings = settings.model_copy(update={"config": alt})
                break
        else:
            raise FileNotFoundError(f"Config not found: {settings.config}")

    env_file = load_environments(config_path)
    if settings.target not in env_file.profiles:
        known = ", ".join(sorted(env_file.profiles))
        raise KeyError(f"Unknown MIRTHCRAFT_TARGET={settings.target!r}. Known: {known}")
    profile = env_file.profiles[settings.target]
    if not profile.enabled:
        raise RuntimeError(f"Profile {settings.target!r} is disabled in {config_path}")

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

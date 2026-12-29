"""Unified Master Vault (~/.mirthcraft/vault.enc) with live per-server governance (MC-140)."""

from __future__ import annotations

import base64
import json
import os
import secrets
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from pydantic import BaseModel, Field, model_validator

from mirthcraft.config import (
    DEFAULT_TEST_HOSTS,
    EnvironmentProfile,
    PolicyProfile,
    Settings,
    is_tool_allowed,
    load_environments,
    resolve_runtime_password,
    user_home_dir,
)
from mirthcraft.core.vault import (
    ProfileVault,
    VaultDecryptError,
    VaultError,
    VaultProfileNotFoundError,
    validate_profile_key,
)

MASTER_VAULT_VERSION = 2
MASTER_VAULT_AAD = b"mirthcraft-master-vault-v2"
SCRYPT_N = 2**15
SCRYPT_R = 8
SCRYPT_P = 1
KEY_LEN = 32
SALT_LEN = 16
NONCE_LEN = 12
MIN_MASTER_PASSPHRASE_LEN = 8
DEFAULT_SESSION_TTL = 8 * 3600

# Maps every registered MCP tool to a live Control Center capability group.
TOOL_CAPABILITY_GROUP: dict[str, str] = {
    "get_server_info": "read",
    "mirthcraft_menu": "read",
    "list_channels": "read",
    "get_channel_topology": "read",
    "get_connection_map": "read",
    "analyze_impact": "read",
    "synthesize_test_message": "read",
    "list_code_templates": "read",
    "get_config_map_keys": "read",
    "get_channel_stats": "read",
    "search_error_messages": "read",
    "list_messages": "read",
    "count_messages": "read",
    "get_message_trace": "read",
    "search_server_events": "read",
    "pull_channels": "read",
    "pull_code_templates": "read",
    "pull_global_scripts": "read",
    "search_workspace": "read",
    "audit_certificates": "read",
    "audit_ssl_posture": "read",
    "plan_certificate_rotation": "read",
    "apply_certificate_rotation": "write",
    "validate_workspace": "read",
    "scaffold_channel": "read",
    "diff_channel": "read",
    "compare_channels": "read",
    "list_channel_revisions": "read",
    "diff_channel_revisions": "read",
    "export_backup": "read",
    "prepare_prod_release": "read",
    "search_server_logs": "logs",
    "push_channel": "write",
    "push_code_template": "write",
    "push_global_scripts": "write",
    "rollback_channel_revision": "write",
    "deploy_channels": "deploy",
    "control_channel": "deploy",
    "run_test_scenario": "test",
}


class ProfileCapabilities(BaseModel):
    """Live per-server capability toggles enforced by the Control Center Hub."""

    read: bool = True
    write: bool = False
    deploy: bool = False
    test: bool = False
    logs: bool = True

    @classmethod
    def default_for_policy(cls, policy: PolicyProfile) -> ProfileCapabilities:
        if policy == PolicyProfile.DEV:
            return cls(read=True, write=True, deploy=True, test=True, logs=True)
        if policy == PolicyProfile.TEST:
            return cls(read=True, write=False, deploy=False, test=True, logs=True)
        return cls(read=True, write=False, deploy=False, test=False, logs=False)

    def effective_for_policy(self, policy: PolicyProfile) -> ProfileCapabilities:
        """Clamp live capabilities against hard environment policy invariants."""
        if policy == PolicyProfile.PROD:
            return ProfileCapabilities(
                read=True,
                write=False,
                deploy=False,
                test=False,
                logs=bool(self.logs),
            )
        if policy == PolicyProfile.TEST:
            return ProfileCapabilities(
                read=True,
                write=False,
                deploy=False,
                test=bool(self.test),
                logs=bool(self.logs),
            )
        return ProfileCapabilities(
            read=True,
            write=bool(self.write),
            deploy=bool(self.deploy),
            test=bool(self.test),
            logs=bool(self.logs),
        )

    def allows_tool(self, tool_name: str, policy: PolicyProfile) -> bool:
        if not is_tool_allowed(tool_name, policy):
            return False
        eff = self.effective_for_policy(policy)
        group = TOOL_CAPABILITY_GROUP.get(tool_name, "read")
        if group == "read":
            return eff.read
        if group == "write":
            return eff.write
        if group == "deploy":
            return eff.deploy
        if group == "test":
            return eff.test
        if group == "logs":
            return eff.logs
        return False


class MasterProfileRecord(BaseModel):
    """Single server profile stored inside the encrypted Master Vault."""

    key: str
    display_name: str = ""
    base_url: str
    username: str
    password: str
    policy: PolicyProfile = PolicyProfile.DEV
    verify_ssl: bool = True
    ca_bundle_path: str | None = None
    workspace: str | None = None
    allowed_test_hosts: list[str] = Field(default_factory=lambda: sorted(DEFAULT_TEST_HOSTS))
    notes: str | None = None
    enabled: bool = True
    capabilities: ProfileCapabilities = Field(default_factory=ProfileCapabilities)
    updated_at: str = ""

    @model_validator(mode="after")
    def _validate(self) -> MasterProfileRecord:
        self.key = validate_profile_key(self.key)
        if not self.display_name.strip():
            self.display_name = self.key
        if not self.base_url.strip():
            raise ValueError("base_url must not be empty")
        if not self.username.strip():
            raise ValueError("username must not be empty")
        if not self.password:
            raise ValueError("password must not be empty")
        if self.policy == PolicyProfile.PROD and not self.verify_ssl:
            raise ValueError("PROD profile cannot disable SSL verification (verify_ssl=false)")
        self.capabilities = self.capabilities.effective_for_policy(self.policy)
        if not self.updated_at:
            self.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        return self

    def resolved_workspace(self, home_dir: Path | None = None) -> Path:
        if self.workspace and self.workspace.strip():
            return Path(self.workspace).expanduser().resolve()
        root = (home_dir or user_home_dir()).expanduser().resolve()
        return root / "workspaces" / self.key

    def to_environment_profile(self, home_dir: Path | None = None) -> EnvironmentProfile:
        eff = self.capabilities.effective_for_policy(self.policy)
        return EnvironmentProfile(
            key=self.key,
            display_name=self.display_name,
            base_url=self.base_url.rstrip("/"),
            username=self.username,
            policy=self.policy,
            verify_ssl=self.verify_ssl,
            ca_bundle_path=self.ca_bundle_path,
            allow_server_logs=eff.logs,
            allowed_test_hosts=list(self.allowed_test_hosts),
            workspace=str(self.resolved_workspace(home_dir)),
            notes=self.notes or "",
        )

    def to_safe_dict(self, home_dir: Path | None = None) -> dict[str, Any]:
        """Serialize for Admin UI without ever exposing the Mirth password."""
        eff = self.capabilities.effective_for_policy(self.policy)
        return {
            "key": self.key,
            "display_name": self.display_name,
            "base_url": self.base_url,
            "username": self.username,
            "policy": self.policy.value,
            "verify_ssl": self.verify_ssl,
            "ca_bundle_path": self.ca_bundle_path,
            "workspace": str(self.resolved_workspace(home_dir)),
            "allowed_test_hosts": list(self.allowed_test_hosts),
            "notes": self.notes,
            "enabled": self.enabled,
            "capabilities": eff.model_dump(),
            "has_password": bool(self.password),
            "updated_at": self.updated_at,
        }


class MasterVaultEnvelope(BaseModel):
    version: int = MASTER_VAULT_VERSION
    kdf: str = "scrypt"
    scrypt_n: int = SCRYPT_N
    scrypt_r: int = SCRYPT_R
    scrypt_p: int = SCRYPT_P
    salt_b64: str
    nonce_b64: str
    ciphertext_b64: str
    updated_at: str


def default_master_vault_path(home_dir: Path | None = None) -> Path:
    return (home_dir or user_home_dir()).expanduser().resolve() / "vault.enc"


def _derive_key(passphrase: str, salt: bytes, *, n: int, r: int, p: int) -> bytes:
    kdf = Scrypt(salt=salt, length=KEY_LEN, n=n, r=r, p=p)
    return kdf.derive(passphrase.encode("utf-8"))


def _chmod_strict(path: Path, mode: int) -> None:
    if os.name == "posix":
        os.chmod(path, mode)


class MasterVault:
    """Single-file encrypted Master Vault (scrypt + AES-256-GCM, 0600 atomic writes)."""

    def __init__(self, path: Path | None = None, *, home_dir: Path | None = None) -> None:
        self.home_dir = (home_dir or user_home_dir()).expanduser().resolve()
        self.path = (path or default_master_vault_path(self.home_dir)).expanduser().resolve()

    def exists(self) -> bool:
        return self.path.is_file()

    def save(
        self,
        master_passphrase: str,
        profiles: dict[str, MasterProfileRecord],
        *,
        session_key: str | None = None,
    ) -> None:
        if len(master_passphrase) < MIN_MASTER_PASSPHRASE_LEN:
            raise VaultError(
                f"Master passphrase must be at least {MIN_MASTER_PASSPHRASE_LEN} characters."
            )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        _chmod_strict(self.path.parent, 0o700)

        payload_doc: dict[str, Any] = {
            "version": MASTER_VAULT_VERSION,
            "profiles": {k: v.model_dump(mode="json") for k, v in sorted(profiles.items())},
        }
        if session_key:
            payload_doc["session_key"] = session_key
        plaintext = json.dumps(payload_doc, separators=(",", ":"), sort_keys=True).encode("utf-8")
        salt = secrets.token_bytes(SALT_LEN)
        nonce = secrets.token_bytes(NONCE_LEN)
        key = _derive_key(master_passphrase, salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P)
        ciphertext = AESGCM(key).encrypt(nonce, plaintext, MASTER_VAULT_AAD)

        envelope = MasterVaultEnvelope(
            version=MASTER_VAULT_VERSION,
            kdf="scrypt",
            scrypt_n=SCRYPT_N,
            scrypt_r=SCRYPT_R,
            scrypt_p=SCRYPT_P,
            salt_b64=base64.b64encode(salt).decode("ascii"),
            nonce_b64=base64.b64encode(nonce).decode("ascii"),
            ciphertext_b64=base64.b64encode(ciphertext).decode("ascii"),
            updated_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        )

        fd, tmp_name = tempfile.mkstemp(dir=self.path.parent, prefix=".vault-", suffix=".tmp")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(envelope.model_dump_json(indent=2) + "\n")
            _chmod_strict(tmp_path, 0o600)
            os.replace(tmp_path, self.path)
            _chmod_strict(self.path, 0o600)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def unlock_with_meta(
        self, master_passphrase: str
    ) -> tuple[dict[str, MasterProfileRecord], str | None]:
        if not self.path.is_file():
            raise VaultProfileNotFoundError(f"Master vault not found at {self.path}")
        try:
            env = MasterVaultEnvelope.model_validate_json(self.path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            raise VaultDecryptError(f"Master vault file is corrupted: {exc}") from exc

        if env.version != MASTER_VAULT_VERSION or env.kdf != "scrypt":
            raise VaultDecryptError(f"Unsupported master vault format: v{env.version}/{env.kdf}")
        if env.scrypt_n < 16384 or env.scrypt_r < 8 or env.scrypt_p < 1:
            raise VaultDecryptError("Master vault scrypt parameters below security floor.")

        try:
            salt = base64.b64decode(env.salt_b64)
            nonce = base64.b64decode(env.nonce_b64)
            ciphertext = base64.b64decode(env.ciphertext_b64)
        except Exception as exc:  # noqa: BLE001
            raise VaultDecryptError(f"Malformed vault encoding: {exc}") from exc

        key = _derive_key(
            master_passphrase,
            salt,
            n=env.scrypt_n,
            r=env.scrypt_r,
            p=env.scrypt_p,
        )
        try:
            plaintext = AESGCM(key).decrypt(nonce, ciphertext, MASTER_VAULT_AAD)
        except InvalidTag as exc:
            raise VaultDecryptError(
                "Invalid master passphrase or tampered vault file."
            ) from exc

        try:
            doc = json.loads(plaintext.decode("utf-8"))
            raw_profiles = doc.get("profiles", {})
            profiles: dict[str, MasterProfileRecord] = {}
            for k, v in raw_profiles.items():
                rec = MasterProfileRecord.model_validate(v)
                if rec.key != k:
                    raise VaultDecryptError(f"Profile key mismatch in vault: {k!r}")
                profiles[rec.key] = rec
            raw_sk = doc.get("session_key")
            session_key = (
                str(raw_sk).strip() if isinstance(raw_sk, str) and raw_sk.strip() else None
            )
            return profiles, session_key
        except VaultDecryptError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise VaultDecryptError(f"Corrupted decrypted vault payload: {exc}") from exc

    def unlock(self, master_passphrase: str) -> dict[str, MasterProfileRecord]:
        profiles, _session_key = self.unlock_with_meta(master_passphrase)
        return profiles


class MasterVaultSession:
    """In-memory unlocked Master Vault session with TTL and live mutations."""

    def __init__(self, vault: MasterVault) -> None:
        self.vault = vault
        self._passphrase: str | None = None
        self._profiles: dict[str, MasterProfileRecord] = {}
        self._session_key: str | None = None
        self._expires_at: float | None = None

    def _expire_if_needed(self) -> None:
        if self._expires_at is not None and time.monotonic() >= self._expires_at:
            self.lock()

    def is_initialized(self) -> bool:
        return self.vault.exists()

    def is_unlocked(self) -> bool:
        self._expire_if_needed()
        return self._passphrase is not None

    def remaining_seconds(self) -> int:
        self._expire_if_needed()
        if self._expires_at is None:
            return 0
        return max(0, int(self._expires_at - time.monotonic()))

    def setup_and_unlock(
        self,
        master_passphrase: str,
        *,
        ttl_seconds: int = DEFAULT_SESSION_TTL,
    ) -> None:
        if self.vault.exists():
            raise VaultError("Master vault already exists; unlock it instead.")
        initial_key = f"mc_sess_{secrets.token_urlsafe(24)}"
        self.vault.save(master_passphrase, {}, session_key=initial_key)
        self._passphrase = master_passphrase
        self._profiles = {}
        self._session_key = initial_key
        self._expires_at = time.monotonic() + max(60, ttl_seconds)

    def unlock(
        self,
        master_passphrase: str,
        *,
        ttl_seconds: int = DEFAULT_SESSION_TTL,
    ) -> int:
        profiles, persisted_key = self.vault.unlock_with_meta(master_passphrase)
        self._passphrase = master_passphrase
        self._profiles = profiles
        self._session_key = persisted_key
        self._expires_at = time.monotonic() + max(60, ttl_seconds)
        return len(profiles)

    def lock(self) -> None:
        self._passphrase = None
        self._profiles.clear()
        self._session_key = None
        self._expires_at = None

    def get_or_create_session_key(self) -> str:
        """Return the vault-persisted MCP session key, creating one on first unlock if absent."""
        self._require_unlocked()
        if not self._session_key:
            self._session_key = f"mc_sess_{secrets.token_urlsafe(24)}"
            self._persist()
        return self._session_key

    def rotate_session_key(self) -> str:
        """Mint a brand-new MCP session key and persist it inside the encrypted vault."""
        self._require_unlocked()
        self._session_key = f"mc_sess_{secrets.token_urlsafe(24)}"
        self._persist()
        return self._session_key

    def _require_unlocked(self) -> str:
        self._expire_if_needed()
        if self._passphrase is None:
            raise PermissionError("Vault is locked. Unlock with your Master Passphrase first.")
        return self._passphrase

    def _persist(self) -> None:
        passphrase = self._require_unlocked()
        self.vault.save(passphrase, self._profiles, session_key=self._session_key)

    def list_profiles_safe(self) -> list[dict[str, Any]]:
        self._require_unlocked()
        return [
            rec.to_safe_dict(self.vault.home_dir)
            for _, rec in sorted(self._profiles.items())
        ]

    def get_profile_safe(self, key: str) -> dict[str, Any]:
        self._require_unlocked()
        clean = validate_profile_key(key)
        rec = self._profiles.get(clean)
        if rec is None:
            raise VaultProfileNotFoundError(f"Profile {clean!r} not found.")
        return rec.to_safe_dict(self.vault.home_dir)

    def upsert_profile(
        self,
        *,
        key: str,
        display_name: str | None = None,
        base_url: str,
        username: str,
        password: str | None = None,
        policy: PolicyProfile = PolicyProfile.DEV,
        verify_ssl: bool = True,
        ca_bundle_path: str | None = None,
        workspace: str | None = None,
        allowed_test_hosts: list[str] | None = None,
        notes: str | None = None,
        enabled: bool | None = None,
        capabilities: ProfileCapabilities | None = None,
    ) -> dict[str, Any]:
        """Add or update a profile; empty password preserves existing password on edit."""
        self._require_unlocked()
        clean = validate_profile_key(key)
        existing = self._profiles.get(clean)

        effective_password = password if (password is not None and password != "") else None
        if effective_password is None:
            if existing is not None:
                effective_password = existing.password
            else:
                raise VaultError("Password is required when creating a new profile.")

        eff_caps = (
            capabilities
            if capabilities is not None
            else (
                existing.capabilities
                if existing is not None and existing.policy == policy
                else ProfileCapabilities.default_for_policy(policy)
            )
        )
        eff_enabled = enabled if enabled is not None else (existing.enabled if existing else True)
        eff_hosts = (
            list(allowed_test_hosts)
            if allowed_test_hosts is not None
            else (
                list(existing.allowed_test_hosts)
                if existing is not None
                else sorted(DEFAULT_TEST_HOSTS)
            )
        )
        eff_notes = notes if notes is not None else (existing.notes if existing else None)

        record = MasterProfileRecord(
            key=clean,
            display_name=(display_name or "").strip() or clean,
            base_url=base_url.strip().rstrip("/"),
            username=username.strip(),
            password=effective_password,
            policy=policy,
            verify_ssl=verify_ssl,
            ca_bundle_path=ca_bundle_path.strip() if ca_bundle_path else None,
            workspace=workspace.strip() if workspace else None,
            allowed_test_hosts=eff_hosts,
            notes=eff_notes,
            enabled=eff_enabled,
            capabilities=eff_caps,
            updated_at=datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        )
        self._profiles[clean] = record
        self._persist()
        return record.to_safe_dict(self.vault.home_dir)

    def delete_profile(self, key: str) -> bool:
        self._require_unlocked()
        clean = validate_profile_key(key)
        if clean not in self._profiles:
            return False
        del self._profiles[clean]
        self._persist()
        return True

    def set_enabled(self, key: str, enabled: bool) -> dict[str, Any]:
        self._require_unlocked()
        clean = validate_profile_key(key)
        rec = self._profiles.get(clean)
        if rec is None:
            raise VaultProfileNotFoundError(f"Profile {clean!r} not found.")
        rec.enabled = bool(enabled)
        rec.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        self._persist()
        return rec.to_safe_dict(self.vault.home_dir)

    def set_capabilities(
        self,
        key: str,
        capabilities: ProfileCapabilities,
    ) -> dict[str, Any]:
        self._require_unlocked()
        clean = validate_profile_key(key)
        rec = self._profiles.get(clean)
        if rec is None:
            raise VaultProfileNotFoundError(f"Profile {clean!r} not found.")
        rec.capabilities = capabilities.effective_for_policy(rec.policy)
        rec.updated_at = datetime.now(UTC).isoformat().replace("+00:00", "Z")
        self._persist()
        return rec.to_safe_dict(self.vault.home_dir)

    def get_runtime_profile(
        self,
        key: str,
        *,
        require_enabled: bool = True,
    ) -> tuple[EnvironmentProfile, str, ProfileCapabilities]:
        """Return decrypted runtime profile for MCP execution or Test Connection."""
        self._require_unlocked()
        clean = validate_profile_key(key)
        rec = self._profiles.get(clean)
        if rec is None:
            raise VaultProfileNotFoundError(f"Profile {clean!r} not found.")
        if require_enabled and not rec.enabled:
            raise PermissionError(
                f"Profile {clean!r} is currently disabled in the Control Center."
            )
        return (
            rec.to_environment_profile(self.vault.home_dir),
            rec.password,
            rec.capabilities.effective_for_policy(rec.policy),
        )

    def active_profile_keys(self) -> list[str]:
        if not self.is_unlocked():
            return []
        return [k for k, rec in sorted(self._profiles.items()) if rec.enabled]

    def detect_legacy_sources(self) -> dict[str, Any]:
        """Inspect ~/.mirthcraft for legacy environments.yaml and v0.4.x vault/*.enc files."""
        yaml_path = self.vault.home_dir / "environments.yaml"
        yaml_keys: list[str] = []
        if yaml_path.is_file():
            try:
                cfg = load_environments(yaml_path)
                yaml_keys = sorted(cfg.profiles.keys())
            except Exception:  # noqa: BLE001
                yaml_keys = []

        v04_dir = self.vault.home_dir / "vault"
        v04_keys: list[str] = []
        if v04_dir.is_dir():
            v04_keys = [p.key for p in ProfileVault(v04_dir).list_profiles()]

        return {
            "yaml_available": bool(yaml_keys),
            "yaml_profiles": yaml_keys,
            "v04_available": bool(v04_keys),
            "v04_profiles": v04_keys,
        }

    def import_legacy_yaml(self, yaml_path: Path | None = None) -> dict[str, Any]:
        """Import plaintext/password_file profiles from ~/.mirthcraft/environments.yaml."""
        self._require_unlocked()
        target_yaml = (yaml_path or (self.vault.home_dir / "environments.yaml")).resolve()
        if not target_yaml.is_file():
            raise FileNotFoundError(f"Legacy config not found: {target_yaml}")
        cfg = load_environments(target_yaml)
        settings = Settings(config_path=target_yaml)
        imported: list[str] = []
        skipped: list[dict[str, str]] = []
        for key, prof in sorted(cfg.profiles.items()):
            try:
                pw = resolve_runtime_password(settings, prof)
                caps = ProfileCapabilities.default_for_policy(prof.policy)
                caps.logs = bool(prof.allow_server_logs)
                self.upsert_profile(
                    key=key,
                    display_name=prof.display_name,
                    base_url=prof.base_url,
                    username=prof.username,
                    password=pw,
                    policy=prof.policy,
                    verify_ssl=prof.verify_ssl,
                    ca_bundle_path=prof.ca_bundle_path,
                    workspace=prof.workspace,
                    allowed_test_hosts=list(prof.allowed_test_hosts),
                    notes=prof.notes,
                    capabilities=caps,
                )
                imported.append(key)
            except Exception as exc:  # noqa: BLE001
                skipped.append({"key": key, "reason": str(exc)})
        return {"imported": imported, "skipped": skipped}

    def import_v04_profile(
        self,
        profile_key: str,
        profile_passphrase: str,
        *,
        v04_dir: Path | None = None,
    ) -> dict[str, Any]:
        """Decrypt a v0.4.x per-profile .enc file and import it into the Master Vault."""
        self._require_unlocked()
        old_vault = ProfileVault(v04_dir or (self.vault.home_dir / "vault"))
        payload = old_vault.load_profile(profile_key, profile_passphrase)
        caps = ProfileCapabilities.default_for_policy(payload.policy)
        caps.logs = bool(payload.allow_server_logs)
        return self.upsert_profile(
            key=payload.key,
            display_name=payload.display_name,
            base_url=payload.base_url,
            username=payload.username,
            password=payload.password,
            policy=payload.policy,
            verify_ssl=payload.verify_ssl,
            ca_bundle_path=payload.ca_bundle_path,
            workspace=payload.workspace,
            allowed_test_hosts=list(payload.allowed_test_hosts),
            notes=payload.notes,
            capabilities=caps,
        )

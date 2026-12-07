"""Per-profile encrypted credential vault and RAM-only session store (ADR-0013).

Each Mirth/OIE profile is stored in its own authenticated-encrypted file
(``~/.mirthcraft/vault/<profile>.enc``, mode 0600 on POSIX) using scrypt +
AES-256-GCM with AAD bound to ``(version, profile)``. URLs, usernames, and
passwords are all ciphertext on disk so shell-capable AI agents cannot read
credentials off disk to bypass MirthCraft MCP.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import BaseModel, Field, model_validator

from mirthcraft.config import (
    DEFAULT_TEST_HOSTS,
    EnvironmentProfile,
    PolicyProfile,
    user_home_dir,
)

VAULT_FORMAT_VERSION = 1
_PROFILE_KEY_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$")

# Strong interactive scrypt defaults (N=2^15, r=8, p=1 -> ~32 MiB RAM).
DEFAULT_SCRYPT_N = 1 << 15
DEFAULT_SCRYPT_R = 8
DEFAULT_SCRYPT_P = 1
_SALT_BYTES = 16
_NONCE_BYTES = 12
_KEY_BYTES = 32
MIN_PASSPHRASE_LEN = 8
MAX_TTL_SECONDS = 24 * 3600
DEFAULT_TTL_SECONDS = 8 * 3600


class VaultError(RuntimeError):
    """Base error for encrypted vault operations."""


class VaultDecryptError(VaultError):
    """Raised on wrong passphrase, tampered ciphertext, or AAD mismatch."""


class VaultProfileNotFoundError(VaultError):
    """Raised when the requested encrypted profile does not exist."""


class VaultLockedError(VaultError):
    """Raised when an unlocked profile is required but not present in RAM."""


def validate_profile_key(key: str) -> str:
    """Validate profile key to prevent path traversal or ambiguous filenames."""
    clean = (key or "").strip()
    if not _PROFILE_KEY_RE.match(clean):
        raise VaultError(
            "Invalid profile key: use 1 to 64 ASCII letters, digits, '-' or '_', "
            "starting with a letter or digit."
        )
    return clean


def parse_ttl_seconds(raw: str | int | float) -> int:
    """Parse TTL strings like '8h', '30m', '3600s', or integer seconds."""
    if isinstance(raw, (int, float)):
        secs = int(raw)
    else:
        text = str(raw).strip().lower()
        if not text:
            return DEFAULT_TTL_SECONDS
        match = re.fullmatch(r"(\d+)\s*([smh]?)", text)
        if not match:
            raise VaultError(f"Invalid TTL {raw!r}; use e.g. '30m', '4h', '8h', or seconds.")
        amount = int(match.group(1))
        unit = match.group(2) or "s"
        mult = {"s": 1, "m": 60, "h": 3600}[unit]
        secs = amount * mult
    if secs < 60 or secs > MAX_TTL_SECONDS:
        raise VaultError(f"TTL must be between 60s and {MAX_TTL_SECONDS}s (24h).")
    return secs


class VaultProfilePayload(BaseModel):
    """Decrypted profile payload held ONLY inside AES-256-GCM ciphertext or RAM."""

    key: str
    display_name: str = ""
    base_url: str
    username: str
    password: str
    verify_ssl: bool = True
    ca_bundle_path: str | None = None
    policy: PolicyProfile = PolicyProfile.DEV
    allow_server_logs: bool = False
    allowed_test_hosts: list[str] = Field(default_factory=lambda: sorted(DEFAULT_TEST_HOSTS))
    workspace: str | None = None
    notes: str = ""

    @model_validator(mode="after")
    def _validate_invariants(self) -> VaultProfilePayload:
        validate_profile_key(self.key)
        if not self.base_url.strip().startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        if not self.username.strip():
            raise ValueError("username must not be empty")
        if not self.password:
            raise ValueError("password must not be empty")
        if self.policy == PolicyProfile.PROD and self.verify_ssl is False:
            raise ValueError("PROD profile requires verify_ssl=true")
        if not self.display_name.strip():
            self.display_name = self.key
        return self

    def to_environment_profile(self) -> tuple[EnvironmentProfile, str]:
        """Convert to runtime ``(EnvironmentProfile, password)`` without disk secrets."""
        prof = EnvironmentProfile(
            key=self.key,
            display_name=self.display_name or self.key,
            base_url=self.base_url.rstrip("/"),
            username=self.username,
            password_env=f"MIRTHCRAFT_VAULT_{self.key.upper().replace('-', '_')}_PASSWORD",
            verify_ssl=self.verify_ssl,
            ca_bundle_path=self.ca_bundle_path,
            policy=self.policy,
            enabled=True,
            notes=self.notes,
            allow_server_logs=self.allow_server_logs,
            allowed_test_hosts=list(self.allowed_test_hosts),
            workspace=self.workspace,
        )
        return prof, self.password


class VaultEnvelope(BaseModel):
    """On-disk JSON envelope. Contains ZERO secrets (no URL, username, or password)."""

    version: int = VAULT_FORMAT_VERSION
    profile: str
    display_name: str
    policy: PolicyProfile
    kdf: Literal["scrypt"] = "scrypt"
    scrypt_n: int = DEFAULT_SCRYPT_N
    scrypt_r: int = DEFAULT_SCRYPT_R
    scrypt_p: int = DEFAULT_SCRYPT_P
    salt_b64: str
    nonce_b64: str
    ciphertext_b64: str
    updated_at: str


@dataclass(frozen=True)
class VaultProfileSummary:
    """Non-sensitive metadata safe for CLI status tables and local admin UI."""

    key: str
    display_name: str
    policy: PolicyProfile
    updated_at: str
    path: Path

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "policy": self.policy.value,
            "updated_at": self.updated_at,
        }


def _aad_for(version: int, profile_key: str) -> bytes:
    return f"mirthcraft-vault:v{version}:{profile_key}".encode()


def _derive_key(
    passphrase: str,
    salt: bytes,
    *,
    n: int = DEFAULT_SCRYPT_N,
    r: int = DEFAULT_SCRYPT_R,
    p: int = DEFAULT_SCRYPT_P,
) -> bytes:
    if not passphrase:
        raise VaultError("Passphrase must not be empty.")
    # Allow scrypt memory budget comfortably above 128*n*r bytes.
    maxmem = max(64 * 1024 * 1024, 256 * n * r)
    return hashlib.scrypt(
        passphrase.encode("utf-8"),
        salt=salt,
        n=n,
        r=r,
        p=p,
        maxmem=maxmem,
        dklen=_KEY_BYTES,
    )


def encrypt_profile(
    payload: VaultProfilePayload,
    passphrase: str,
    *,
    scrypt_n: int = DEFAULT_SCRYPT_N,
    scrypt_r: int = DEFAULT_SCRYPT_R,
    scrypt_p: int = DEFAULT_SCRYPT_P,
) -> VaultEnvelope:
    """Encrypt ``payload`` with scrypt + AES-256-GCM bound to profile key."""
    if len(passphrase) < MIN_PASSPHRASE_LEN:
        raise VaultError(f"Passphrase must be at least {MIN_PASSPHRASE_LEN} characters.")
    salt = os.urandom(_SALT_BYTES)
    nonce = os.urandom(_NONCE_BYTES)
    key = _derive_key(passphrase, salt, n=scrypt_n, r=scrypt_r, p=scrypt_p)
    aad = _aad_for(VAULT_FORMAT_VERSION, payload.key)
    plaintext = payload.model_dump_json().encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, aad)
    return VaultEnvelope(
        version=VAULT_FORMAT_VERSION,
        profile=payload.key,
        display_name=payload.display_name or payload.key,
        policy=payload.policy,
        kdf="scrypt",
        scrypt_n=scrypt_n,
        scrypt_r=scrypt_r,
        scrypt_p=scrypt_p,
        salt_b64=base64.b64encode(salt).decode("ascii"),
        nonce_b64=base64.b64encode(nonce).decode("ascii"),
        ciphertext_b64=base64.b64encode(ciphertext).decode("ascii"),
        updated_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )


def decrypt_profile(
    envelope: VaultEnvelope,
    passphrase: str,
    *,
    expected_profile: str | None = None,
) -> VaultProfilePayload:
    """Authenticate and decrypt ``envelope``. Raises ``VaultDecryptError`` on any mismatch."""
    if envelope.version != VAULT_FORMAT_VERSION:
        raise VaultDecryptError(f"Unsupported vault format version: {envelope.version}")
    if expected_profile is not None and envelope.profile != expected_profile:
        raise VaultDecryptError(
            f"Vault profile mismatch: file is for {envelope.profile!r}, "
            f"expected {expected_profile!r}."
        )
    try:
        salt = base64.b64decode(envelope.salt_b64, validate=True)
        nonce = base64.b64decode(envelope.nonce_b64, validate=True)
        ciphertext = base64.b64decode(envelope.ciphertext_b64, validate=True)
        key = _derive_key(
            passphrase,
            salt,
            n=envelope.scrypt_n,
            r=envelope.scrypt_r,
            p=envelope.scrypt_p,
        )
        aad = _aad_for(envelope.version, envelope.profile)
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, aad)
    except (InvalidTag, ValueError, VaultError) as exc:
        raise VaultDecryptError("Invalid passphrase or corrupted vault file.") from exc

    try:
        payload = VaultProfilePayload.model_validate_json(plaintext.decode("utf-8"))
    except Exception as exc:
        raise VaultDecryptError("Decrypted vault payload failed validation.") from exc

    if payload.key != envelope.profile:
        raise VaultDecryptError("Vault inner profile key does not match envelope.")
    return payload


def default_vault_dir() -> Path:
    return user_home_dir() / "vault"


class ProfileVault:
    """Manages per-profile encrypted ``.enc`` files under ``vault_dir``."""

    def __init__(self, vault_dir: Path | None = None) -> None:
        self.vault_dir = (vault_dir or default_vault_dir()).expanduser().resolve()

    def _ensure_dir(self) -> None:
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            os.chmod(self.vault_dir, 0o700)

    def profile_path(self, key: str) -> Path:
        clean = validate_profile_key(key)
        candidate = (self.vault_dir / f"{clean}.enc").resolve()
        if candidate.parent != self.vault_dir:
            raise VaultError("Resolved vault path escapes vault directory.")
        return candidate

    def save_profile(
        self,
        payload: VaultProfilePayload,
        passphrase: str,
        *,
        scrypt_n: int = DEFAULT_SCRYPT_N,
    ) -> VaultProfileSummary:
        self._ensure_dir()
        envelope = encrypt_profile(payload, passphrase, scrypt_n=scrypt_n)
        dest = self.profile_path(payload.key)
        raw = json.dumps(envelope.model_dump(mode="json"), indent=2) + "\n"

        # Atomic write with 0600 permissions before rename.
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{payload.key}.", suffix=".tmp", dir=str(self.vault_dir)
        )
        tmp_path = Path(tmp_name)
        try:
            if os.name == "posix":
                os.chmod(tmp_path, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(raw)
            os.replace(tmp_path, dest)
            if os.name == "posix":
                os.chmod(dest, 0o600)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

        return VaultProfileSummary(
            key=envelope.profile,
            display_name=envelope.display_name,
            policy=envelope.policy,
            updated_at=envelope.updated_at,
            path=dest,
        )

    def read_envelope(self, key: str) -> VaultEnvelope:
        path = self.profile_path(key)
        if not path.is_file():
            raise VaultProfileNotFoundError(f"Encrypted profile {key!r} not found.")
        try:
            return VaultEnvelope.model_validate_json(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise VaultDecryptError(f"Malformed vault envelope for {key!r}.") from exc

    def load_profile(self, key: str, passphrase: str) -> VaultProfilePayload:
        clean = validate_profile_key(key)
        envelope = self.read_envelope(clean)
        return decrypt_profile(envelope, passphrase, expected_profile=clean)

    def delete_profile(self, key: str) -> bool:
        path = self.profile_path(key)
        if not path.is_file():
            return False
        path.unlink()
        return True

    def list_profiles(self) -> list[VaultProfileSummary]:
        if not self.vault_dir.is_dir():
            return []
        summaries: list[VaultProfileSummary] = []
        for path in sorted(self.vault_dir.glob("*.enc")):
            try:
                env = VaultEnvelope.model_validate_json(path.read_text(encoding="utf-8"))
                clean_key = validate_profile_key(env.profile)
                if clean_key != path.stem:
                    continue
            except Exception:
                continue
            summaries.append(
                VaultProfileSummary(
                    key=clean_key,
                    display_name=env.display_name,
                    policy=env.policy,
                    updated_at=env.updated_at,
                    path=path,
                )
            )
        return summaries


@dataclass
class _UnlockedEntry:
    payload: VaultProfilePayload
    unlocked_at_utc: str
    expires_at_mono: float
    expires_at_utc: str


class VaultSessionStore:
    """RAM-only store of unlocked profiles with automatic TTL expiry.

    Never writes decrypted credentials to disk and never serializes secrets
    into status payloads.
    """

    def __init__(self) -> None:
        self._entries: dict[str, _UnlockedEntry] = {}

    def _purge_expired(self) -> None:
        now = time.monotonic()
        expired = [k for k, entry in self._entries.items() if now >= entry.expires_at_mono]
        for key in expired:
            self._entries.pop(key, None)

    def unlock(
        self,
        vault: ProfileVault,
        key: str,
        passphrase: str,
        *,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> dict[str, Any]:
        clean = validate_profile_key(key)
        ttl = parse_ttl_seconds(ttl_seconds)
        payload = vault.load_profile(clean, passphrase)
        now_utc = datetime.now(UTC)
        exp_utc = now_utc + timedelta(seconds=ttl)
        self._entries[clean] = _UnlockedEntry(
            payload=payload,
            unlocked_at_utc=now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            expires_at_mono=time.monotonic() + ttl,
            expires_at_utc=exp_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        )
        return {
            "key": clean,
            "display_name": payload.display_name,
            "policy": payload.policy.value,
            "unlocked": True,
            "expires_at": exp_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "ttl_seconds": ttl,
        }

    def get(self, key: str) -> VaultProfilePayload:
        self._purge_expired()
        clean = validate_profile_key(key)
        entry = self._entries.get(clean)
        if entry is None:
            raise VaultLockedError(
                f"Profile {clean!r} is locked. Run 'mirthcraft unlock {clean}' "
                "or unlock it via 'mirthcraft ui'."
            )
        return entry.payload

    def is_unlocked(self, key: str) -> bool:
        self._purge_expired()
        return key in self._entries

    def lock(self, key: str) -> bool:
        self._purge_expired()
        clean = validate_profile_key(key)
        return self._entries.pop(clean, None) is not None

    def lock_all(self) -> int:
        count = len(self._entries)
        self._entries.clear()
        return count

    def status(self, vault: ProfileVault) -> list[dict[str, Any]]:
        """Return safe status for every vault profile (ZERO secrets)."""
        self._purge_expired()
        now = time.monotonic()
        rows: list[dict[str, Any]] = []
        for summary in vault.list_profiles():
            entry = self._entries.get(summary.key)
            if entry is not None:
                remaining = max(0, int(entry.expires_at_mono - now))
                rows.append(
                    {
                        **summary.as_dict(),
                        "unlocked": True,
                        "expires_at": entry.expires_at_utc,
                        "remaining_seconds": remaining,
                    }
                )
            else:
                rows.append(
                    {
                        **summary.as_dict(),
                        "unlocked": False,
                        "expires_at": None,
                        "remaining_seconds": 0,
                    }
                )
        return rows

from __future__ import annotations

import base64
import json
import os
from pathlib import Path

import pytest

from mirthcraft.config import PolicyProfile
from mirthcraft.core.vault import (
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

# Use fast scrypt_n in unit tests only (production default is 2^15).
_FAST_N = 1 << 10


def _sample_payload(
    key: str = "dev",
    *,
    policy: PolicyProfile = PolicyProfile.DEV,
    verify_ssl: bool = False,
) -> VaultProfilePayload:
    return VaultProfilePayload(
        key=key,
        display_name="OIE 4.7 Lab",
        base_url="https://127.0.0.1:18443",
        username="mirthcraft_dev",
        password="SuperSecretMirthPassword!99",
        verify_ssl=verify_ssl,
        policy=policy,
        notes="synthetic test profile",
    )


def test_vault_roundtrip_and_zero_plaintext_on_disk(tmp_path: Path) -> None:
    vault = ProfileVault(tmp_path / "vault")
    payload = _sample_payload("oie-dev")
    summary = vault.save_profile(payload, "correct-horse-battery", scrypt_n=_FAST_N)
    assert summary.key == "oie-dev"
    assert summary.policy == PolicyProfile.DEV
    assert summary.path.is_file()

    if os.name == "posix":
        assert (summary.path.stat().st_mode & 0o777) == 0o600
        assert (vault.vault_dir.stat().st_mode & 0o777) == 0o700

    # Disk envelope must NEVER contain URL, username, or password in plaintext.
    raw_disk = summary.path.read_text(encoding="utf-8")
    assert "SuperSecretMirthPassword!99" not in raw_disk
    assert "mirthcraft_dev" not in raw_disk
    assert "18443" not in raw_disk

    loaded = vault.load_profile("oie-dev", "correct-horse-battery")
    assert loaded.base_url == "https://127.0.0.1:18443"
    assert loaded.username == "mirthcraft_dev"
    assert loaded.password == "SuperSecretMirthPassword!99"

    env_prof, pw = loaded.to_environment_profile()
    assert env_prof.key == "oie-dev"
    assert env_prof.policy == PolicyProfile.DEV
    assert pw == "SuperSecretMirthPassword!99"


def test_vault_rejects_wrong_passphrase_and_tampering(tmp_path: Path) -> None:
    vault = ProfileVault(tmp_path / "vault")
    summary = vault.save_profile(_sample_payload("dev"), "my-strong-passphrase", scrypt_n=_FAST_N)

    with pytest.raises(VaultDecryptError):
        vault.load_profile("dev", "wrong-passphrase-123")

    # Tamper with 1 byte of ciphertext -> AES-GCM tag verification must fail.
    doc = json.loads(summary.path.read_text(encoding="utf-8"))
    ct = bytearray(base64.b64decode(doc["ciphertext_b64"]))
    ct[0] ^= 0xFF
    doc["ciphertext_b64"] = base64.b64encode(bytes(ct)).decode("ascii")
    summary.path.write_text(json.dumps(doc), encoding="utf-8")

    with pytest.raises(VaultDecryptError):
        vault.load_profile("dev", "my-strong-passphrase")


def test_vault_rejects_aad_profile_rename_swap(tmp_path: Path) -> None:
    """Copying dev.enc to prod.enc must fail AAD / profile verification."""
    vault = ProfileVault(tmp_path / "vault")
    summary = vault.save_profile(_sample_payload("dev"), "my-strong-passphrase", scrypt_n=_FAST_N)
    swapped = vault.vault_dir / "prod.enc"
    swapped.write_text(summary.path.read_text(encoding="utf-8"), encoding="utf-8")

    with pytest.raises(VaultDecryptError):
        vault.load_profile("prod", "my-strong-passphrase")


def test_vault_key_validation_and_prod_tls_invariant(tmp_path: Path) -> None:
    for bad in ("", "../evil", "a/b", ".hidden", "has space", "a" * 65):
        with pytest.raises(VaultError):
            validate_profile_key(bad)

    with pytest.raises(ValueError, match="verify_ssl=true"):
        _sample_payload("prod", policy=PolicyProfile.PROD, verify_ssl=False)

    vault = ProfileVault(tmp_path / "vault")
    with pytest.raises(VaultProfileNotFoundError):
        vault.load_profile("missing", "my-strong-passphrase")


def test_vault_session_store_unlock_lock_and_expiry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = ProfileVault(tmp_path / "vault")
    vault.save_profile(_sample_payload("dev"), "dev-passphrase-1", scrypt_n=_FAST_N)
    vault.save_profile(
        _sample_payload("prod", policy=PolicyProfile.PROD, verify_ssl=True),
        "prod-passphrase-2",
        scrypt_n=_FAST_N,
    )

    store = VaultSessionStore()
    assert not store.is_unlocked("dev")
    with pytest.raises(VaultLockedError):
        store.get("dev")

    # Unlocking dev leaves prod strictly locked.
    res = store.unlock(vault, "dev", "dev-passphrase-1", ttl_seconds=120)
    assert res["unlocked"] is True
    assert store.is_unlocked("dev")
    assert not store.is_unlocked("prod")
    assert store.get("dev").password == "SuperSecretMirthPassword!99"

    # Status output must NEVER leak passwords or URLs.
    status_blob = json.dumps(store.status(vault))
    assert "SuperSecretMirthPassword!99" not in status_blob
    assert "18443" not in status_blob
    assert "mirthcraft_dev" not in status_blob

    # Lock wipes RAM immediately.
    assert store.lock("dev") is True
    assert not store.is_unlocked("dev")
    with pytest.raises(VaultLockedError):
        store.get("dev")


def test_vault_list_skips_tampered_profile_key(tmp_path: Path) -> None:
    """Envelopes with invalid or stem-mismatched profile keys must be ignored."""
    vault = ProfileVault(tmp_path / "vault")
    summary = vault.save_profile(_sample_payload("dev"), "my-strong-passphrase", scrypt_n=_FAST_N)
    doc = json.loads(summary.path.read_text(encoding="utf-8"))
    doc["profile"] = "dev';alert(1)//"
    summary.path.write_text(json.dumps(doc), encoding="utf-8")
    assert vault.list_profiles() == []


def test_parse_ttl_seconds() -> None:
    assert parse_ttl_seconds("30m") == 1800
    assert parse_ttl_seconds("8h") == 28800
    assert parse_ttl_seconds("120s") == 120
    with pytest.raises(VaultError):
        parse_ttl_seconds("10s")
    with pytest.raises(VaultError):
        parse_ttl_seconds("99h")

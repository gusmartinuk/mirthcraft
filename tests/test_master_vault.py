"""Unit tests for MC-140: Unified Master Vault, partial edit, live capabilities, and import."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from mirthcraft.config import PolicyProfile
from mirthcraft.core.master_vault import (
    MasterVault,
    MasterVaultSession,
    ProfileCapabilities,
)
from mirthcraft.core.vault import (
    ProfileVault,
    VaultDecryptError,
    VaultError,
    VaultProfilePayload,
)


def test_master_vault_setup_unlock_edit_and_write_only_secrets(tmp_path: Path) -> None:
    vault = MasterVault(home_dir=tmp_path)
    session = MasterVaultSession(vault)
    assert session.is_initialized() is False
    assert session.is_unlocked() is False

    session.setup_and_unlock("master-pass-1234", ttl_seconds=3600)
    assert session.is_initialized() is True
    assert session.is_unlocked() is True
    if os.name == "posix":
        assert (vault.path.stat().st_mode & 0o777) == 0o600

    # Add DEV profile
    added = session.upsert_profile(
        key="oielab-dev",
        display_name="OIE 4.7 Lab",
        base_url="https://127.0.0.1:18443",
        username="mirthcraft_dev",
        password="super-secret-mirth-pw",
        policy=PolicyProfile.DEV,
        verify_ssl=False,
    )
    assert "password" not in added
    assert added["has_password"] is True
    assert added["enabled"] is True

    # Non-destructive partial edit: change URL/display_name with empty password -> keeps secret!
    edited = session.upsert_profile(
        key="oielab-dev",
        display_name="OIE 4.7 Primary",
        base_url="https://127.0.0.1:18444",
        username="mirthcraft_dev",
        password="",
        policy=PolicyProfile.DEV,
        verify_ssl=False,
    )
    assert edited["base_url"] == "https://127.0.0.1:18444"
    assert "password" not in edited
    env_prof, pw, _caps = session.get_runtime_profile("oielab-dev")
    assert pw == "super-secret-mirth-pw"
    assert env_prof.base_url == "https://127.0.0.1:18444"

    # Lock clears RAM; wrong passphrase fails closed; right passphrase restores
    session.lock()
    assert session.is_unlocked() is False
    with pytest.raises(VaultDecryptError):
        session.unlock("wrong-passphrase")

    count = session.unlock("master-pass-1234")
    assert count == 1
    assert session.get_runtime_profile("oielab-dev")[1] == "super-secret-mirth-pw"


def test_master_vault_prod_immutability_and_live_toggles(tmp_path: Path) -> None:
    vault = MasterVault(home_dir=tmp_path)
    session = MasterVaultSession(vault)
    session.setup_and_unlock("master-pass-1234")

    # PROD + verify_ssl=False refused
    with pytest.raises(ValueError, match="PROD"):
        session.upsert_profile(
            key="nhs-prod",
            base_url="https://mirth.prod:8443",
            username="mirthcraft_ro",
            password="prod-password",
            policy=PolicyProfile.PROD,
            verify_ssl=False,
        )

    # PROD capabilities forcibly clamp write/deploy/test to False
    prod = session.upsert_profile(
        key="nhs-prod",
        base_url="https://mirth.prod:8443",
        username="mirthcraft_ro",
        password="prod-password",
        policy=PolicyProfile.PROD,
        verify_ssl=True,
        capabilities=ProfileCapabilities(read=True, write=True, deploy=True, test=True, logs=True),
    )
    assert prod["capabilities"]["write"] is False
    assert prod["capabilities"]["deploy"] is False
    assert prod["capabilities"]["test"] is False
    assert prod["capabilities"]["read"] is True

    _, _, prod_caps = session.get_runtime_profile("nhs-prod")
    assert prod_caps.allows_tool("list_channels", PolicyProfile.PROD) is True
    assert prod_caps.allows_tool("push_channel", PolicyProfile.PROD) is False
    assert prod_caps.allows_tool("rollback_channel_revision", PolicyProfile.PROD) is False

    # DEV live toggle ON/OFF and Write toggle
    session.upsert_profile(
        key="dev-lab",
        base_url="https://127.0.0.1:18443",
        username="mirthcraft_dev",
        password="dev-password",
        policy=PolicyProfile.DEV,
        verify_ssl=False,
    )
    session.set_capabilities(
        "dev-lab",
        ProfileCapabilities(read=True, write=False, deploy=False, test=False, logs=True),
    )
    _, _, dev_caps = session.get_runtime_profile("dev-lab")
    assert dev_caps.allows_tool("list_channels", PolicyProfile.DEV) is True
    assert dev_caps.allows_tool("push_channel", PolicyProfile.DEV) is False

    session.set_enabled("dev-lab", False)
    assert "dev-lab" not in session.active_profile_keys()
    with pytest.raises(PermissionError, match="disabled"):
        session.get_runtime_profile("dev-lab", require_enabled=True)


def test_master_vault_imports_legacy_v04_profile(tmp_path: Path) -> None:
    old_dir = tmp_path / "vault"
    old_vault = ProfileVault(old_dir)
    old_vault.save_profile(
        VaultProfilePayload(
            key="mirthoss-dev",
            display_name="Mirth OSS 4.5.2",
            base_url="https://127.0.0.1:19443",
            username="mirthcraft_dev",
            password="legacy-password",
            policy=PolicyProfile.DEV,
            verify_ssl=False,
            allow_server_logs=False,
            allowed_test_hosts=["127.0.0.1", "127.0.0.2"],
            notes="Migrated lab note",
        ),
        "old-pass-1234",
    )

    session = MasterVaultSession(MasterVault(home_dir=tmp_path))
    detected = session.detect_legacy_sources()
    assert detected["v04_available"] is True
    assert detected["v04_profiles"] == ["mirthoss-dev"]

    session.setup_and_unlock("new-master-1234")
    imported = session.import_v04_profile("mirthoss-dev", "old-pass-1234")
    assert imported["key"] == "mirthoss-dev"
    assert imported["allowed_test_hosts"] == ["127.0.0.1", "127.0.0.2"]
    assert imported["notes"] == "Migrated lab note"
    assert imported["capabilities"]["logs"] is False
    env_prof, pw, _caps = session.get_runtime_profile("mirthoss-dev")
    assert pw == "legacy-password"
    assert env_prof.notes == "Migrated lab note"
    assert env_prof.allow_server_logs is False

    with pytest.raises(VaultError):
        session.upsert_profile(
            key="brand-new",
            base_url="https://127.0.0.1:8443",
            username="u",
            password="",
        )


def test_master_vault_refuses_scrypt_downgrade(tmp_path: Path) -> None:
    import json

    vault = MasterVault(home_dir=tmp_path)
    vault.save("master-pass-1234", {})
    doc = json.loads(vault.path.read_text(encoding="utf-8"))
    doc["scrypt_n"] = 1024
    vault.path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(VaultDecryptError, match="floor"):
        vault.unlock("master-pass-1234")


def test_master_vault_persists_and_rotates_session_key_encrypted(tmp_path: Path) -> None:
    vault = MasterVault(home_dir=tmp_path)
    s1 = MasterVaultSession(vault)
    s1.setup_and_unlock("master-pass-1234")
    key1 = s1.get_or_create_session_key()
    assert key1.startswith("mc_sess_")

    # Session key is encrypted inside vault.enc (never plaintext on disk)
    raw_disk = vault.path.read_text(encoding="utf-8")
    assert key1 not in raw_disk

    # Survives lock + restart + unlock
    s1.lock()
    s2 = MasterVaultSession(MasterVault(home_dir=tmp_path))
    s2.unlock("master-pass-1234")
    assert s2.get_or_create_session_key() == key1

    # Explicit rotation persists new key
    key2 = s2.rotate_session_key()
    assert key2 != key1
    s2.lock()
    s3 = MasterVaultSession(MasterVault(home_dir=tmp_path))
    s3.unlock("master-pass-1234")
    assert s3.get_or_create_session_key() == key2

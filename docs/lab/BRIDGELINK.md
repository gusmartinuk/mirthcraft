# Lab: BridgeLink (Innovar Healthcare)

Status: **Provisioned locally** (backlog `MC-156`, ADR-0015).  
Profile key: `bridgelink` in `config/environments.yaml` (`enabled: true`; loopback lab).

## Intent

Third DEV target using **open-source BridgeLink**, separate from sibling oielab
and `labs/mirthoss`, so MirthCraft can smoke and dual/triple-lab test against
OIE, Mirth Connect OSS, and BridgeLink.

## Pin (ADR-0015)

| Item | Value |
| --- | --- |
| Image | `innovarhealthcare/bridgelink:26.9.0` |
| Compose project | `bridgelink` |
| Scaffold path | [`labs/bridgelink/`](../../labs/bridgelink/) |
| HTTPS (host) | `https://127.0.0.1:20443` → container `8443` |
| MLLP sample (host) | `127.0.0.1:18661` → container `6661` |
| MLLP test range (host) | `6681–6690` → container `6681–6690` (all interfaces; host + OpenHands via host-gateway) |
| Optional WebAdmin | `https://127.0.0.1:20444` (Compose profile `webadmin`; BSL 1.1) |
| DB | Embedded Derby (lab default) |

HTTPS stays loopback-only. MLLP `6681–6690` is published on all interfaces so
sibling containers can reach the host gateway. Avoids mirthoss `6660–6670` and
oielab `6671–6680`. Does **not** bind host `8443` (reserved for mirthoss Java Admin).

## Free / OSS plugins

| Capability | How it ships |
| --- | --- |
| Stock connectors & data types | Built into the BridgeLink image |
| Lookup Manager | Built into BridgeLink core (MPL-2.0) |
| Version History | Built into BridgeLink core (MPL-2.0) |
| Extra free extension ZIPs | Drop under `labs/bridgelink/custom-extensions/` |

Commercial Innovar plugins (ASTM, OIDC/Cognito SSO, Advanced Access Control,
SIEM, SSL Settings, AI Assistant) are **not** vendored. Optional WebAdmin is a
separate BSL 1.1 image; accept its license yourself with `BL_ACCEPT_LICENSE=1`.

## Start / stop

```bash
cd labs/bridgelink
mkdir -p secrets && printf 'admin' > secrets/admin_password
docker compose up -d
docker compose ps
docker compose down
```

Default first-boot admin password is `admin` / `admin`. Store it in a
**gitignored** password file for MirthCraft:

```bash
# Example: do not commit this file
printf '%s' 'admin' > labs/bridgelink/secrets/admin_password
```

Optional WebAdmin:

```bash
BL_ACCEPT_LICENSE=1 docker compose --profile webadmin up -d
# https://127.0.0.1:20444
```

## Wire MirthCraft

```bash
export MIRTHCRAFT_TARGET=bridgelink
export MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE="$PWD/labs/bridgelink/secrets/admin_password"
mirthcraft info
python scripts/smoke_bridgelink.py
```

TLS is self-signed; profile uses `verify_ssl: false` for the lab only.

```bash
mirthcraft init --non-interactive --preset bridgelink \
  --password-file labs/bridgelink/secrets/admin_password
```

## Triple-lab testing

| Lab | Script | Skip behavior |
| --- | --- | --- |
| oielab | `scripts/smoke_oielab.py` | Exit 0 `SKIP` if unreachable |
| mirthoss | `scripts/smoke_mirth_oss.py` | Exit 0 `SKIP` if unreachable / profile disabled |
| bridgelink | `scripts/smoke_bridgelink.py` | Exit 0 `SKIP` if unreachable / profile disabled |

```bash
make smoke-labs
```

CI stays offline-friendly: smokes skip when labs are down.

## Constraints

- Bind HTTPS loopback only (`127.0.0.1:20443`). Exception: MLLP test ports
  `6681–6690` are published on all interfaces for host + OpenHands.
- Synthetic data only.
- No git submodule; env-URL + password-file integration like oielab/mirthoss.
- Keep passwords and commercial plugin ZIPs out of git.

---
Updated: 2026-12-11T13:40:00Z
AI: Composer (Cursor)
Change: Initial BridgeLink lab docs (ports, free plugins, smoke wiring).

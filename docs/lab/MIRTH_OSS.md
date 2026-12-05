# Lab: Open-source Mirth Connect

Status: **Scaffolded** (backlog `MC-051`, ADR-0009).  
Profile key: `mirth_oss` in `config/environments.yaml` (`enabled: false` until you start the lab).

## Intent

Second DEV/TEST target using **standard open-source Mirth Connect** — separate from sibling oielab — so MirthCraft can smoke and (later) dual-lab test against both engines.

## Pin (ADR-0009)

| Item | Value |
| --- | --- |
| Image | `nextgenhealthcare/connect:4.5.2` |
| Compose project | `mirthoss` |
| Scaffold path | [`labs/mirthoss/`](../../labs/mirthoss/) |
| HTTPS (host) | `https://127.0.0.1:19443` → container `8443` |
| MLLP sample (host) | `127.0.0.1:17661` → container `6661` |
| DB | Embedded Derby (lab default) |

Ports intentionally avoid oielab (`18443`, `16661+`).

## Start / stop

```bash
cd labs/mirthoss
docker compose up -d
docker compose ps
docker compose down
```

Default first-boot admin password is `admin` (`MIRTH_ADMIN_PASSWORD`). Change it in Administrator, then store the new value in a **gitignored** password file:

```bash
# Example — do not commit this file
printf '%s' 'your-new-password' > /absolute/path/to/mirth_oss_admin_password
```

## Wire MirthCraft

1. Set `enabled: true` on the `mirth_oss` profile in `config/environments.yaml` (local only; prefer a gitignored overlay if you must avoid committing enablement).
2. Point MirthCraft at the lab:

```bash
export MIRTHCRAFT_TARGET=mirth_oss
export MIRTHCRAFT_MIRTH_PASSWORD_FILE=/absolute/path/to/mirth_oss_admin_password
# Optional override if environments.yaml still disabled:
# export MIRTHCRAFT_BASE_URL=https://127.0.0.1:19443
mirthcraft info
python scripts/smoke_mirth_oss.py
```

TLS is self-signed; profile uses `verify_ssl: false` for the lab only.

## Dual-lab testing

| Lab | Script | Skip behavior |
| --- | --- | --- |
| oielab | `scripts/smoke_oielab.py` | Exit 0 `SKIP` if unreachable |
| mirthoss | `scripts/smoke_mirth_oss.py` | Exit 0 `SKIP` if unreachable / profile disabled |

CI stays offline-friendly: both smokes skip when labs are down. Operators run them locally when both Compose stacks are up.

## Constraints

- Bind loopback only.
- Synthetic data only.
- No git submodule; same env-URL integration style as oielab.
- Do not enable `mirth_oss` in committed YAML until the team agrees the lab is the default second target.

---
Updated: 2026-12-05T16:42:16Z  
AI: Composer (Cursor)  
Change: MC-051 scaffold + ADR-0009 port/image pin.

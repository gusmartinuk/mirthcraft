# Lab: Open-source Mirth Connect

Status: **Provisioned locally** (backlog `MC-051`, ADR-0009).  
Profile key: `mirth_oss` in `config/environments.yaml` (`enabled: true`; loopback lab).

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

1. Start the lab (`cd labs/mirthoss && docker compose up -d`).
2. Store the admin password in `labs/mirthoss/secrets/admin_password` (gitignored).
3. Point MirthCraft at the lab:

```bash
export MIRTHCRAFT_TARGET=mirth_oss
export MIRTHCRAFT_MIRTH_PASSWORD_FILE="$PWD/labs/mirthoss/secrets/admin_password"
mirthcraft info
python scripts/smoke_mirth_oss.py
```

Default first-boot password is `admin` — change it after first login.

TLS is self-signed; profile uses `verify_ssl: false` for the lab only.

## Dual-lab testing

| Lab | Script | Skip behavior |
| --- | --- | --- |
| oielab | `scripts/smoke_oielab.py` | Exit 0 `SKIP` if unreachable |
| mirthoss | `scripts/smoke_mirth_oss.py` | Exit 0 `SKIP` if unreachable / profile disabled |
| mirthoss seed | `scripts/seed_mirthoss.py` | Idempotent synthetic channel (`mirthoss-sample-adt`) |
| mirthoss MLLP | `scripts/seed_mirthoss_mllp.py` + `e2e_mirthoss_mllp.py` | ADT listener on host `17661` (container `6661`) |
| code templates | `scripts/seed_code_templates.py` + `e2e_code_templates.py` | Synthetic `mirthcraft-sample-helpers` / `mcSampleHelper` |

```bash
make seed-mirthoss
make seed-code-templates
make e2e-mirthoss-mllp   # deploy MLLP channel + send synthetic ADT, expect AA
make e2e-code-templates  # pull → edit → dry-run push on both labs
make smoke-labs
```

CI stays offline-friendly: smokes skip when labs are down. Operators run them locally when both Compose stacks are up.

## Constraints

- Bind loopback only.
- Synthetic data only.
- No git submodule; same env-URL integration style as oielab.
- Keep passwords out of git (`labs/mirthoss/secrets/` is ignored).

---
Updated: 2026-12-05T17:37:10Z  
AI: Composer (Cursor)  
Change: Documented synthetic code-template seed + E2E.

# Password wiring for local labs (`MC-050`)

## Preferred: password file

`pydantic-settings` does **not** expand `$(...)` inside `.env` files.

```bash
# MirthCraft/.env
MIRTHCRAFT_TARGET=dev
MIRTHCRAFT_PASSWORD_FILE=/absolute/path/to/OpenIntegration/secrets/admin_password
```

Relative example from MirthCraft root (shell only):

```bash
export MIRTHCRAFT_PASSWORD_FILE="$(pwd)/../OpenIntegration/secrets/admin_password"
mirthcraft info --json
python scripts/smoke_oielab.py
```

## Alternatives

| Method | OK? | Notes |
| --- | --- | --- |
| `MIRTHCRAFT_PASSWORD_FILE` | Yes | Best for local labs |
| `export MIRTHCRAFT_PASSWORD="$(cat …)"` in shell | Yes | Not in `.env` |
| `MIRTHCRAFT_PASSWORD=$(cat …)` inside `.env` | **No** | Literal `$(cat …)` is sent as password |
| Falling back to `MIRTHCRAFT_PASSWORD` on `PROD` | **No** | Blocked; use `MIRTHCRAFT_PROD_PASSWORD` / file |

## Smoke scripts

| Lab | Password file env | Default auto-path |
| --- | --- | --- |
| oielab (`dev`) | `MIRTHCRAFT_PASSWORD_FILE` | `../OpenIntegration/secrets/admin_password` |
| mirthoss | `MIRTHCRAFT_MIRTH_PASSWORD_FILE` | `labs/mirthoss/secrets/admin_password` |
| bridgelink | `MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE` | `labs/bridgelink/secrets/admin_password` |

Each smoke exits `0` with `SKIP` if the lab is down (CI stays offline-friendly).

---
Updated: 2026-12-11T13:40:00Z  
AI: Composer (Cursor)  
Change: Documented mirthoss/bridgelink scoped password files (MC-156).

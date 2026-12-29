# Lab: OpenIntegration / oielab

Sibling project (local operators): `../OpenIntegration` relative to the MirthCraft repo root.  
Compose project name: `oielab`  
Engine: Open Integration Engine **4.7.0**

## Purpose

Primary **DEV** target for MirthCraft live smoke tests. Not packaged inside MirthCraft.

## Ports (host loopback only)

| Port | Use |
| --- | --- |
| `18443` | HTTPS Admin / REST API / Web Admin |
| `16661–16665` | HL7 MLLP test listeners (loopback; container `6661–6665`) |
| `6671–6680` | Extra MLLP/test listeners (all interfaces → container `6671–6680`; host + OpenHands via host-gateway). Avoids mirthoss `6660–6670` and bridgelink `6681–6690`. |
| `18101–18105` | HTTP test listeners |

Web Admin: `https://localhost:18443/oie-webadmin/` (self-signed)

## Start / stop (from OpenIntegration)

```bash
cd ../OpenIntegration
make status
make up
# password file: secrets/admin_password (gitignored)
make send-hl7   # optional smoke into sample ADT channel
make down
```

## Wire MirthCraft

See also [PASSWORD_WIRING.md](PASSWORD_WIRING.md).

`pydantic-settings` does **not** expand shell substitutions in `.env`. Prefer a password file:

```bash
# MirthCraft/.env
MIRTHCRAFT_TARGET=dev
MIRTHCRAFT_PASSWORD_FILE=/absolute/path/to/OpenIntegration/secrets/admin_password
```

Or export in the shell (substitution works here):

```bash
export MIRTHCRAFT_PASSWORD_FILE="$(pwd)/../OpenIntegration/secrets/admin_password"
# or: export MIRTHCRAFT_PASSWORD="$(cat ../OpenIntegration/secrets/admin_password)"
mirthcraft info --json
```

## Sample channel

OpenIntegration ships `samples/channels/oielab-hl7-adt-mllp.xml` (synthetic lab channel). Prefer copying anonymized exports into `tests/fixtures/` for CI (backlog `MC-010`).

MirthCraft `run_test_scenario` defaults to MLLP `127.0.0.1:16661` (host mapping for container port `6661`).

## Postgres / db-mcp

Message-store SQL stays out of process. Live wiring + skip-friendly smoke: [DB_MCP.md](DB_MCP.md) (`make smoke-oielab-db`).

## Safety

- Do not run `make reset` unless Gus explicitly asks.
- Do not touch unrelated containers/networks listed in OpenIntegration SPEC.
- No real PHI.

---
Updated: 2026-12-11T13:40:00Z  
AI: Composer (Cursor)  
Change: Note bridgelink MLLP range 6681-6690 in port avoidance.

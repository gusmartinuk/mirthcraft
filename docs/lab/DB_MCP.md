# Live `db-mcp` wiring (oielab Postgres)

MirthCraft never opens a DB session. Operators (or a separate Postgres MCP) query oielab’s message store read-only; MirthCraft consumes offline dumps via `mirthcraft map-channel-ids`. Contract: [db-mcp.md](../db-mcp.md).

## Lab topology

| Piece | Value |
| --- | --- |
| Compose project | sibling `../OpenIntegration` (`oielab`) |
| DB container | `oielab-db` (`postgres:16`) |
| Database | `mirthdb` |
| App user | `oie` (engine JDBC; **lab only**) |
| Host debug port | `127.0.0.1:15432` (optional; compose mapping often commented out) |

Prefer **`docker exec`** for smoke — no host port publish required.

## Smoke (skip-friendly)

From MirthCraft:

```bash
make smoke-oielab-db
# or: .venv/bin/python scripts/smoke_oielab_db.py --strict
```

What it does:

1. Confirms `oielab-db` is running.
2. `COPY (SELECT channel_id, local_channel_id FROM d_channels …)` via `psql` in the container.
3. Feeds the CSV into `load_channel_id_map` / `resolve_local_channel_id` (same path as `mirthcraft map-channel-ids`).

Exits `0` with `SKIP:` when Docker/lab is down (CI-safe). Use `--strict` for live gates.

## Optional host port for IDE `db-mcp`

In OpenIntegration `docker-compose.yml`, uncomment the Postgres ports mapping, then:

```bash
cd ../OpenIntegration && docker compose up -d oielab-db
# connect: host=127.0.0.1 port=15432 db=mirthdb user=oie password=$(cat secrets/db_password)
```

### Cursor / Antigravity Postgres MCP (example)

Use a **read-only** role in shared/prod labs. For local oielab only, operators may temporarily use `oie` while validating wiring — never commit passwords.

```json
{
  "mcpServers": {
    "oielab-db": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-postgres", "postgresql://oie@127.0.0.1:15432/mirthdb"],
      "env": {
        "PGPASSWORD": "set-from-OpenIntegration-secrets-db_password"
      }
    }
  }
}
```

Exact package/args depend on the MCP host you choose; keep the server **out of process** from MirthCraft.

## Recommended lab RO role (shared machines)

```sql
-- run once as a superuser inside oielab-db
CREATE ROLE mirth_ro LOGIN PASSWORD 'lab-only-change-me';
GRANT CONNECT ON DATABASE mirthdb TO mirth_ro;
GRANT USAGE ON SCHEMA public TO mirth_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO mirth_ro;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO mirth_ro;
```

Point `db-mcp` at `mirth_ro`, not the engine owner.

## Agent loop

1. MirthCraft API → channel UUID / errors.
2. `db-mcp` or `make smoke-oielab-db` → `d_channels` map.
3. `mirthcraft map-channel-ids d_channels.csv --channel-id <uuid>`.
4. SQL against `d_m{N}` / `d_mm{N}` only; avoid dumping `d_mc{N}` payloads into chat.

## Safety

- Do not expose `15432` beyond loopback.
- Do not commit `secrets/db_password` or live CSV dumps with PHI.
- Destructive oielab resets still require Gus (`make reset`).

---
Updated: 2026-12-05T17:43:00Z  
AI: Composer (Cursor)  
Change: Live oielab db-mcp wiring + smoke (MC-078).

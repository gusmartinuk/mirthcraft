# Out-of-process `db-mcp` companion

MirthCraft MCP stays focused on Mirth/OIE **API + workspace authoring**. Database performance and message-store forensics run through a **separate read-only** Postgres MCP (`db-mcp`), never inside the MirthCraft process.

## Why separate

- Zero-trust: MirthCraft profile locks (`DEV`/`TEST`/`PROD`) must not gain ad-hoc SQL.
- Least privilege: DB credentials stay with a read-only role; no DDL/DML from agents.
- PHI: message content in `d_mc*` / content tables is highly sensitive — redaction and row limits belong at the DB MCP policy layer.

## Contract (v1)

| Concern | Requirement |
| --- | --- |
| Process | Separate MCP server (e.g. Postgres MCP) pointed at the engine DB |
| Privileges | `SELECT` only; prefer a dedicated `mirth_ro` role |
| Scope | Mirth/OIE message store + indexes; no writes to `channel` / config tables |
| PHI | Prefer metadata columns; never dump full raw HL7 into agent context without redaction |
| MirthCraft link | Agents use MirthCraft for channel UUID / topology; use `db-mcp` for SQL |

### Key tables (OIE / Mirth Postgres)

| Table | Role |
| --- | --- |
| `d_channels` | Maps `channel_id` (UUID varchar) ↔ `local_channel_id` (bigint) |
| `d_m{N}` | Message header/status for local channel `N` |
| `d_mc{N}` | Message content / connector payloads for local channel `N` |
| `d_mm{N}` | Message metadata |
| `d_ms{N}` | Message statistics / attachments (engine-dependent) |
| `channel` | Channel definition XML (prefer MirthCraft API over reading this) |

`{N}` is the numeric `local_channel_id` from `d_channels`.

### Mapping helper (MirthCraft)

Offline helper (no DB session):

```bash
# Dump once from a read-only SQL session (operator / db-mcp):
#   COPY (SELECT channel_id, local_channel_id FROM d_channels) TO STDOUT WITH CSV HEADER;
mirthcraft map-channel-ids path/to/d_channels.csv --channel-id <uuid>
```

Library: `mirthcraft.tools.db_bridge.resolve_local_channel_id`.

## Sample agent workflow

1. **MirthCraft (API):** `list_channels` / `get_channel_stats` / `search_error_messages` to identify a failing `channel_id` and approximate window.
2. **Map id:** Resolve `local_channel_id` via dump file or:
   ```sql
   SELECT local_channel_id FROM d_channels WHERE channel_id = '<uuid>';
   ```
3. **db-mcp (SQL):** Inspect recent errors without pulling full payload first
   (`status` lives on metadata `d_mm{N}`, not the header `d_m{N}`):
   ```sql
   SELECT m.id, m.received_date, m.processed, mm.status, mm.connector_name, mm.error_code
   FROM d_m1 m          -- replace 1 with local_channel_id
   JOIN d_mm1 mm ON mm.message_id = m.id
   WHERE mm.status = 'E'   -- engine status codes: E=ERROR, etc.
   ORDER BY m.id DESC
   LIMIT 20;
   ```
4. **EXPLAIN** (performance):
   ```sql
   EXPLAIN (ANALYZE, BUFFERS)
   SELECT m.id
   FROM d_m1 m
   WHERE m.received_date > now() - interval '1 day';
   ```
5. **Return to MirthCraft:** Use `get_message_trace` for a specific message id when API diagnostics are enough; keep raw SQL content out of commits.

## Non-goals

- Embedding a SQL engine inside MirthCraft
- Dual-writing channel config via SQL
- Shipping production DB passwords in this repo

## Related

- SPEC § Phase 4 / non-goals
- Backlog `MC-040`, `MC-041`, `MC-078`
- Lab: [lab/OIELAB.md](lab/OIELAB.md) · live wiring [lab/DB_MCP.md](lab/DB_MCP.md)
- Smoke: `make smoke-oielab-db` (`scripts/smoke_oielab_db.py`)

---
Updated: 2026-12-05T17:43:00Z  
AI: Composer (Cursor)  
Change: Link live oielab db-mcp wiring (MC-078).

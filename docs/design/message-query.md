# Message query family (MCP)

Source: live Mirth Connect 4.5.2 soak (MirthCraft 0.3.5) measuring natural-language questions such as "last errors", "today's messages", and "how many errors on channel X". Server capability is complete; the MCP surface was incomplete.

## Problem

| Question | Before | Why |
| --- | --- | --- |
| Last error | `search_error_messages(limit=1)` | Works |
| Last 5 errors | Same tool | Works but always `includeContent=true` (tens of KB) |
| Today's errors | Broken | No date filter; returns full ERROR history |
| Today's messages | Impossible | Status hard-coded to ERROR |
| How many errors | Misleading | `get_channel_stats.error` is lifetime counters, not message-table counts |

Mirth already exposes `startDate`/`endDate`, repeatable `status`, `textSearch`, `offset`/`limit`, and `GET .../messages/count`. Unknown query params are **silently ignored** (e.g. `start_date` returns the full set). That is the same silent-failure class as Server Log envelope/`limit`/`level` issues in 0.3.2–0.3.5.

## Decision

Three tools share one filter vocabulary:

1. **`count_messages`**: thin wrap of `/messages/count` (preferred for "how many").
2. **`list_messages`**: browse/filter with `include_content=false` by default; summary fields only unless content is requested.
3. **`get_channel_stats`**: keep lifetime Mirth statistics; document that time-window counts use `count_messages`.

`search_error_messages` remains for compatibility (ERROR + content). New agents should prefer `list_messages(status=["ERROR"], ...)`.

## Shared filter vocabulary

| Input | Mirth mapping | Notes |
| --- | --- | --- |
| `channel_id` | path | Required |
| `status` | repeatable `status` | SENT, ERROR, RECEIVED, FILTERED, QUEUED, TRANSFORMED |
| `since` / `until` | `startDate` / `endDate` | `24h`, `7d`, `today`, `yesterday`, or ISO; rendered as `yyyy-MM-dd'T'HH:mm:ss.SSSZ` with numeric offset (`+0000`), not bare `Z` |
| `text` | `textSearch` | Never audit-logged raw; results still redacted |
| `control_id` | `textSearch` | Convenience alias for control-id style lookups |
| `include_content` | `includeContent` | Default **false** on `list_messages` |
| `limit` / `offset` | `limit` / `offset` | Client caps (default 20, max 100) |

Rules:

- Unknown filter keys raise a structured error (never silently dropped).
- MCP SDK ArgModels use `extra=ignore` by default, so undeclared keys never reach the tool body. MirthCraft installs an **allowlist** on message-query tools (`extra=forbid` ArgModels + `call_tool` pre-check) so any undeclared key returns structured `ok:false` with hints when known (`from_date` → `since`, `till` → `until`, …).
- Invalid dates/statuses raise a structured error.
- Response always includes timezone (`Etc/UTC`) and the exact Mirth query params sent.
- PROD requires `since` for `list_messages` / `count_messages` (unbounded history scans are rejected).
- Fail-closed redaction on any returned content; byte budget aligned with server logs (~256 KiB).
- `window_full` means Mirth returned a full page (more may exist). `truncated` means the client capped `limit` or hit the content byte budget; a last page that exactly fills `limit` is not truncated.

## Trap list (must stay closed)

1. Client builds Mirth params; never forward raw caller keys as query strings.
2. Single-item JSON object vs multi-item list envelopes (reuse list unwrap).
3. Lifetime stats ≠ message `status=ERROR` counts; keep them separate.
4. Server does not hard-cap `limit`; client must.
5. Content is expensive; summary mode is the default.
6. MCP trap aliases must be declared on tool signatures (ArgModel cannot be relied on to surface extras).

## Acceptance (lab)

1. `list_messages(channel, limit=5)` → newest 5, descending, content off, small payload.
2. `list_messages(channel, since="today", status=["ERROR"])` → only today's errors; `matched` accurate.
3. `count_messages(channel, since="today")` matches `/messages/count`.
4. Unknown key → `ok:false` (not full dump).
5. Invalid date → `ok:false`.
6. `limit=1000` → client cap + `truncated:true`.
7. Single- and multi-item envelopes both parse.
8. Synthetic NHS number never appears in output.
9. PROD without `since` → reject.
10. `get_channel_stats` notes lifetime counters.

## Implementation order

| ID | Item |
| --- | --- |
| MC-118 | `search_server_logs`: split `truncated` vs `window_full` (done) |
| MC-119 | `count_messages` (done) |
| MC-120 | `list_messages` summary mode (done) |
| MC-121 | `get_channel_stats` lifetime note (done) |
| MC-122 | content mode + byte budget (done) |
| MC-124 | MCP allowlist for silent-extra ignore (done) |
| MC-125 | `truncated` false positive on exact full page (done) |
| MC-126 | Configurable timezone (todo) |
| MC-127 | Shim rejection must match MCP output_schema (done) |
| MC-128 | Fail-closed for `limit<=0` and `offset<0` (done) |
| MC-129 | Reject `until < since` (done) |
| MC-130 | MCP allowlist on all registered tools (done) |

---
Updated: 2026-12-06T15:05:18Z  
AI: Composer (Cursor)  
Change: Closed MC-128–MC-130 fail-closed package.

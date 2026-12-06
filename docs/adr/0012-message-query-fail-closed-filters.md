# ADR-0012: Fail-closed message query filters

- Status: Accepted
- Date: 2026-12-06

## Context

Mirth Connect / OIE message search silently ignores unknown query parameters. A misspelled date key (for example `start_date` instead of `startDate`) returns the unfiltered set. Combined with natural-language agent tools, that produces false "today's errors" answers. The same silent-failure class already hit Server Log envelope parsing, `limit` vs match window, and `level` filtering (0.3.2–0.3.5).

## Decision

1. MCP tools **`count_messages`** and **`list_messages`** own a shared filter vocabulary and are the only components that map filters to Mirth query params.
2. Unknown filter keys, invalid statuses, unparseable dates, non-positive `limit`, negative `offset`, and inverted `until < since` return structured `ok:false` errors. They must never be forwarded to Mirth (MC-128 / MC-129).
3. Relative ranges (`today`, `24h`, …) resolve in **Etc/UTC** and render to Mirth's strict `yyyy-MM-dd'T'HH:mm:ss.SSSZ` form with a numeric offset.
4. PROD requires an explicit `since` bound for these tools.
5. `include_content` defaults to false; content browsing stays on `get_message_trace` or an explicit content opt-in (MC-122).
6. Lifetime channel statistics remain on `get_channel_stats` and are never presented as time-window message counts.

## Consequences

- Agents get honest empty results and transparent `matched`/`count` fields.
- Slightly more client code than a thin HTTP pass-through; tests must cover silent-ignore traps.
- `search_error_messages` stays as a compatibility shim until callers migrate; it returns the same **dict** shape as `list_messages` so allowlist rejections validate against MCP `output_schema` (MC-127).
- Because MCP Python ArgModels ignore undeclared extras, MirthCraft installs an **allowlist** at the MCP boundary for **every** registered tool (`install_tool_allowlist`: `extra=forbid` + pre-check; MC-124 / MC-130).
- Allowlist rejections use `is_error=true` and schema-safe structured content so real MCP clients do not protocol-fail (MC-127).

---
Updated: 2026-12-06T15:05:18Z  
AI: Composer (Cursor)  
Change: Document MC-128/129 fail-closed filters + MC-130 global tool allowlist.

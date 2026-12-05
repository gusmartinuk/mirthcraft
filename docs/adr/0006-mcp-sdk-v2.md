# ADR-0006: Official MCP Python SDK v2 (`MCPServer`)

- Status: Accepted
- Date: 2026-12-05

## Context

`mcp` 2.x renames FastMCP to `MCPServer` and changes import paths. Pinning `<2` would freeze on a deprecated API for a new public project.

## Decision

Depend on **`mcp>=2.3.0`** and use `from mcp.server.mcpserver import MCPServer`.

## Consequences

- Aligns with current upstream docs and migration guide.
- Agents must not reintroduce `mcp.server.fastmcp.FastMCP` imports.

---
Updated: 2026-12-05T15:46:14Z  
AI: Composer (Cursor)  
Change: Locked MCP SDK v2 decision after install-time breakage on FastMCP import.

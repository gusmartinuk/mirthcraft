# ADR-0001: Python + FastMCP stack over Java

- Status: Accepted
- Date: 2026-12-05

## Context

MirthCraft must expose Mirth/OIE to IDE agents with fast stdio startup, strong XML tooling, and rapid AI-assisted iteration.

## Decision

Implement the MCP server in **Python 3.12+** using the official **mcp** SDK (`MCPServer` in v2; historically FastMCP), `httpx`, `lxml`, and Pydantic v2. Do not build the primary server on Java/Spring. See ADR-0006.

## Consequences

- Millisecond-class IDE cold start vs JVM.
- Rhino JS execution is not in-process; Phase 2 uses tree-sitter/linters instead.
- Team velocity aligns with Cursor / Antigravity / OpenHands Python strengths.

---
Updated: 2026-12-05T15:44:13Z  
AI: Composer (Cursor)  
Change: Recorded stack decision.

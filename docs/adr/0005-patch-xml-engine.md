# ADR-0005: Patch-based XML engine

- Status: Accepted
- Date: 2026-12-05

## Context

Mirth/OIE channel XML is XStream-serialized and brittle. LLM-generated full XML is a common failure mode.

## Decision

Always **decompile** to editable JS/JSON while preserving `.mirth_base.xml`. **Compile** by patching nodes in that base document. Round-trip without edits must preserve the stored base.

## Consequences

- Phase 1 ships decompile/pull only; compile is Phase 2 (`MC-020`).
- Fixtures must be realistic channel XML; never invent class graphs.

---
Updated: 2026-12-05T15:44:13Z  
AI: Composer (Cursor)  
Change: Locked patch-based XML strategy.

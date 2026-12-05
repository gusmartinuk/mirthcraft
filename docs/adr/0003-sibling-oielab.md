# ADR-0003: Sibling oielab integration (no submodule)

- Status: Accepted
- Date: 2026-12-05

## Context

A working OIE 4.7.0 Docker lab already exists at `../OpenIntegration` (compose project `oielab`). A second open-source Mirth Connect lab is planned later.

## Decision

Integrate labs via **documented sibling paths + environment configuration** only. No git submodule and no mandatory shared Compose network. Default DEV profile points at `https://127.0.0.1:18443`.

## Consequences

- MirthCraft stays publishable without vendoring engine sources.
- Operators must start oielab separately.
- Future Mirth OSS lab adds another profile (`mirth_oss`) the same way.

---
Updated: 2026-12-05T15:44:13Z  
AI: Composer (Cursor)  
Change: Documented sibling-lab integration model.

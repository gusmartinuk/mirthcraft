# ADR-0009: Open-source Mirth Connect lab pin

- Status: Accepted
- Date: 2026-12-05

## Context

ADR-0007 reserved a second lab (`mirth_oss`) separate from sibling oielab. Operators need a concrete Compose pin that does not clash with oielab ports and stays outside the MirthCraft git tree as a **sibling-style** lab (env URL + password file; no submodule).

## Decision

1. **Image:** `nextgenhealthcare/connect:4.5.2` (official Mirth Connect / NextGen Connect OSS image).
2. **Compose project:** `mirthoss`, scaffold under `labs/mirthoss/` in this repo (operator may copy beside MirthCraft; not vendored as a git submodule).
3. **Ports (loopback only):**
   - HTTPS Admin/API: host `127.0.0.1:19443` → container `8443`
   - Sample MLLP (optional channel later): host `127.0.0.1:17661` → container `6661`
4. **Database:** Embedded Derby for the lab (simplicity). Postgres can be added later without changing MirthCraft.
5. **MirthCraft profile:** `mirth_oss` in `config/environments.yaml` may be `enabled: true` once the Compose stack is the standard second lab; credentials stay in `MIRTHCRAFT_MIRTH_PASSWORD_FILE` (never default `MIRTHCRAFT_PASSWORD`). Default interactive DEV target remains oielab (`dev`).
6. **Dual-lab tests:** Smoke / pytest hooks **skip** when the lab is down (same pattern as `smoke_oielab.py`).

## Consequences

- oielab (`18443`, `16661+`) and mirthoss (`19443`, `17661`) can coexist on one host.
- Enabling `mirth_oss` is an operator step after first successful login; document password file under `labs/mirthoss/secrets/` (gitignored locally when copied).
- Version bumps require a new ADR or an amendment stamp on this file.

---
Updated: 2026-12-05T16:42:16Z  
AI: Composer (Cursor)  
Change: Locked Mirth OSS lab image 4.5.2 and loopback ports.

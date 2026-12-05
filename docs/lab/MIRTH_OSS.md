# Lab: Open-source Mirth Connect (planned)

Status: **Not provisioned yet** (backlog `MC-051`).  
Profile key reserved: `mirth_oss` in `config/environments.yaml` (`enabled: false`).

## Intent

Provide a second DEV/TEST target using a **standard open-source Mirth Connect** Docker install sourced from upstream/GitHub — **separate from oielab**. When the project is more mature, automated tests run against **both** labs.

Locked by ADR-0007 (Gus + Composer, 2026-12-05).

## Constraints (pre-decided)

- Bind to `127.0.0.1` only; avoid port clashes with oielab (`18443`, `16661+`) and existing host services.
- Separate Compose project name (suggested: `mirthoss`).
- Synthetic data only; Apache-compatible documentation.
- Same MirthCraft integration style as oielab: env URL + password file, no submodule.
- Dual-target CI/smoke once both labs exist.

## Open questions (resolve in a future ADR when provisioning)

- Exact upstream image/distribution and version pin
- Host HTTPS / MLLP port selection
- Whether to share Postgres or use embedded DB for the lab

Do not enable `mirth_oss` in YAML until the lab exists and an ADR records the version pin.

---
Updated: 2026-12-05T16:05:00Z  
AI: Composer (Cursor)  
Change: Documented dual-lab direction (oielab + Mirth OSS) per Gus.

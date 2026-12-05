# Project status snapshot

Captured: 2026-12-05T21:45:00Z · AI: Composer (Cursor)

## Code / backlog

- **`v0.3.1`** live on GitHub + PyPI (**OPS-011** done).
- `MC-100`–`MC-106` closed (`document_channel` + README GIF via `make record-demo`).
- Phase 7 drafts ready (`docs/outreach/*`).
- **Human soak (now):** Gus is using MirthCraft day-to-day against **OIE 4.7.0 (oielab)** and will also exercise **Mirth Connect** (local `mirth_oss` and/or an existing server). Live product feedback before outreach publish.
- **Deferred:** **OPS-012** YouTube/LinkedIn video (OBS tooling friction; scripts and `make seed-demo` ready). **OPS-013** / **OPS-014** wait on that recording + Gus publish.

## Verified locally (2026-12-05)

- oielab up; `make seed-demo`; Cursor MCP with demo workspace env.
- Live pull → edit `preprocessor.js` → validate → diff → push (`override` when revision gate fires) → deploy.
- MLLP `make send-hl7` → `MSA|AA`.
- Additional ad-hoc scenarios exercised successfully by Gus.

## Links

- Release: https://github.com/gusmartinuk/mirthcraft/releases/tag/v0.3.1
- PyPI: https://pypi.org/project/mirthcraft/0.3.1/
- Demo GIF: [assets/mirthcraft-demo.gif](assets/mirthcraft-demo.gif)
- OIE lab: [lab/OIELAB.md](lab/OIELAB.md)
- Mirth OSS lab: [lab/MIRTH_OSS.md](lab/MIRTH_OSS.md)
- Dual MCP: [lab/DUAL_LAB_MCP.md](lab/DUAL_LAB_MCP.md)
- Launch plan: [outreach/LAUNCH_PLAN.md](outreach/LAUNCH_PLAN.md)
- YouTube script: [outreach/youtube-script.md](outreach/youtube-script.md)

## Next

1. **Soak:** keep using oielab + add Mirth Connect (`mirth_oss` and/or existing `:8443` via `mirthcraft init`).
2. **OPS-012** later: OBS split-screen when ready (`make seed-demo`, silent action list in chat / script).
3. **OPS-013** / **OPS-014**: publish case study + LinkedIn after video.
4. Optional: patch PyPI for `document_channel`; optional **OPS-010** GHCR.

---
Updated: 2026-12-05T21:45:00Z  
AI: Composer (Cursor)  
Change: Record human soak pause; defer OPS-012; note Mirth Connect usage path.

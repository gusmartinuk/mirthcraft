# ADR-0011: Writing Style Without Em Dashes

- Status: Accepted
- Date: 2026-12-05

## Context

MirthCraft is used as a public, sector-facing showcase (GitHub, PyPI, personal site, LinkedIn, YouTube). Generated text across the repository had accumulated about 290 em dash characters (Unicode U+2014) in documentation, CLI output, docstrings, fixtures, and release notes. Heavy em dash use reads as machine-written prose and weakens the professional tone the project owner wants for public material.

## Decision

1. **No em dash characters (U+2014)** in any committed file or user-facing output. This covers:
   - Markdown documentation, ADRs, reviews, release notes, CHANGELOG, BACKLOG, README (also the PyPI long description).
   - Python source, docstrings, comments, CLI output, MCP tool and prompt text.
   - Fixtures, config files, scripts, agent rule files.
   - Outreach material derived from the project (personal site, LinkedIn posts, YouTube scripts and descriptions).
2. **Replacement guidance:**
   - Headings and title/subtitle pairs: use a colon (`Phase 6: Zero-Friction Onboarding`).
   - Term and definition items: use a colon (`` `deploy.js`: channel deploy script ``).
   - Joining two independent clauses: use a semicolon or start a new sentence.
   - Asides and appositives: use commas or parentheses.
   - CHANGELOG entry headings: `### <UTC timestamp> · <Actor>`; version headings: `## [x.y.z] - YYYY-MM-DD`.
3. **En dash (U+2013)** remains allowed only for numeric and ID ranges (for example `MC-090` to `MC-095` written with an en dash). Plain hyphens are always fine.
4. **Enforcement:** `tests/test_style_no_em_dash.py` scans tracked text locations and fails with `path:line` for any U+2014. The rule is also listed in `AGENTS.md`, `.cursor/rules/mirthcraft.mdc`, `docs/CONTRIBUTING.md`, and `docs/agents/CURSOR.md` so every agent sees it before writing.

## Consequences

- One-time cleanup touched 56 files (`MC-104`); behavior is unchanged except cosmetic CLI strings (for example `mirthcraft doctor: OK`, `mirthcraft demo: offline walkthrough`).
- Already-published artifacts (GitHub Release notes for v0.1.0 to v0.3.0 and the PyPI 0.3.0 page) still contain em dashes until the next release (`v0.3.1`, `OPS-011`) refreshes the PyPI README; old GitHub Release notes can be edited by the owner if desired.
- Agents must self-check new text; the guard test catches regressions in CI.

---
Updated: 2026-12-05T19:01:52Z  
AI: Antigravity  
Change: Created ADR-0011 banning em dashes in committed text and user-facing output.

# Public GitHub publish checklist

Use this before the first public push of `mirthcraft` (or before flipping a private repo public). Agents **stop and ask Gus** before `git push` to a public remote.

**Status (2026-12-05):** First public push completed → https://github.com/gusmartinuk/mirthcraft

## 1. Legal / license

- [ ] `LICENSE` is Apache-2.0 and matches `pyproject.toml`
- [ ] `NOTICE` present if required attributions exist
- [ ] No third-party source copied without license compatibility notes

## 2. Secrets & PHI

- [ ] `.env` is gitignored and **not** in history (`git log --all -- .env`)
- [ ] No password files under the tree (`secrets/`, `*.pem`, admin passwords)
- [ ] Fixtures are synthetic only (`tests/fixtures/`); no real patient HL7
- [ ] Audit / workspace runtime dirs empty or gitignored (`audit/`, `workspace/`)
- [ ] Docs use placeholder hosts (`mirth.example.invalid`, `127.0.0.1`) — no customer URLs

## 3. Hygiene scan (run locally)

```bash
# Tracked secrets / private paths
git ls-files | rg -n '(\.env$|secrets/|password|id_rsa|\.pem$)' || true

# Absolute personal paths in committed docs/code (should be relative)
rg -n '/home/[^/]+/' --glob '!**/.venv/**' README.md docs src tests config scripts AGENTS.md || true

# PHI-ish tokens in fixtures (spot-check)
rg -n 'SSN|social.security|MRN|patient.*Doe' tests/fixtures || true
```

## 4. Product docs

- [ ] README status matches reality (phases done)
- [ ] `docs/SPEC.md`, `docs/BACKLOG.md`, `docs/CHANGELOG.md` stamped and English-only
- [ ] Lab docs do not hardcode machine-specific absolute paths (use `../OpenIntegration`)
- [ ] `.env.example` has empty/placeholder secrets only

## 5. Quality gates

```bash
source .venv/bin/activate
ruff check src tests scripts
mypy
pytest
```

- [ ] CI workflow (`.github/workflows/ci.yml`) green on a dry-run branch if remote exists
- [ ] `tests/test_policy_gate.py` proves PROD omits write tools

## 6. Packaging

- [ ] `docker compose build` succeeds
- [ ] Image does not bake `.env` or password files (`.dockerignore` covers `.venv`, `.env`, `audit/`, `workspace/`)
- [ ] Default Compose service remains stdio-safe; HTTP profile binds loopback only

## 7. Remote / GitHub

- [ ] Remote URL is the intended org/user (`gusmartinuk/mirthcraft`)
- [ ] Default branch `main`
- [ ] Topics / description set (MCP, Mirth, HL7, healthcare) — optional
- [ ] Gus explicitly authorizes the first public `git push`

## 8. After publish

- [ ] Tag `v0.1.0` only when ready for a named release (optional)
- [ ] Confirm GitHub secret scanning / Dependabot as desired
- [ ] Update README badge links if CI is public

---
Updated: 2026-12-05T16:42:16Z  
AI: Composer (Cursor)  
Change: MC-052 public publish checklist.

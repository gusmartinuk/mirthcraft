# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`** — live at https://pypi.org/project/mirthcraft/  
Current target: **`0.2.0`** (Trusted Publishing via `publish.yml` + env `pypi`; workflow runs ruff/mypy/pytest + tag/version match). Live PyPI may still show `0.1.2` until the `v0.2.0` Release is cut.

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

Trusted Publisher is already linked. Next release:

```bash
# After Antigravity + Gus approval:
git tag -a v0.2.0 -m "MirthCraft v0.2.0"
git push origin v0.2.0
gh release create v0.2.0 --title "v0.2.0" --notes-file docs/releases/v0.2.0.md
# or: gh workflow run publish.yml --ref v0.2.0
```

Trusted Publisher (done): owner `gusmartinuk`, repo `mirthcraft`, workflow `publish.yml`, environment `pypi`.

## Manual path (API token)

```bash
python -m pip install -U build twine
python -m build
TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-… twine upload dist/*
```

Never commit the token. Prefer Trusted Publishing.

## Install

```bash
pip install mirthcraft==0.2.0
mirthcraft --version
python -m mirthcraft info
```

IDE MCP wiring (Cursor / Antigravity): [MCP.md](MCP.md). Release notes: [releases/v0.2.0.md](releases/v0.2.0.md).

---
Updated: 2026-12-05T17:45:00Z  
AI: Composer (Cursor)  
Change: Point docs at v0.2.0 (pre-tag).

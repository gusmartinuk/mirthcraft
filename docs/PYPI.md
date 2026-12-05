# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`** — live at https://pypi.org/project/mirthcraft/  
Current target: **`0.1.2`** (Trusted Publishing via `publish.yml` + env `pypi`; workflow now runs ruff/mypy/pytest + tag/version match).

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

Trusted Publisher is already linked. Later releases:

```bash
# Tag + GitHub Release (preferred) or:
gh workflow run publish.yml --ref v0.1.2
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
pip install mirthcraft==0.1.2
mirthcraft --version
python -m mirthcraft info
```

IDE MCP wiring (Cursor / Antigravity): [MCP.md](MCP.md).

---
Updated: 2026-12-05T17:39:30Z  
AI: Composer (Cursor)  
Change: Module entry + MCP.md link (MC-075).

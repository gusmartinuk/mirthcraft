# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`** — live at https://pypi.org/project/mirthcraft/  
Current public: **`0.3.0`** on PyPI. In-tree target for **OPS-011:** **`0.3.1`** (Trusted Publishing via `publish.yml` + env `pypi`).

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

Trusted Publisher is linked. Example release cut (done for `v0.3.0`):

```bash
git tag -a v0.3.0 -m "MirthCraft v0.3.0"
git push origin v0.3.0
gh release create v0.3.0 --title "v0.3.0" --notes-file docs/releases/v0.3.0.md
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
pip install mirthcraft==0.3.1
# or: uvx mirthcraft --version
mirthcraft --version
python -m mirthcraft info
```

IDE MCP wiring (Cursor / Antigravity): [MCP.md](MCP.md) · [QUICKSTART.md](QUICKSTART.md). Release notes: [releases/v0.3.1.md](releases/v0.3.1.md) (after OPS-011).

---
Updated: 2026-12-05T18:55:00Z  
AI: Composer (Cursor)  
Change: Prep docs for 0.3.1 / OPS-011.

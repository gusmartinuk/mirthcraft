# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`**, live at https://pypi.org/project/mirthcraft/  
Current release: **`0.3.11`** on PyPI (Trusted Publishing via `publish.yml` + env `pypi`).

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

Trusted Publisher is linked. Example release cut (done for `v0.3.11`):

```bash
git tag -a v0.3.11 -m "MirthCraft v0.3.11"
git push origin v0.3.11
gh release create v0.3.11 --title "v0.3.11" --notes-file docs/releases/v0.3.11.md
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
pip install mirthcraft==0.3.11
# or: uvx mirthcraft --version
mirthcraft --version
python -m mirthcraft info
```

IDE MCP wiring (Cursor / Antigravity): [MCP.md](MCP.md) · [QUICKSTART.md](QUICKSTART.md). Release notes: [releases/v0.3.11.md](releases/v0.3.11.md).

---
Updated: 2026-12-06T15:18:33Z  
AI: Composer (Cursor)  
Change: OPS-024: mirthcraft==0.3.11 cut (publish pending verification).

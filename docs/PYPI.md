# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`**, live at https://pypi.org/project/mirthcraft/  
Current release: **`0.3.9`** on PyPI (Trusted Publishing via `publish.yml` + env `pypi`).

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

Trusted Publisher is linked. Example release cut (done for `v0.3.9`):

```bash
git tag -a v0.3.9 -m "MirthCraft v0.3.9"
git push origin v0.3.9
gh release create v0.3.9 --title "v0.3.9" --notes-file docs/releases/v0.3.9.md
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
pip install mirthcraft==0.3.9
# or: uvx mirthcraft --version
mirthcraft --version
python -m mirthcraft info
```

IDE MCP wiring (Cursor / Antigravity): [MCP.md](MCP.md) · [QUICKSTART.md](QUICKSTART.md). Release notes: [releases/v0.3.9.md](releases/v0.3.9.md).

---
Updated: 2026-12-06T14:48:58Z  
AI: Composer (Cursor)  
Change: OPS-022: mirthcraft==0.3.9 publish path.

# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`**, live at https://pypi.org/project/mirthcraft/  
Current release: **`0.7.1`** on PyPI (Trusted Publishing via `publish.yml` + env `pypi`).

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

Trusted Publisher is linked. Example release cut (done for `v0.7.1`):

```bash
git tag -a v0.7.1 -m "MirthCraft v0.7.1"
git push origin v0.7.1
gh release create v0.7.1 --title "MirthCraft v0.7.1" --notes "See docs/CHANGELOG.md."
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
pip install mirthcraft==0.7.1
# or: uvx mirthcraft --version
mirthcraft --version
python -m mirthcraft info
```

Reference Book: https://gusmartinuk.github.io/mirthcraft/ · IDE MCP wiring: [MCP.md](MCP.md) · [QUICKSTART.md](QUICKSTART.md) · Changelog: [CHANGELOG.md](CHANGELOG.md).

---
Updated: 2026-12-29T14:19:29Z  
AI: Antigravity  
Change: Updated PyPI doc and install pins to mirthcraft==0.7.1.

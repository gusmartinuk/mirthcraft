# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`** — live at https://pypi.org/project/mirthcraft/  
Published version: **`0.1.1`** (2026-12-05; Trusted Publishing via `publish.yml` + env `pypi`).

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

Trusted Publisher is already linked. Later releases:

```bash
# Tag + GitHub Release (preferred) or:
gh workflow run publish.yml --ref vX.Y.Z
```

Initial one-time setup (done): pending publisher for owner `gusmartinuk`, repo `mirthcraft`, workflow `publish.yml`, environment `pypi`.

## Manual path (API token)

```bash
python -m pip install -U build twine
python -m build
TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-… twine upload dist/*
```

Never commit the token. Prefer Trusted Publishing.

## Install

```bash
pip install mirthcraft==0.1.1
mirthcraft --version
mirthcraft info
```

---
Updated: 2026-12-05T17:06:53Z  
AI: Composer (Cursor)  
Change: Record successful PyPI publish of 0.1.1.

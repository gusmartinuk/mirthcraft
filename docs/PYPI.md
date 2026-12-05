# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`** (available on PyPI as of 2026-12-05).  
Target version: **`0.1.1`** (matches `pyproject.toml`).

GitHub environment **`pypi`** already exists. Publish workflows for `v0.1.0` failed until a Trusted Publisher is linked.

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

One-time PyPI setup (**requires your PyPI login** — agents cannot complete this without credentials):

1. Sign in at https://pypi.org/account/login/
2. Open https://pypi.org/manage/account/publishing/ → **Add a new pending publisher**:
   - PyPI Project Name: `mirthcraft`
   - Owner: `gusmartinuk`
   - Repository: `mirthcraft`
   - Workflow name: `publish.yml`
   - Environment name: `pypi`
3. After saving, publish/republish the GitHub Release or dispatch:

```bash
gh workflow run publish.yml --ref v0.1.1
# or: create/publish release tag v0.1.1
```

## Manual path (API token)

```bash
python -m pip install -U build twine
python -m build
TWINE_USERNAME=__token__ TWINE_PASSWORD=pypi-… twine upload dist/*
```

Never commit the token. Prefer Trusted Publishing.

## Install once published

```bash
pip install mirthcraft==0.1.1
```

Until then:

```bash
pip install "git+https://github.com/gusmartinuk/mirthcraft.git@v0.1.1"
```

---
Updated: 2026-12-05T16:57:35Z  
AI: Composer (Cursor)  
Change: Point docs at v0.1.1; clarify human PyPI login gate.

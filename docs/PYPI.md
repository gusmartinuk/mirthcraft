# Publishing `mirthcraft` to PyPI

Package name: **`mirthcraft`** (available on PyPI as of 2026-12-05).  
Version: **`0.1.0`** (matches `pyproject.toml`).

## Automated path (Trusted Publishing)

Workflow: [`.github/workflows/publish.yml`](../.github/workflows/publish.yml) runs on GitHub Release `published` (OIDC, no long-lived token in the repo).

One-time PyPI setup (human or agent with PyPI login):

1. Create account at https://pypi.org (if needed).
2. Create project **mirthcraft** → Publishing → **Add a new pending publisher**:
   - Owner: `gusmartinuk`
   - Repository: `mirthcraft`
   - Workflow: `publish.yml`
   - Environment: `pypi`
3. In GitHub: Settings → Environments → create **`pypi`** (no secrets required for OIDC).
4. Publish/republish the GitHub Release `v0.1.0` (or run workflow_dispatch after the pending publisher exists).

```bash
gh release edit v0.1.0 --draft=false   # if needed
gh workflow run publish.yml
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
pip install mirthcraft==0.1.0
```

Until then:

```bash
pip install "git+https://github.com/gusmartinuk/mirthcraft.git@v0.1.0"
```

---
Updated: 2026-12-05T16:56:00Z  
AI: Composer (Cursor)  
Change: Document PyPI Trusted Publishing for v0.1.0.

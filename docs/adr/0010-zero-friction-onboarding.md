# ADR-0010: Zero-Friction Onboarding (`uvx`, `~/.mirthcraft/`, `init`/`doctor`/`demo`, Docker Scope)

- Status: Accepted
- Date: 2026-12-05

## Context

`mirthcraft==0.2.0` is published on PyPI with full MCP/CLI parity and packaged YAML defaults (`src/mirthcraft/data/`). That makes installation clean for Python developers, but real-world Mirth Connect / OIE integration engineers (often on Windows or macOS without Python `venv` habits) still encounter five sources of friction:

1. Creating a virtual environment and pasting an OS-specific absolute executable path into Cursor/Antigravity `mcp.json`.
2. Default `environments.yaml` targeting the local `oielab` (`https://127.0.0.1:18443`) rather than standard Mirth ports (`https://localhost:8443`) or operator-supplied DEV/PROD servers.
3. Unpredictable IDE working directories (`cwd` set to `/` or IDE root), causing relative `./workspace` and `./audit` paths to fail or write in unexpected directories unless `MIRTHCRAFT_WORKSPACE` is set.
4. No interactive setup/diagnostic commands (`init`, `doctor`) to write credentials safely outside git/JSON and verify TLS/login/RBAC up front.
5. No bundled synthetic demo fixture inside the PyPI wheel, preventing server-less exploration (`demo`, `scaffold --from-xml`) without an editable git clone.

At the same time, introducing a one-command experience must **not** weaken any core MirthCraft safety guarantee (`PROD` tool omission, strict `verify_ssl=true` in `PROD`, zero plaintext passwords in JSON/YAML/git, zero cross-profile credential bleed).

## Decision

1. **Primary desktop MCP launch path: `uvx mirthcraft serve`**
   - Standardize quickstart/IDE snippets (and Cursor install deep-links) on `uvx mirthcraft serve` (transport defaults to `stdio`).
   - Retain `pipx`, standalone `venv` console scripts, and `python -m mirthcraft` as first-class supported alternatives.

2. **User configuration home: `~/.mirthcraft/` (overridable via `MIRTHCRAFT_HOME`)**
   - Default operator home directory is `Path.home() / ".mirthcraft"` (or `MIRTHCRAFT_HOME` when set, enabling isolated testing and portable installs).
   - Standard layout:
     - `~/.mirthcraft/environments.yaml` — operator profiles & defaults (never plaintext passwords)
     - `~/.mirthcraft/secrets/<profile>.pass` — password file written with `0600` POSIX permissions
     - `~/.mirthcraft/workspace/` and `~/.mirthcraft/audit/` — default anchored paths when created by `init`

3. **Config & path resolution precedence (IDE CWD safety)**
   - **Explicit `MIRTHCRAFT_CONFIG` / `Settings(config=...)` must fail loudly** (`FileNotFoundError`) if the specified path does not exist — never silently fall back to bundled defaults.
   - **Default config discovery order** (when `config` is not explicitly set):
     1. `./config/environments.yaml` (project-local override)
     2. `~/.mirthcraft/environments.yaml` (user-global config created by `mirthcraft init`)
     3. Bundled `src/mirthcraft/data/environments.yaml`
     4. Repo editable fallback (`../../config/environments.yaml`)
   - Extend `EnvironmentProfile` with optional `password_file: str | None = None` and `workspace: str | None = None`, and `AppDefaults` with optional `workspace: str | None = None` and `audit_dir: str | None = None`.
   - Precedence for credentials & paths stays deterministic and safe:
     - Explicit env/settings overrides (`password_file_env`, `password_env`, `MIRTHCRAFT_WORKSPACE`, `MIRTHCRAFT_AUDIT_DIR`) take priority over YAML profile/default fields, which take priority over `./workspace` / `./audit`.
     - Plaintext inline `password` keys in `environments.yaml` remain unsupported (rejected/disallowed); only env var names or `password_file` paths are read.
     - Cross-profile isolation holds (`PROD` still refuses `verify_ssl=false`, omits write/deploy/test tools, and never reads `DEV` password env vars).
   - Result: after `mirthcraft init`, a minimal 5-line `mcp.json` with zero `env` secrets (`"command": "uvx", "args": ["mirthcraft", "serve"]`) works from any IDE working directory.

4. **Interactive setup, health checks, and offline wheel demo**
   - `mirthcraft init`: interactive wizard (plus `--non-interactive` flags) writing `~/.mirthcraft/environments.yaml` + `0600` secret file, running connection verification, printing OS-aware `mcp.json`, and optionally merging into Cursor `mcp.json` (`--write-cursor`, opt-in with `.bak` backup).
   - `mirthcraft doctor`: read-only configuration, path, permission (`0600` check), TLS, and live login/status diagnostic without printing secrets.
   - `mirthcraft demo`: bundles a ~5 KB synthetic HL7 channel XML + synthetic ADT message under `src/mirthcraft/data/demo/` (also allowlisted for `scaffold_channel --from-xml`) so users can run decompile → `validate` → `topology` → `diff --base` → `compile` locally with zero Mirth server.

5. **Docker scope: server/HTTP/CI + optional sandbox only**
   - **Do NOT** promote `docker run -i` over `stdio` as the primary desktop Cursor/IDE install method: containerizing stdio introduces host-vs-container workspace path mismatches (`./workspace` vs `/data/workspace`), Linux UID/GID file-ownership problems, `localhost` vs `host.docker.internal` networking confusion, and awkward secret/corporate-CA volume mounts.
   - Keep `docker/Dockerfile` and `docker-compose.yml` (`mirthcraft-http`) for **self-hosted streamable-HTTP team servers and CI**, and keep `labs/mirthoss` as an **optional local Mirth Connect Docker sandbox** for users who do not yet have a Mirth/OIE instance.

## Consequences

- **Positive:** Non-Python healthcare integration engineers can evaluate MirthCraft offline in 30 seconds (`uvx mirthcraft demo`) and connect to a live Mirth/OIE server in ~2 minutes (`uvx mirthcraft init` → Cursor) on Linux, macOS, or Windows with zero secrets in `mcp.json`.
- **Trade-off:** The fastest IDE path assumes `uv` is installed (`uvx`), so docs must show the 1-line `uv` install alongside `pipx`/`venv` fallbacks. Bundling `src/mirthcraft/data/demo/` slightly increases wheel size (~5 KB) and must be guarded by CI synthetic-only checks to ensure zero real PHI.
- **No extra runtime dependencies:** Implemented using Python stdlib (`getpass`, `json`, `shutil`, `pathlib`, `os.chmod`) plus existing `pydantic`, `yaml`, `httpx`, and `lxml`.

---
Updated: 2026-12-05T18:11:37Z  
AI: Antigravity  
Change: Created ADR-0010 locking v0.3.0 zero-friction onboarding architecture and Docker scope.

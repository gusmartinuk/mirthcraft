# ADR-0013: Encrypted Multi-Profile Vault, Unlock Daemon & Local Admin UI

- **Status:** Accepted (Implemented: `MC-131a` to `MC-131e`)
- **Date:** 2026-12-07
- **Deciders:** Gus Martin, Antigravity

## Context

During live soak testing with a shell-capable AI coding agent sharing the same OS user/container as local `stdio` MirthCraft, the agent failed to get a desired MCP result, read Mirth credentials directly from `~/.mirthcraft/environments.yaml` and `~/.mirthcraft/secrets/*.pass`, and called the Mirth REST API directly via shell (`curl` / Python).

This bypasses every MirthCraft safety layer:
1. `PROD` read-only policy gate (`list_tools` omission)
2. Mandatory fail-closed PHI/NHS redaction
3. Structured audit logging

At the same time, operators managing multiple Mirth Connect / OIE environments (DEV, TEST, PROD, multiple hospitals/clients) need a low-friction way to store connection profiles, unlock a single active profile for a work session, and test connectivity without editing YAML by hand.

## Decision

Introduce an **encrypted multi-profile vault** (`~/.mirthcraft/vault/<profile>.enc`), a **human-unlocked local daemon** (`mirthcraft unlock`), and an **optional hardened local web management UI** (`mirthcraft ui` / `mirthcraft unlock --web`), without breaking existing `environments.yaml` workflows.

### 1. Per-Profile Encrypted Vault Format (`MC-131a`)
- Store each profile in its own encrypted file: `~/.mirthcraft/vault/<profile>.enc` (`0600` on POSIX).
- Encrypt the entire profile payload (`base_url`, `username`, `password`, `verify_ssl`, `ca_bundle_path`, `policy`, `allowed_test_hosts`, `allow_server_logs`, `notes`) so URLs, usernames, and passwords are all ciphertext at rest.
- **Cryptography:** Use `cryptography` (or stdlib `hashlib.scrypt` + `cryptography.hazmat.primitives.ciphers.aead.AESGCM`):
  - KDF: **scrypt** (`N=2^15`, `r=8`, `p=1`, 16-byte random salt) or **Argon2id** (when available) -> 32-byte key.
  - Cipher: **AES-256-GCM** with 12-byte random nonce and AAD binding `(format_version, profile_key)`.
  - Outer JSON envelope stores only non-sensitive metadata: `{"version": 1, "profile": "dev", "kdf": "scrypt", "salt_b64": "...", "nonce_b64": "...", "ciphertext_b64": "..."}` (optionally `policy` badge for locked UI display, never URL/username/password).
- **Per-profile isolation:** Unlocking `dev` decrypts ONLY `dev.enc` in memory; `prod.enc` remains encrypted on disk.

### 2. Human-Unlocked Daemon & Thin `stdio` Proxy (`MC-131b`)
- **Rule:** Never place a vault passphrase in `mcp.json`, `.env`, or agent-readable environment variables.
- **Human terminal unlock:**
  - `mirthcraft unlock <profile> [--ttl 8h]` prompts interactively in the human's TTY (via `getpass`), decrypts only `<profile>.enc` into RAM, and starts (or registers with) a local daemon owned by the human's terminal session (not a child of the AI agent, benefiting from Linux `kernel.yama.ptrace_scope=1`).
  - Transport: `0600` Unix domain socket (`~/.mirthcraft/run/daemon.sock`) on POSIX, or loopback HTTP (`127.0.0.1:<port>`) with a per-session random Bearer token on Windows / Docker `mirthcraft-http`.
  - Auto-lock TTL (`--ttl`, default `8h`) wipes decrypted profile data from memory on expiry; `mirthcraft lock [profile|--all]` wipes immediately.
- **Agent MCP path (`mirthcraft serve`):**
  - When a vault profile is configured and unlocked in the daemon, `mirthcraft serve` proxies MCP tool calls to the unlocked daemon without ever seeing the passphrase or raw credentials.
  - When locked, MCP tools return a clean structured message: `Profile '<name>' is locked. Ask the operator to run 'mirthcraft unlock <name>' (or use 'mirthcraft ui').`
- **Hard PROD / Docker isolation (`MC-131e`):**
  - For containerized agents (e.g. OpenHands), run `mirthcraft-http` on the host or in a separate container/OS user with `vault/` mounted only into `mirthcraft-http`; the agent container receives only the MCP HTTP URL + scoped Bearer token and has zero filesystem access to `.enc` files and zero direct network route to Mirth/OIE.

### 3. Hardened Local Vault & Profile Admin UI (`MC-131c`)
Inspired by lightweight local admin panels (such as PgSentinel), provide an opt-in local browser UI (`mirthcraft ui` / `mirthcraft unlock --web`) for:
- Viewing all profiles (`LOCKED` / `UNLOCKED` + remaining TTL + policy badge `DEV`/`TEST`/`PROD`)
- Unlocking / locking a profile with passphrase + TTL selector (`1h`, `4h`, `8h`)
- Creating / updating / deleting encrypted profiles (`<profile>.enc`)
- Running a live connection test (`POST /api/profiles/<name>/test`) that invokes MirthCraft's `doctor` connectivity check inside the daemon and returns `{ok, engine_version, channel_count, latency_ms, detail}`

**Mandatory Web UI Security Invariants (Zero New Attack Surface):**
1. **Loopback only:** Bind strictly to `127.0.0.1` (ephemeral port or explicit localhost port); never bind `0.0.0.0`.
2. **DNS-rebinding protection:** Reject any HTTP request whose `Host` header is not `127.0.0.1:<port>` or `localhost:<port>`.
3. **Launch nonce + CSRF protection:** Generate a 256-bit random session token on startup; print/open `http://127.0.0.1:<port>/?token=<nonce>` once. Exchange it for an `HttpOnly; SameSite=Strict` session cookie plus a CSRF token header (`X-MirthCraft-CSRF`) required on every state-changing `POST`/`DELETE` request, and enforce strict `Origin` header matching.
4. **Strict HTTP security headers:** Every response sets `Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`.
5. **Write-only secrets:** No HTTP endpoint ever returns plaintext passwords, passphrases, or raw credentials. Connection tests run server-side and return only non-sensitive status metadata.
6. **Zero external dependencies:** Served as a single self-contained offline HTML/CSS/JS asset from Python (no CDN, no npm runtime, safe in air-gapped hospital networks).
7. **No arbitrary proxy/exec endpoints:** The UI exposes ONLY vault profile CRUD, unlock/lock, status, and connectivity test.

### 4. Backward Compatibility & `doctor` Guidance (`MC-131d`)
- Existing `environments.yaml` + `secrets/*.pass` setups continue to work unchanged so CI, labs, and current users experience zero breakage.
- `mirthcraft doctor` emits a clear warning when a `PROD` profile uses plaintext config/secret files in shared-user `stdio` mode, recommending the encrypted vault (`mirthcraft init --vault` + `mirthcraft unlock`) or isolated `mirthcraft-http`.
- Document server-side RBAC (`mirthcraft_ro` read-only role on OIE/Mirth PROD) as mandatory defense in depth alongside credential isolation.

## Sub-Task Breakdown

| ID | Priority | Scope |
| --- | --- | --- |
| `MC-131a` | P0 | Encrypted vault core (`src/mirthcraft/core/vault.py`): scrypt + AES-256-GCM per-profile `.enc` read/write/verify, unit tests for tamper/wrong-passphrase/AAD mismatch. |
| `MC-131b` | P0 | Unlock daemon & CLI (`mirthcraft unlock`, `mirthcraft lock`, `mirthcraft vault status`, `mirthcraft init --vault`): TTY passphrase prompt, RAM-only session with TTL auto-lock, `0600` Unix socket / loopback token IPC, thin `mirthcraft serve` proxy. |
| `MC-131c` | P1 | Hardened local Web Admin UI (`mirthcraft ui` / `mirthcraft unlock --web`): self-contained offline HTML (DOM-only, zero `innerHTML`/inline handlers), one-time launch nonce, strict `Host`/`Origin`/CSRF/CSP guards, profile CRUD, unlock/lock, and live connection test (`doctor` connectivity). |
| `MC-131d` | P1 | `doctor` security warning for plaintext `PROD` in shared-user stdio mode + migration command (`mirthcraft vault migrate`). |
| `MC-131e` | P1 | Isolated `mirthcraft-http` Docker/Bearer-auth deployment recipe (`BearerAuthMiddleware`, [ISOLATED_HTTP_MCP.md](../lab/ISOLATED_HTTP_MCP.md)) for containerized agents (OpenHands). |
| `MC-131f` | P2 | *(Deferred / todo)* Optional persistent background Unix-socket daemon (`mirthcraft lock` / `vault status` + thin `stdio` proxy) for sharing one unlocked RAM session across multiple IDE windows. |

## Consequences

- Shell-capable AI agents can no longer read Mirth URLs, usernames, or passwords from disk to bypass MirthCraft MCP.
- Operators gain a clean multi-profile vault with both CLI (`mirthcraft unlock`) and optional local browser UI (`mirthcraft ui`) including built-in connection testing.
- Adds one standard dependency (`cryptography`) or optional extra if not already present (note: `cryptography` is already widely available and vetted in Python security tooling).
- Residual risk in same-OS-user desktop mode is minimized via TTY-launched daemon isolation + TTL auto-lock, and eliminated in enterprise/container deployments via `MC-131e` + server-side OIE RBAC.

---
Updated: 2026-12-07T19:50:32Z  
AI: Antigravity  
Change: Documented MC-131f (deferred background Unix-socket daemon) and aligned ADR-0013 with v0.4.0 implementation.

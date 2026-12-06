# Lab: Open-source Mirth Connect

Status: **Provisioned locally** (backlog `MC-051`, ADR-0009).  
Profile key: `mirth_oss` in `config/environments.yaml` (`enabled: true`; loopback lab).

## Intent

Second DEV/TEST target using **standard open-source Mirth Connect**, separate from sibling oielab, so MirthCraft can smoke and (later) dual-lab test against both engines.

## Pin (ADR-0009)

| Item | Value |
| --- | --- |
| Image | `nextgenhealthcare/connect:4.5.2` |
| Compose project | `mirthoss` |
| Scaffold path | [`labs/mirthoss/`](../../labs/mirthoss/) |
| HTTPS (host) | `https://127.0.0.1:19443` → container `8443` (MirthCraft / browser) |
| HTTPS (Java Admin) | `https://127.0.0.1:8443` → container `8443` (JNLP defaults here; also mapped) |
| MLLP sample (host) | `127.0.0.1:17661` → container `6661` |
| MLLP test range (host) | `6660–6670` → container `6660–6670` (all interfaces; for host + OpenHands via host-gateway) |
| DB | Embedded Derby (lab default) |

HTTPS stays loopback-only. MLLP `6660–6670` is published on all interfaces so sibling containers can reach the host gateway. Avoids oielab HTTPS/`16661+` and oielab extra MLLP `6671–6680`.

## Start / stop

```bash
cd labs/mirthoss
docker compose up -d
docker compose ps
docker compose down
```

Default first-boot admin password is `admin` (`MIRTH_ADMIN_PASSWORD`). Change it in Administrator, then store the new value in a **gitignored** password file:

```bash
# Example: do not commit this file
printf '%s' 'your-new-password' > /absolute/path/to/mirth_oss_admin_password
```

## Wire MirthCraft

1. Start the lab (`cd labs/mirthoss && docker compose up -d`).
2. Store the admin password in `labs/mirthoss/secrets/admin_password` (gitignored).
3. Point MirthCraft at the lab:

```bash
export MIRTHCRAFT_TARGET=mirth_oss
export MIRTHCRAFT_MIRTH_PASSWORD_FILE="$PWD/labs/mirthoss/secrets/admin_password"
mirthcraft info
python scripts/smoke_mirth_oss.py
```

Default first-boot password is `admin`; change it after first login.

TLS is self-signed; profile uses `verify_ssl: false` for the lab only.

### Java Administrator (Swing)

Do **not** use `javaws` / IcedTea-Web on modern JDKs. It fails Login with a generic "error connecting" while the real cause is `IllegalStateException: zip file closed` in `org.reflections.Reflections` under IcedTea `JNLPClassLoader`. Extension jars are also incomplete unless the full JNLP extension tree is loaded.

Use the filesystem launcher (downloads `client-lib` + all `webstart/extensions/*.jnlp` jars, OpenJFX 21 natives):

```bash
labs/mirthoss/scripts/launch-admin.sh --sync   # first time / after Connect upgrade
labs/mirthoss/scripts/launch-admin.sh          # thereafter
# HiDPI (default scale 2 on 4K). Examples:
MIRTH_UI_SCALE=2 make mirthoss-admin
MIRTH_UI_SCALE=1.5 make mirthoss-admin
```

- Server URL in the Login panel: `https://127.0.0.1:8443` (Compose maps host **8443**).
- Credentials: `admin` / `labs/mirthoss/secrets/admin_password` (default first-boot `admin`).
- After first successful login, complete the **Welcome to Mirth Connect** dialog (user profile / password). Until Finish, the main Admin frame may look idle.
- TLS: keystore must be true self-signed (issuer == subject). Lab uses JCEKS `changeme` / alias `mirthconnect` / SAN `DNS:localhost,IP:127.0.0.1`.
- UI scale: `MIRTH_UI_SCALE` (default `2`) sets `-Dsun.java2d.uiScale` / `-Dglass.gtk.uiScale`.

REST / MirthCraft MCP still use `https://127.0.0.1:19443` (`mirth_oss` profile).

## Dual-lab testing

| Lab | Script | Skip behavior |
| --- | --- | --- |
| oielab | `scripts/smoke_oielab.py` | Exit 0 `SKIP` if unreachable |
| mirthoss | `scripts/smoke_mirth_oss.py` | Exit 0 `SKIP` if unreachable / profile disabled |
| mirthoss seed | `scripts/seed_mirthoss.py` | Idempotent synthetic channel (`mirthoss-sample-adt`) |
| mirthoss MLLP | `scripts/seed_mirthoss_mllp.py` + `e2e_mirthoss_mllp.py` | ADT listener on host `17661` (container `6661`) |
| code templates | `scripts/seed_code_templates.py` + `e2e_code_templates.py` | Synthetic `mirthcraft-sample-helpers` / `mcSampleHelper` |

```bash
make seed-mirthoss
make seed-code-templates
make e2e-mirthoss-mllp   # deploy MLLP channel + send synthetic ADT, expect AA
make e2e-code-templates  # pull → edit → dry-run push on both labs
make smoke-labs
```

CI stays offline-friendly: smokes skip when labs are down. Operators run them locally when both Compose stacks are up.

## Channel authoring notes (4.5.2)

- Bundled `sample_channel.xml` is a **4.5.2-shaped** export (safe to scaffold onto mirthoss). Prefer scaffolding from a **server-pulled** `.mirth_base.xml` when cloning production-like channels.
- Do not push XML whose channel `version` is newer than the server (MirthCraft refuses apply). Rewriting only the root `version` text is not enough if FQCNs are wrong: use `com.mirth.connect.plugins.javascriptstep.JavaScriptStep`, not `com.mirth.connect.model.transformers.JavaScriptStep`.
- Keep **at least one destination**. Administrator Edit selects the first destination row unconditionally; empty `<destinationConnectors/>` breaks Edit. For source-only flows, add an enabled no-op JavaScript Writer (`return;`).
- Prefer **update in place** (same channel id) over `DELETE` then recreate. Same-id recreate can leave Administrator `_getSummary` on a stale revision until a full Admin restart. Use `--override` only after inspecting remote diffs.
- MLLP response: HL7v2 inbound with Auto-generate usually yields AA. For **Raw** (and similar) inbound that returns an empty body, set `responseVariable=Postprocessor` and `return` the ACK string from the postprocessor (response-map key `"Postprocessor"`).

## Constraints

- Bind HTTPS loopback only (`127.0.0.1:19443` / `:8443`). Exception: MLLP test ports `6660–6670` are published on all interfaces so host clients and sibling OpenHands containers can reach the listener via the host gateway.
- Synthetic data only.
- No git submodule; same env-URL integration style as oielab.
- Keep passwords out of git (`labs/mirthoss/secrets/` is ignored).

---
Updated: 2026-12-06T08:50:00Z  
AI: Composer (Cursor)  
Change: Clarified HTTPS loopback vs MLLP all-interfaces exception; Antigravity pre-commit review fixes.

# BridgeLink custom extensions (lab)

Place free/OSS BridgeLink extension `*.zip` files in this directory. The Compose
volume mounts them read-only at `/opt/bridgelink/custom-extensions`; the image
entrypoint installs matching ZIPs before the server starts.

## Included with the OSS image (no ZIP needed)

| Capability | Notes |
| --- | --- |
| Stock connectors / data types | TCP/MLLP, HTTP, File, Database, DICOM, WS, SMTP, JS steps, HL7/JSON/XML/EDI, etc. |
| Lookup Manager | Built into BridgeLink core (MPL-2.0) |
| Version History | Built into BridgeLink core (MPL-2.0) |

## Not vendored here (commercial / licensed separately)

Do **not** commit or download commercial Innovar plugins into this repo:

- ASTM
- OIDC / Cognito SSO
- Advanced Access Control (MFA)
- SIEM Event Logging
- SSL Settings
- AI Assistant

Optional WebAdmin (`docker compose --profile webadmin`) is a separate BSL 1.1
image; see [docs/lab/BRIDGELINK.md](../../../docs/lab/BRIDGELINK.md).

---
Updated: 2026-12-11T13:40:00Z
AI: Composer (Cursor)
Change: Initial free/OSS extension drop folder for bridgelink lab.

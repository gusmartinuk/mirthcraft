# ADR-0015: BridgeLink (Innovar Healthcare) OSS lab pin

- Status: Accepted
- Date: 2026-12-11

## Context

MC-156 asks for a third live engine lab beside sibling oielab (OIE 4.7) and
`labs/mirthoss` (Mirth Connect 4.5.2). BridgeLink is an MPL-2.0 fork of Mirth
Connect 4.5.2 with built-in Lookup Manager and Version History. Operators need a
Compose pin that does not clash with existing HTTPS or MLLP port groups, keeps
commercial plugins out of git, and follows the same env-URL + password-file
integration style as the other labs.

## Decision

1. **Image:** `innovarhealthcare/bridgelink:26.9.0` (official Rocky / Java 21
   image with embedded Derby).
2. **Compose project:** `bridgelink`, scaffold under `labs/bridgelink/` (not a
   git submodule).
3. **Ports:**
   - HTTPS Admin/API: host `127.0.0.1:20443` → container `8443`
   - Sample MLLP: host `127.0.0.1:18661` → container `6661`
   - Open MLLP/test range: host `6681–6690` → container `6681–6690` (all
     interfaces; host + OpenHands via host-gateway)
4. **Database:** Embedded Derby for the lab default.
5. **Extensions:** Mount `labs/bridgelink/custom-extensions/` for free/OSS
   `*.zip` drops. Core connectors + Lookup Manager + Version History ship in the
   image. Commercial Innovar plugins (ASTM, SSO, MFA, SIEM, SSL Settings, AI
   Assistant) are not vendored. Optional WebAdmin is a separate BSL 1.1 Compose
   profile on host `127.0.0.1:20444` and requires explicit `BL_ACCEPT_LICENSE=1`.
6. **MirthCraft profile:** `bridgelink` in `environments.yaml` with scoped
   `MIRTHCRAFT_BRIDGELINK_PASSWORD` / `MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE`.
7. **Dual-lab tests:** `scripts/smoke_bridgelink.py` skips when the lab is down
   (same pattern as `smoke_mirth_oss.py`).

## Consequences

- oielab (`18443`, `16661+`, `6671–6680`), mirthoss (`19443`, `17661`,
  `6660–6670`), and bridgelink (`20443`, `18661`, `6681–6690`) can coexist.
- Host `8443` remains reserved for mirthoss Java Admin; BridgeLink does not
  remap it.
- Version bumps require a new ADR or an amendment stamp on this file.

---
Updated: 2026-12-11T13:40:00Z
AI: Composer (Cursor)
Change: Locked BridgeLink lab image 26.9.0 and non-colliding port groups.

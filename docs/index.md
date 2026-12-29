# MirthCraft Documentation & Reference Book

**MirthCraft** (`v0.7.1`) is a zero-trust, Apache-2.0 open-source **Model Context Protocol (MCP) bridge and Control Center Hub** for **Mirth Connect**, **Eclipse Open Integration Engine (OIE)**, and **BridgeLink**.

It turns AI coding assistants (Cursor, VS Code Copilot, OpenHands, Antigravity, Claude Code) into safe, policy-governed healthcare integration engineers without exposing raw credentials, unredacted PHI, or fragile hand-written XStream XML.

## Documentation Map (Diataxis)

| Section | Purpose | Start Here |
| --- | --- | --- |
| **Getting Started** | Install, unlock the Master Vault, and connect your IDE or OpenHands in under 5 minutes. | [Quickstart](QUICKSTART.md) · [IDE & OpenHands Wiring](MCP.md) |
| **How-To Cookbooks** | Step-by-step recipes for real hospital integration workflows (migration, synthetic replay, impact analysis, Java 17 upgrades). | [Integration Cookbooks](guides/cookbooks.md) · [Cross-Server Migration](lab/CROSS_SERVER_MIGRATION.md) |
| **Reference Book** | Every single one of the **40 MCP tools**, **21 guided workflows**, and **CLI commands** with parameter tables and realistic JSON outputs. | [MCP Tool Reference](reference/index.md) · [21 Guided Workflows](reference/workflows.md) · [CLI Reference](reference/cli.md) |
| **Architecture & Security** | Zero-trust policy gates, `scrypt` + `AES-256-GCM` Master Vault, PHI redaction, and patch-based `.mirth_base.xml` authoring. | [Technical Spec](SPEC.md) · [ADR-0014 Control Center Hub](adr/0014-control-center-hub-and-revision-history.md) |

## Quick Launch

```bash
# Start the local Control Center Web UI + live MCP Gateway (127.0.0.1:8765)
uvx mirthcraft
```

1. Set a single **Master Passphrase** (encrypts `~/.mirthcraft/vault.enc` with `scrypt` + `AES-256-GCM`, `0600`).
2. Add your DEV, TEST, and PROD Mirth/OIE servers (passwords are write-only and never return to the browser).
3. Copy your persistent vault-encrypted **Session Key** (`mc_sess_...`) once into Cursor, VS Code Copilot, or OpenHands.
4. Type `mirthcraft_menu` (or `1B`, `1E`, `1F`, `2A`, `2D`, `4E`) in chat to launch guided workflows.

## For AI Agents & LLMs

Machine-readable indexes of this entire reference book are published at the site root:

- [`llms.txt`](llms.txt): Concise index of all reference pages, 40 MCP tools, and 21 workflow codes.
- [`llms-full.txt`](llms-full.txt): Single concatenated Markdown reference book ready for direct LLM context ingestion.

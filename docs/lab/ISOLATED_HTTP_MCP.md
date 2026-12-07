# Isolated HTTP MCP Deployment (MC-131e / ADR-0013)

When running a **shell-capable AI agent** (such as OpenHands, Cursor with terminal access, or Claude Code) against a sensitive Mirth Connect / OIE environment, sharing the same OS user or container with local `stdio` MirthCraft allows the agent to read plaintext config/secret files and bypass MCP directly to the Mirth REST API.

Use **two layers of isolation**:
1. **Encrypted Vault + Human Unlock (`mirthcraft unlock` / `mirthcraft ui`)** so credentials are ciphertext on disk and decrypted in RAM only by the human operator.
2. **Process / Container + Network Isolation (`mirthcraft-http` + Bearer auth)** so the AI agent container has **zero** access to `.enc` files and **zero** direct network route to Mirth/OIE.

## 1. Host-Side Unlocked HTTP MCP (Fastest Setup for OpenHands)

On the **host** (outside the OpenHands container):

```bash
# 1. Create or migrate an encrypted profile (one time)
mirthcraft ui                    # or: mirthcraft vault migrate --profile dev

# 2. Unlock in RAM and expose Bearer-authenticated Streamable HTTP MCP
mirthcraft unlock dev --transport http --host 127.0.0.1 --port 8080 --path /mcp
```

`mirthcraft unlock` prints a random per-session `Authorization: Bearer <token>` header (or reads `MIRTHCRAFT_MCP_BEARER_TOKEN_FILE`). OpenHands connects only to the MCP HTTP endpoint and never holds Mirth credentials or `.enc` files.

## 2. Dedicated Container + Internal Network (Hard PROD Isolation)

```yaml
services:
  mirthcraft-http:
    image: mirthcraft:latest
    command:
      - mirthcraft
      - serve
      - --transport
      - http
      - --host
      - 0.0.0.0
      - --port
      - "8080"
      - --path
      - /mcp
    environment:
      MIRTHCRAFT_TARGET: prod
      MIRTHCRAFT_PROD_PASSWORD_FILE: /run/secrets/mirth_prod_pass
      MIRTHCRAFT_MCP_BEARER_TOKEN_FILE: /run/secrets/mcp_bearer_token
    volumes:
      - ./secrets/mirth_prod_pass:/run/secrets/mirth_prod_pass:ro
      - ./secrets/mcp_bearer_token:/run/secrets/mcp_bearer_token:ro
    networks:
      - mirth_internal   # reaches Mirth/OIE
      - agent_mcp_only   # reaches AI agent container ONLY via port 8080

networks:
  mirth_internal:
    internal: true
  agent_mcp_only:
```

In this topology:
- The AI agent container joins **only** `agent_mcp_only` (it cannot route packets to Mirth/OIE).
- Only `mirthcraft-http` mounts `/run/secrets/mirth_prod_pass`.
- Every MCP request requires `Authorization: Bearer <token>` (enforced by `BearerAuthMiddleware`, `401` fail-closed).
- Pair with a **read-only RBAC user** (`mirthcraft_ro`) on Mirth/OIE for server-side defense in depth.

---
Updated: 2026-12-07T17:29:45Z  
AI: Antigravity  
Change: Documented isolated HTTP MCP + Bearer auth + Docker network separation (MC-131e / ADR-0013).

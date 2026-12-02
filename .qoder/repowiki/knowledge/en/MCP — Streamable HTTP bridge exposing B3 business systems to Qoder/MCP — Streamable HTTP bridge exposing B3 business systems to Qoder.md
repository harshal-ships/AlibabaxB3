---
kind: external_dependency
name: MCP — Streamable HTTP bridge exposing B3 business systems to Qoder
slug: mcp-streamable-http-bridge-exposing-b3-business-systems-to-qoder
category: external_dependency
scope:
    - '**'
---

### What it is
Model Context Protocol (MCP) is the standard by which Qoder Cloud Agents calls B3's business systems directly. B3 implements it as a Streamable HTTP server.

### Role in this repo

### Durable integration shape
- Exposed via `mcp_servers` with `type: http`; matched by `mcp_server_url`.
- Credentials are stored write-only in Qoder Vaults (`static_bearer`, `mcp_oauth`, `environment_variable`) — Workspace Vault for shared credentials, Identity Vault for per-user credentials.
- Each Business System becomes one MCP server; Qoder calls them directly without going through the Backend Server's custom-tool path.
---
kind: external_dependency
name: Alibaba Cloud Qoder Cloud Agents — managed agent runtime (Forward Mode)
slug: qoder-cloud-agents
category: external_dependency
category_hints:
    - vendor_identity
    - sdk_real_api
    - client_constraint
scope:
    - '**'
source_files:
    - B3Networks Qoder Integration Architecture.html
---

### Identity
Alibaba Cloud's managed agent runtime used by B3Networks to replace its self-hosted Host Agent. Runs in **Forward Mode**: the Backend Server owns sessions and events; Qoder hosts the Agent Loop, Model Catalog (including the Qwen series), Managed Sandbox (Ubuntu 22.04), Files/Memory/Drive, Usage Aggregation, Policies and Vault.

### Role in this repo
The HTML document is the integration spec. The Backend Server on B3Networks' side implements: AgentDuet SDK Adapter, Identity/Session Mapper, Forward Client, Tool Handlers, Token Manager, Admin Module. Channels (Telkomsel virtual numbers, WhatsApp) and AgentDuet remain unchanged.

### Integration points
- Forward API Gateway: `https://api.qoder.com/api/v1/forward` (HTTPS + SSE event stream).
- Realtime API (Beta): WSS `/realtime` for PCM16 16 kHz in / 24 kHz out voice conversations.
- Token Issuance: `openapi.qoder.sh` (`POST /api/v1/serviceToken/exchange`, `POST /identities/{id}/service_account_tokens`).
- MCP Connector: Cloud Agents calls B3 business MCP services directly over Streamable HTTP using credentials from a Vault.

### Stable usage shape
- Authentication uses two short-lived SATs derived from a long-lived SA Key stored in a secrets store: Administrator SAT (admin APIs, ≤12h) and per-Identity SAT (session-scoped, 1s–12h). Dev/staging/prod each get a separate Service Account bound to its own Workspace and Credits quota.
- Message flow: `POST /sessions/{id}/events` with `user.message`, then consume `GET /sessions/{id}/events/stream` with `Last-Event-ID` resume; serial queue per Session, retry 1/2/4s ×3 with `Idempotency-Key`, 4 MB request cap.
- Custom tool callback: session pauses at `requires_action`; Backend Server executes internal API, posts `user.custom_tool_result` keyed by the original tool-call event ID (exactly-once semantics).
- Usage reconciliation ladder: per-request credit increment → session cumulative → hourly Identity/Template aggregates (Beijing-time hours, up to 744h window).

### SDK
Python `qca-sdk` (`from qca import Forward, ServiceAccountCredential`); version pinned in the spec. Verify exact method/params against official docs.
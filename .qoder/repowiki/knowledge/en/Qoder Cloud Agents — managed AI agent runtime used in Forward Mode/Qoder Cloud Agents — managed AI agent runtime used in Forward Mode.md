---
kind: external_dependency
name: Qoder Cloud Agents — managed AI agent runtime used in Forward Mode
slug: qoder-cloud-agents
category: external_dependency
category_hints:
    - vendor_identity
    - sdk_real_api
    - framework_behavior
    - auth_protocol
scope:
    - '**'
---

### What it is
Qoder Cloud Agents (Alibaba Cloud International) is the managed AI agent runtime that B3Networks is migrating to from a self-hosted Host Agent. It exposes a Forward API Gateway at `api.qoder.com/api/v1/forward`, a Realtime API (Beta, WSS), MCP Connector, Vaults, Usage Aggregation, and a Managed Sandbox (Ubuntu 22.04).

### Role in this repo
The Backend Server (`b3-qoder-backend`) is the only B3-side integration point; everything else stays on Qoder's platform. The Forward client lives in `src/b3_backend/forward/` (client.py, sse.py, turn.py, handlers.py, events.py); token issuance/renewal/revoke lives in `src/b3_backend/tokens/manager.py`; admin operations in `src/b3_backend/admin/client.py`.

### Durable integration shape
- **Auth**: three-tier credential model — SA Key (long-lived, secrets store, token issuance only), Administrator SAT (≤12h, templates/identities/usage), Identity SAT (1s–12h, scoped to one Identity). Admin SAT via `POST /api/v1/serviceToken/exchange` on `openapi.qoder.sh`; Identity SAT via `POST /identities/{id}/service_account_tokens`.
- **Message flow**: per turn `POST /sessions/{id}/events` (`user.message`) → `GET .../events/stream` (SSE with `Last-Event-ID` resume). Events include `session.status_running/idle`, `agent.tool_use/result`, `agent.message`, `span.model_request_end` (credits increment), `session.usage` (cumulative). Serial queue per Session (concurrent message → 409), retry 1/2/4s backoff ×3 with `Idempotency-Key`, dedupe by event ID, 4 MB request cap.
- **Tool placement**: built-in (runs in sandbox), MCP over Streamable HTTP (`mcp_servers`, `type: http`) where Cloud Agents calls B3 business services directly with credentials from Vaults (`static_bearer`, `mcp_oauth`, `environment_variable`), and custom tools (`type: custom`) that pause the session at `requires_action` until the Backend Server returns `user.custom_tool_result` keyed by the tool-call event ID.
- **Voice (Beta)**: `POST /realtime/conversations` → WSS `GET /realtime?conversation_id=…`; PCM16 16 kHz in / 24 kHz out, Base64 JSON frames (≤256 KiB), ≤60 min connection; transcripts, background `work.*` events, interrupt/playback receipts.
- **Files**: ≤500 MiB, uploaded via `POST /files`, bound at Template/Identity/Session level, mounted at `/data/workspace/<file-name>`.
- **Usage reconciliation**: hourly Identity/Template aggregates via `GET /usage/identities|templates` (≤744h window, Beijing-time hours) vs B3-side ledger.
- **SDK**: Python `qca-sdk` (`from qca import Forward, ServiceAccountCredential`), version pinned in `uv.lock`.

Verify exact API/params against official docs.
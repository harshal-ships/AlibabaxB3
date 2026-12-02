# REST Admin APIs

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)

## Introduction
This document specifies the administrative REST API surface used by the B3Networks Qoder Integration: the Qoder Cloud Agents **Forward admin APIs** for Template management, Identity administration, and usage analytics. These are Qoder-hosted endpoints — the Backend Server's Admin Module is a client of them, not a provider of a custom `/api/admin/*` surface. All specifications below match the Qoder Cloud Agents API reference (base URL `https://api.qoder.com/api/v1/forward`).

Scope note: Identities here are end-user records (`idn_…`) for Forward usage — not login accounts, IAM users, or RBAC roles. There is no SSO/SAML/OIDC provider integration in this API surface.

## Project Structure
The repository contains a single architectural overview artifact that describes the integration's components and their interactions. The Admin Module consumes the Forward admin APIs with an Administrator SAT issued by the Token Manager.

```mermaid
graph TB
subgraph "Backend Server"
ADM["Admin Module"]
TM["Token Manager"]
end
subgraph "Qoder Cloud Agents"
GW["Forward API Gateway<br/>api.qoder.com/api/v1/forward"]
T["Templates"]
I["Identities"]
U["Usage"]
AUD["Organization Audit Log"]
end
TM --> |"Administrator SAT"| ADM
ADM --> GW
GW --> T
GW --> I
GW --> U
T --> AUD
I --> AUD
```

[No sources needed since this diagram shows conceptual workflow, not actual code structure]

## Core Components
- Template Management: create/update shared assistant baselines (`tmpl_…`) — model, system prompt, tools, MCP servers, skills, files, vaults, environment defaults.
- Identity Administration: create and manage end-user Identities (`idn_…`) keyed by a unique `external_id`; lifecycle supports disable/enable, clear, delete.
- Usage Analytics: hourly Identity/Template aggregates for Credits reconciliation.

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

## Architecture Overview
Administrative requests follow the token chain: SA Key (secrets store) → Administrator SAT (`POST /api/v1/serviceToken/exchange`, scope `qca.access forward.access`, `ttl_seconds` ≤ 43200) → Forward admin endpoints.

```mermaid
sequenceDiagram
participant ADM as "Admin Module"
participant TM as "Token Manager"
participant GW as "Forward API Gateway"
ADM->>TM : "Get Administrator SAT"
TM->>GW : "POST /api/v1/serviceToken/exchange (SA Key)"
GW-->>TM : "SAT (≤12h)"
TM-->>ADM : "SAT (cached)"
ADM->>GW : "POST /templates (Bearer SAT)"
GW-->>ADM : "200 OK {type: template, id: tmpl_…}"
ADM->>GW : "POST /identities (external_id)"
GW-->>ADM : "201 Created {id: idn_…}"
ADM->>GW : "GET /usage/templates?start_at&end_at"
GW-->>ADM : "Hourly aggregates"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

## Detailed Component Analysis

### Authentication and Authorization
- Scheme: `Authorization: Bearer <PAT or SAT>`; the Backend Server uses an Administrator SAT for admin operations.
- `Content-Type: application/json` on all writes.
- `Idempotency-Key` (optional header): reuse the same key when retrying an unsafe request.
- Token lifecycle: SATs are short-lived (≤12 h) and cached in process memory; renew before expiry. SA Key rotation/revocation happens in the Qoder console.
- Audit: administrative operations are captured in the organization Audit Log.

Status codes and error types (Qoder error envelope):

| HTTP | Error type | Typical trigger |
|---|---|---|
| 400 | `invalid_request_error` | Invalid body parameters or unsupported field values |
| 401 | `authentication_error` | PAT/SAT invalid or expired |
| 404 | `not_found_error` | Referenced environment, skill, vault, or file does not exist |
| 409 | `conflict_error` | Duplicate Template name; Identity conflicts with an existing record |
| 429 | — | Rate limited; retry with backoff |
| 5xx | — | Server error; retry with backoff |

Retry convention (architecture guide): retry `429`/`5xx` with 1→2→4 s backoff, max 3 attempts, reusing the same `Idempotency-Key`.

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

### Template Management Endpoints

#### Create Template
- Method: POST
- Path: `/api/v1/forward/templates`
- Auth: Bearer Administrator SAT (or PAT)
- Request Body (key fields):
  - `name`: string, required, 1–256 characters, unique within the tenant
  - `model`: string | object, required — model ID, or `{id, effort?, speed?, context_window?}`
  - `environment_id`: string, required — default Environment for sessions
  - `description`: string, optional, ≤2048 characters
  - `system`: string, optional — system prompt, ≤100,000 characters
  - `max_tool_rounds`: integer | null, optional — max tool-call rounds per Turn
  - `tools`: array, optional, ≤128 items — each selected by `type`: `agent_toolset_20260401`, `browser_toolset_20260714` (Beta, requires `X-Qoder-Beta: browser-use-2026-07-14`), `mcp_toolset`, or `custom`
  - `mcp_servers`: array, optional, ≤20 items — `{type: http, name, url}` (Streamable HTTP)
  - `skills`: array, optional, ≤20 items — `{type: custom|qoder, skill_id, version?, enabled?}`
  - `vaults`: object, optional — keyed by Vault ID, entries `{enabled?}`
  - `files`: object, optional — keyed by File ID; mounted at `/data/workspace/<file-name>` in Sessions
  - `environment_variables`: object | string, optional
  - `metadata`: object, optional
- Custom tools (`type: custom`) require `name`, `description`, and `input_schema` (JSON Schema, `type: object`); they execute in the Backend Server, not the sandbox.
- Tool permission policies: `configs[].permission_policy.type` ∈ `always_allow`, `always_ask`, `always_deny`.
- Success Response: **200 OK** with `{type: "template", id: "tmpl_…", status: "active"|"archived", …}`; the ID is generated by Forward — do not send one.
- Error Responses:
  - 400 `invalid_request_error`: invalid body or unsupported value
  - 404 `not_found_error`: referenced environment/skill/vault/file missing
  - 409 `conflict_error`: Template name already exists
  - 401 `authentication_error`: invalid/expired token

Example Flow
```mermaid
flowchart TD
Start(["POST /templates"]) --> Validate["Validate payload (name, model, environment_id)"]
Validate --> Valid{"Valid?"}
Valid --> |No| Err400["400 invalid_request_error"]
Valid --> |Yes| Refs{"Referenced resources exist?"}
Refs --> |No| Err404["404 not_found_error"]
Refs --> |Yes| Dup{"Name unique?"}
Dup --> |No| Err409["409 conflict_error"]
Dup --> |Yes| Return200["200 OK {id: tmpl_…}"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

#### Update / List / Get Template
- Update: modify the Template via the templates update endpoint (Administrator SAT); changes apply to new Sessions and, where supported, the next turn of existing Sessions.
- List/Get: retrieve Templates and their effective configuration for drift checks.
- A Template plus an Identity Config compiles into each Session's effective configuration.

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

### Identity Administration Endpoints

#### Create Identity
- Method: POST
- Path: `/api/v1/forward/identities`
- Auth: Bearer Administrator SAT (or PAT)
- Request Body:
  - `external_id`: string, required — end-user ID from B3Networks' system; non-empty, unique
  - `name`: string, optional — display name
  - `enabled`: boolean, optional, defaults `true`
  - `auto_memory_store`: boolean | null, optional — auto-create a default Memory Store on Session creation; omitted/null means `true`
  - `metadata`: object, optional — recommended ≤16 keys
- Success Response: **201 Created**
  - `id` (`idn_…`), `external_id`, `name`, `identity_type` (`normal`), `enabled`, `auto_memory_store`, `metadata`, `created_at`, `updated_at` (RFC 3339)
- Error Responses:
  - 400 `invalid_request_error`: invalid body parameters
  - 401 `authentication_error`: invalid/expired token
  - 409 `conflict_error`: conflicts with an existing record (duplicate `external_id`)

Example request:
```bash
curl -s -X POST 'https://api.qoder.com/api/v1/forward/identities' \
  -H "Authorization: Bearer $ADMIN_SAT" \
  -H "Content-Type: application/json" \
  -d '{"external_id": "wa_628123456789", "name": "Customer", "metadata": {"channel": "whatsapp"}}'
```

Notes:
- An Identity is not a Qoder login account or IAM user; B3Networks remains responsible for authenticating the real end user.
- A disabled Identity rejects new session/execution requests with 409 `identity_disabled`; accepted executions run to completion.

#### Identity Lifecycle and Config
- Disable/enable, clear (wipe user data), and delete operations manage the Identity lifecycle; all are audit-logged.
- Identity Config overrides Template settings per user (system prompt, model, tools/toolsets, mcp_servers, skills, files, vaults, environment_variables). Omitted fields keep current values; `null` restores Template inheritance. Applies to new Sessions and the next turn of existing Sessions.
- Per-Identity Vaults and Identity SATs (`POST /identities/{id}/service_account_tokens`) are issued with that Identity's scope, not the Administrator SAT.

```mermaid
sequenceDiagram
participant ADM as "Admin Module"
participant GW as "Forward API Gateway"
ADM->>GW : "POST /identities {external_id}"
GW-->>ADM : "201 Created {id: idn_…}"
Note over ADM,GW : "Duplicate external_id → 409 conflict_error"
ADM->>GW : "Disable identity"
GW-->>ADM : "Disabled"
Note over GW : "New session requests → 409 identity_disabled"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

### Usage Analytics Endpoints

#### List Template Usage
- Method: GET
- Path: `/api/v1/forward/usage/templates`
- Auth: Bearer Administrator SAT
- Query Parameters:
  - `start_at`, `end_at`: required — whole hours, **Beijing time**, window ≤744 hours (31 days)
- Response: hourly aggregates per Template including `active_identities`, `session_count`, `active_seconds`, `credits`.

#### List Identity Usage
- Method: GET
- Path: `/api/v1/forward/usage/identities`
- Same time-window conventions; aggregates per Identity.

Reconciliation ladder (compare against the B3-side ledger storing `external_id`, `identity_id`, `session_id`, `total_credits`):
1. Per-request: sum `span.model_request_end.model_usage.credits`, deduplicated by event ID.
2. Per-session: latest `session.usage.total_credits`.
3. Hourly aggregates from the usage endpoints above.

```mermaid
flowchart TD
Start(["GET /usage/templates"]) --> Window{"Whole hours, Beijing time, ≤744h?"}
Window --> |No| Err400["400 invalid_request_error"]
Window --> |Yes| Agg["Return hourly aggregates"]
Agg --> L1["Compare: span credits (dedup)"]
L1 --> L2["Compare: session.usage"]
L2 --> L3["Compare: B3 ledger"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

## Dependency Analysis
- Token Manager: supplies the Administrator SAT (SA Key exchange) for every admin request.
- Forward admin APIs: templates, identities, usage at `https://api.qoder.com/api/v1/forward`.
- Mapping Store: persists `external_id → identity_id` so a 409 on create resolves to the existing Identity.
- Event stream: usage events feed reconciliation levels 1–2.

```mermaid
graph LR
ADM["Admin Module"] --> TM["Token Manager"]
ADM --> API["Forward admin APIs"]
ADM --> MAP["Mapping Store"]
EVENTS["session.usage / span events"] --> ADM
ADM --> LEDGER["B3 usage ledger"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

## Performance Considerations
- Cache the Administrator SAT and renew before expiry; avoid one exchange per request.
- Reuse `Idempotency-Key` on retried writes; keep retries bounded (1→2→4 s, max 3).
- Batch usage reconciliation hourly; respect the 744 h maximum window.
- Keep Template payloads within limits (128 tools, 20 MCP servers, 20 skills).

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- `401 authentication_error`: SAT expired or wrong scope — re-exchange with `qca.access forward.access`.
- `409 conflict_error` on Template create: name already exists in the tenant; choose a unique name or update the existing Template.
- `409 conflict_error` on Identity create: duplicate `external_id`; look up the existing Identity instead.
- `409 identity_disabled` on session requests: the Identity is disabled; re-enable if intended.
- `404 not_found_error` on Template create: a referenced `environment_id`, skill, vault, or file does not exist.
- Usage query rejected: `start_at`/`end_at` must be whole hours in Beijing time with a window ≤744 h.

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)

## Conclusion
The administrative API surface is the Qoder Forward admin API: Templates (`POST /templates`), end-user Identities (`POST /identities` with unique `external_id`), and hourly usage aggregates (`GET /usage/templates|identities`), all secured by the SA Key → Administrator SAT chain with bounded idempotent retries and organization-level audit logging. The Backend Server's Admin Module consumes these endpoints; it does not expose a separate admin REST service.

[No sources needed since this section summarizes without analyzing specific files]
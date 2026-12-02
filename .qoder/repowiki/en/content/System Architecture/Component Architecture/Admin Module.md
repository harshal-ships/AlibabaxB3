# Admin Module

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
This document describes the Admin Module of the B3Networks Backend Server: the component that performs administrative operations against Qoder Cloud Agents using the Administrator SAT. Its real responsibilities are Template management, Identity administration (end-user identities, not RBAC accounts), and usage analytics/reconciliation through the Forward admin APIs. There is no SSO/SAML/OIDC, user-group RBAC, or custom dashboard service in this architecture — administrative access is governed by the SA Key → Administrator SAT token chain, and administrative operations are captured in Qoder's organization Audit Log.

## Project Structure
The repository currently contains a single architecture document that outlines the integration between B3Networks and Qoder. While no executable code is present, this document synthesizes the Admin Module design grounded in the referenced architecture context and the Qoder Cloud Agents API reference.

```mermaid
graph TB
subgraph "Admin Module (Backend Server)"
A["Template Management"]
B["Identity Administration"]
C["Usage Analytics & Reconciliation"]
end
subgraph "Qoder Cloud Agents"
T["Forward Templates API"]
I["Forward Identities API"]
U["Forward Usage API"]
AL["Organization Audit Log"]
end
TM["Token Manager<br/>Administrator SAT"] --> A
TM --> B
TM --> C
A --> T
B --> I
C --> U
T --> AL
I --> AL
```

[No sources needed since this diagram shows conceptual workflow, not actual code structure]

## Core Components
- Template Management
  - Create and update shared assistant baselines (`tmpl_…`): model, system prompt, tools (up to 128), MCP servers (up to 20), Skills, files, default Environment.
  - A Template plus an Identity Config compiles into each Session's effective configuration.
  - Changes are audited in the organization Audit Log.

- Identity Administration
  - Manage end-user Identities (`idn_…`): create with a unique `external_id` (duplicate returns 409 conflict), disable/enable, clear, delete.
  - Maintain per-Identity Config overrides (system prompt, model, tools/toolsets, mcp_servers, skills, files, vaults, environment_variables); omitted fields keep current values, `null` restores Template inheritance.
  - A disabled Identity rejects new session/execution requests with 409 `identity_disabled`; accepted executions run to completion.

- Usage Analytics & Reconciliation
  - Query hourly aggregates: `GET /api/v1/forward/usage/templates` and `GET /api/v1/forward/usage/identities` with `start_at`/`end_at` (whole hours, Beijing time, window ≤744 h).
  - Returned metrics: `active_identities`, `session_count`, `active_seconds`, `credits`.
  - Run the three-level reconciliation ladder against the B3-side ledger.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Architecture Overview
The Admin Module authenticates every request with an Administrator SAT obtained by the Token Manager from the SA Key (`POST /api/v1/serviceToken/exchange`, scope `qca.access forward.access`, TTL ≤12 h). Administrative requests go to the Forward API at `https://api.qoder.com/api/v1/forward`.

```mermaid
sequenceDiagram
participant ADM as "Admin Module"
participant TM as "Token Manager"
participant GW as "Forward API Gateway"
participant Q as "Qoder Cloud Agents"
ADM->>TM : "Request Administrator SAT"
TM->>GW : "POST serviceToken/exchange (SA Key)"
GW-->>TM : "Administrator SAT"
TM-->>ADM : "Administrator SAT (cached)"
ADM->>GW : "POST /templates (create/update)"
GW->>Q : "Persist Template"
Q-->>ADM : "201 Created (tmpl_…)"
ADM->>GW : "GET /usage/templates?start_at&end_at"
GW-->>ADM : "Hourly aggregates (credits, sessions)"
ADM->>ADM : "Reconcile against B3 ledger"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Detailed Component Analysis

### Template Management
Templates define the shared assistant baseline compiled into every Session.

- Key Operations
  - Create/update Templates via the Forward templates API (Administrator SAT).
  - Configure model, system prompt, custom tools (`type: custom`), built-in toolset (`agent_toolset_20260401`), `mcp_servers` (`type: http`), tool permission policies (`always_allow`/`always_ask`/`always_deny`).
  - Respect limits: up to 128 tools and 20 MCP servers per Template.
  - All changes are captured in the organization Audit Log.

- Example Workflow
  - Define the Template payload (model, prompt, tools, MCP servers)
  - Submit with the Administrator SAT
  - Verify the returned `tmpl_…` and effective config
  - New Sessions pick up the change; existing Sessions apply it on the next turn where supported

```mermaid
flowchart TD
Start(["Template change"]) --> Build["Build payload: model, prompt, tools, mcp_servers"]
Build --> Limits{"Within limits? (128 tools / 20 MCP)"}
Limits --> |No| Reject["Fix payload"]
Reject --> Build
Limits --> |Yes| Submit["POST /templates (Administrator SAT)"]
Submit --> Audit["Organization Audit Log records change"]
Audit --> End(["tmpl_… available for Sessions"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### Identity Administration
Identities represent end users (one per external user), isolating state, files, memory, drive, and usage aggregation.

- Key Operations
  - Create Identity with `external_id` (B3Networks identifier); duplicate `external_id` returns 409 conflict.
  - Disable/enable: a disabled Identity rejects new execution requests (409 `identity_disabled`); in-flight executions complete.
  - Clear (wipe user data) and delete lifecycle operations.
  - Manage Identity Config overrides and per-Identity Vaults (created with that Identity's SAT, not the Administrator SAT).

- Example Workflow
  - First contact from a phone number → create Identity with `external_id`
  - Store the `external_id → identity_id` mapping in the Mapping Store
  - Apply Identity Config overrides as needed
  - Administrative lifecycle actions are audit-logged

```mermaid
sequenceDiagram
participant ADM as "Admin Module"
participant GW as "Forward API Gateway"
participant ID as "Identities"
participant AUD as "Audit Log"
ADM->>GW : "POST /identities (external_id)"
GW->>ID : "Create identity"
ID-->>ADM : "201 Created (idn_…)"
Note over ADM,ID : "Duplicate external_id → 409 conflict"
ADM->>GW : "POST /identities/{id}/disable"
GW->>AUD : "Record lifecycle action"
GW-->>ADM : "Disabled (new requests → 409 identity_disabled)"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### Usage Analytics and Reconciliation
Usage is accounted in Credits at three levels, reconciled against a B3-side ledger storing `external_id`, `identity_id`, `session_id`, `total_credits`.

- Reconciliation ladder
  1. Per-request: sum `span.model_request_end.model_usage.credits` increments, deduplicated by event ID.
  2. Per-session: latest `session.usage.total_credits` snapshot.
  3. Hourly aggregates: `GET /usage/identities|templates` (Beijing-time whole hours, ≤744 h window) returning `active_identities`, `session_count`, `active_seconds`, `credits`.
- Each Service Account has a dedicated Credits pool and per-Account quota; budget exhaustion returns 400 for new executions while running ones complete.

```mermaid
flowchart TD
Start(["Reconciliation run"]) --> L1["Sum span.model_request_end credits (dedup by event id)"]
L1 --> L2["Compare with session.usage.total_credits"]
L2 --> L3["Fetch hourly usage aggregates (≤744h window)"]
L3 --> Ledger["Compare with B3 ledger"]
Ledger --> Match{"Consistent?"}
Match --> |Yes| Done(["Report OK"])
Match --> |No| Investigate["Flag drift for investigation"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

### Administrative Security
- Credential chain: SA Key (secrets store) → Administrator SAT (≤12 h, cached in process memory). The SA Key never leaves the Token Manager.
- Rotation/revocation of the SA Key happens in the Qoder console; Identity SATs are revocable immediately via `auth_token_id`.
- Scope separation: Administrator SAT for templates/identities/usage; Identity SAT for session requests and Identity Vaults.
- All administrative operations (member, identity, model, billing, Service Account Key lifecycle) are captured in the organization Audit Log.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Dependency Analysis
- Token Manager: supplies the Administrator SAT for every admin request.
- Forward admin APIs: templates, identities, usage endpoints at `https://api.qoder.com/api/v1/forward`.
- Mapping Store / B3 ledger: reconciliation compares Qoder aggregates with B3-side records.
- Event stream: per-request and per-session usage events feed ladder levels 1–2.

```mermaid
graph LR
ADM["Admin Module"] --> TM["Token Manager"]
TM --> SAT["Administrator SAT"]
ADM --> API["Forward admin APIs"]
ADM --> LEDGER["B3 usage ledger"]
EVENTS["session.usage / span events"] --> ADM
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Performance Considerations
- Cache the Administrator SAT in process memory and renew before expiry; avoid an exchange per request.
- Batch usage reconciliation hourly; respect the 744 h maximum query window.
- Dedup usage events by event ID before summing to keep reconciliation idempotent.
- Keep Template payloads within limits (128 tools / 20 MCP servers) to avoid rejected submissions.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- `401`/`403` on admin requests: Administrator SAT expired or wrong scope — re-exchange with scope `qca.access forward.access`.
- `409` on Identity creation: duplicate `external_id`; look up the existing Identity instead of creating a new one.
- `409 identity_disabled` on session requests: the Identity is disabled; re-enable it via the admin API if intended.
- Usage query rejected: `start_at`/`end_at` must be whole hours in Beijing time with a window ≤744 h.
- Credit drift: run the reconciliation ladder top-down; check event-ID dedup first, then session snapshots, then hourly aggregates.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks Qoder Integration Architecture.html#L1-L200)

## Conclusion
The Admin Module is a thin, token-secured administrative client over the Qoder Forward admin APIs: it manages Templates and end-user Identities, and reconciles Credits usage through a three-level ladder against the B3 ledger. Its security model is the SA Key → Administrator SAT chain with organization-level audit logging — not a standalone RBAC or dashboard system.

[No sources needed since this section summarizes without analyzing specific files]
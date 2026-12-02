# API Reference

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)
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
10. [Appendices](#appendices)

## Introduction
This document provides a comprehensive API reference for the B3Networks Qoder Integration, covering:
- RESTful APIs for administrative functions (template management, identity administration, usage analytics)
- Qoder Cloud Agents Forward API integration endpoints and authentication
- WebSocket API specifications for real-time voice conversations and event streaming
- AgentDuet SDK integration points (persistent-connection notifications; no webhooks)
- Endpoint specifications with HTTP methods, URL patterns, headers, parameters, and response formats
- Authentication requirements, rate limiting policies, and error codes
- Practical client implementation examples and common integration patterns

The base URL for the Forward API is https://api.qoder.com/api/v1/forward.

## Project Structure
The integration centers around the Forward API surface and a set of core resources: Templates, Identities, Identity Configs, Sessions, Events, Files, and Usage data. The Backend Server orchestrates message flows, compiles effective configurations, and relays events to clients. Realtime voice uses a separate WebSocket path under /realtime.

```mermaid
graph TB
subgraph "Client"
AD["AgentDuet Channel Session"]
end
subgraph "Backend Server"
FS["Forward Client"]
CFG["Config Compiler<br/>Template + Identity Config"]
AUD["Usage & Audit"]
end
subgraph "Forward API"
G["API Gateway<br/>/api/v1/forward"]
R["Realtime<br/>/api/v1/forward/realtime"]
end
subgraph "Cloud Agents"
L["Managed Execution"]
end
AD --> FS
FS --> G
G --> L
FS --> CFG
FS --> AUD
FS --> R
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)
- [B3Networks Qoder Integration Architecture.html:195-201](file://B3Networks%20Qoder%20Integration%20Architecture.html#L195-L201)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

## Core Components
- Template: Baseline assistant configuration (model, tools, MCP servers, skills, files, environment).
- Identity: Long-lived representation of an end user; created from external_id on first contact.
- Identity Config: Per-user overrides for system prompt, model, tools/toolsets, MCP servers, skills, files, vaults, and environment variables.
- Session: One text conversation with a budget and lifecycle; reused across turns until archived.
- Event: Messages, tool calls, status changes; SSE resume cursor via event id.
- File: Documents bound to Template, Identity Config, or Session.
- Usage: Credits and tokens accounting per request, session, identity, template, and account.

Key identifiers:
- tmpl_… Template
- idn_… Identity
- sess_… Session
- conv_… Voice conversation
- evt_… Event
- file_… File

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

## Architecture Overview
The Forward API exposes REST endpoints for resource management and event-driven communication. A typical turn involves:
- Creating or resolving an Identity
- Creating a Session
- Submitting a user.message event
- Streaming agent responses and tool results over SSE
- Accounting usage via span.model_request_end and session.usage

```mermaid
sequenceDiagram
participant AD as "AgentDuet"
participant BE as "Backend Server"
participant GW as "Forward API Gateway"
participant CA as "Cloud Agents"
AD->>BE : Inbound message
BE->>BE : Resolve identity_id (or POST /identities)
BE->>GW : POST /sessions (template_id, identity_id, budget)
GW-->>BE : 201 {id : sess_...}
BE->>GW : POST /sessions/{id}/events (user.message)
GW-->>BE : 200 {data[0].id}
BE->>GW : GET /sessions/{id}/events/stream (Last-Event-ID)
GW-->>BE : SSE frames (status_running, tool_use/result, agent.message, usage)
BE-->>AD : Reply forwarded
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

## Detailed Component Analysis

### Administrative REST APIs

#### Base URL and Conventions
- Base URL: https://api.qoder.com/api/v1/forward
- Write requests accept Idempotency-Key header for safe retries.
- Python SDK: qca-sdk; import Forward from qca; pin version in dependencies.

#### Template Management
- POST /environments
  - Purpose: Create environment referenced by templates via environment_id.
  - Auth: Administrator SAT.
  - Request body: Environment definition (as per platform schema).
  - Response: 201 Created with environment object.
- POST /templates
  - Purpose: Create a new Template baseline.
  - Auth: Administrator SAT.
  - Request body: Template definition including model, tools, MCP servers, skills, files, environment_id.
  - Response: 201 Created with template_id.

#### Identity Administration
- POST /identities
  - Purpose: Create Identity from external_id on first user contact.
  - Auth: Administrator SAT.
  - Request body: external_id, name (optional).
  - Response: 201 Created with idn_…. Duplicate external_id returns 409.
- POST /identities/{identity_id}/templates/{template_id}/config
  - Purpose: Create or update Identity Config override.
  - Auth: Administrator SAT.
  - Request fields: system (append/replace), model, tools, toolsets, mcp_servers, skills, files, vaults, environment_variables, enabled.
  - Behavior: Omitted fields keep current value; null restores inheritance; applies to new sessions and next turn of existing sessions.
  - Response: 200/201 with updated config.
- POST /identities/{identity_id}/service_account_tokens
  - Purpose: Issue Identity Service Account Token (SAT).
  - Auth: Administrator SAT.
  - Response: auth_token_id, service_account_id, credential_id, metadata (optional purpose).
- POST /identities/{id}/disable
  - Purpose: Disable Identity; new execution requests return 409 identity_disabled; accepted executions complete normally.
  - Auth: Administrator SAT.
  - Response: 200 Updated.
- POST /identities/{id}/clear
  - Purpose: Archive Identity Configs, Sessions, Vaults; delete files; Identity remains.
  - Auth: Administrator SAT.
  - Response: 200 Cleared.
- DELETE /identities/{id}
  - Purpose: Delete Identity; historical Sessions, events, audit records remain.
  - Auth: Administrator SAT.
  - Response: 200 Deleted.
- POST /service_account_tokens/{auth_token_id}/revoke
  - Purpose: Revoke Identity SAT immediately.
  - Auth: Administrator SAT.
  - Request body: reason (optional).
  - Response: 200 Revoked.

#### Session Management
- POST /sessions
  - Purpose: Create a new Session from template_id and identity_id.
  - Auth: Administrator SAT or Identity SAT depending on context.
  - Request body: template_id, identity_id, budget (optional), metadata (optional).
  - Response: 201 Created with sess_… and initial status idle.
- POST /sessions/{id}
  - Purpose: Update Session budget, model, metadata.
  - Auth: Administrator SAT or Identity SAT.
  - Request body: budget (optional), model (optional), metadata (optional).
  - Response: 200 Updated.

#### Event Submission and Streaming
- POST /sessions/{id}/events
  - Purpose: Submit user.message, user.custom_tool_result, user.tool_confirmation, user.define_outcome.
  - Auth: Administrator SAT or Identity SAT.
  - Request body: events array; first event type must be user.message for turn start.
  - Response: 200 with data[0].id used as Last-Event-ID for stream resume.
- GET /sessions/{id}/events/stream
  - Purpose: SSE event stream for live observability.
  - Headers: Last-Event-ID (for resume), query param event_deltas[]=agent.message (subscribe to reply deltas).
  - Events include: session.status_running/idle, agent.tool_use/result, agent.mcp_tool_use/result, agent.custom_tool_use, span.model_request_end, agent.message, session.usage.
  - Notes: Each frame carries session_id; server pushes events after Last-Event-ID; missing events can be fetched via event list endpoint.
- GET /sessions/{id}/events
  - Purpose: Event history with pagination up to 100 events per page; filterable by event type and ordered.
  - Auth: Administrator SAT or Identity SAT.
  - Response: Paginated list of events with id, type, session_id, processed_at, and payload.

#### File Upload and Binding
- POST /files
  - Purpose: Upload documents up to 500 MiB; multipart upload.
  - Auth: Administrator SAT or Identity SAT.
  - Response: file_… identifier.
- Binding Levels
  - Template: files map mounted at /data/workspace/<file-name>.
  - Identity Config: identity_config.files with inherited files switchable.
  - Session: resources array with type "file" and file_id, mounted at /data/workspace/<file-name>.

#### Usage Analytics
- GET /usage/templates
  - Purpose: Aggregated usage by Template (active Identities, Session count, active seconds, Credits).
  - Auth: Administrator SAT.
  - Query params: time window up to 744 hours; hourly aggregation after minute 5 of following hour; Beijing time alignment.
  - Response: Hourly aggregates with Credits kept to 2 decimal places.
- GET /usage/identities
  - Purpose: Aggregated usage by Identity (Session count, active seconds, Credits).
  - Auth: Administrator SAT.
  - Query params: identity_ids filter; time window constraints apply.
  - Response: Hourly aggregates.
- GET /identities/stats
  - Purpose: Account-level stats (total Identities, active in last 7 days, Templates, Sessions).
  - Auth: Administrator SAT.
  - Response: Current values.

#### Realtime Voice Conversations (Beta)
- POST /realtime/conversations
  - Purpose: Create a voice conversation linked to identity_id and template_id.
  - Auth: Administrator SAT or Identity SAT.
  - Request body: identity_id, template_id, Idempotency-Key header required; optional config.audio.output.voice selection.
  - Response: 201 Created with conv_… and status ready.
- GET /realtime?conversation_id=conv_…
  - Purpose: Establish WebSocket connection for bidirectional audio and control events.
  - Auth: Authorization: Bearer <Identity SAT>.
  - Connection lifetime: Up to 60 minutes.
  - Events:
    - voice.ready: input_audio and output_audio capabilities.
    - audio.append: PCM16, 16 kHz, mono, Base64-encoded caller speech.
    - transcript.delta/final: role and text for caller speech and assistant replies.
    - work.accepted/running/progress/milestone/completed/failed: background work lifecycle.
    - audio.delta/done: PCM16, 24 kHz, mono, Base64-encoded spoken reply.
    - playback.started/ended/cancelled: playback receipts.
    - interrupt: interruption signal.
    - connection.close: close handshake with request_id; server responds with connection.closed carrying outcome.

#### Administrator SAT Issuance
- POST openapi.qoder.sh/api/v1/serviceToken/exchange
  - Purpose: Exchange credentials for Administrator SAT.
  - Auth: External exchange mechanism.
  - Response: Administrator token for subsequent admin operations.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)
- [B3Networks Qoder Integration Architecture.html:195-201](file://B3Networks%20Qoder%20Integration%20Architecture.html#L195-L201)
- [B3Networks Qoder Integration Architecture.html:195-201](file://B3Networks%20Qoder%20Integration%20Architecture.html#L195-L201)

### Authentication Methods

- Administrator SAT
  - Used for administrative endpoints (templates, identities, usage).
  - Obtained via POST openapi.qoder.sh/api/v1/serviceToken/exchange.
- Identity SAT
  - Used for session and event operations on behalf of an Identity.
  - Issued via POST /identities/{identity_id}/service_account_tokens.
  - Stored and cached per Identity; renewed before expiry.
- Header Requirements
  - Authorization: Bearer <token> for authenticated endpoints.
  - Idempotency-Key: Required for write requests to ensure safe retries.
- Credential Handling
  - SA Key stored in secrets store; Backend Server reloads on rotation.
  - Vault credentials support static_bearer and mcp_oauth types.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

### Error Codes and Retry Policies

- Common Errors
  - 400: Budget exceeded; new execution requests rejected until limit raised.
  - 409: Duplicate external_id on Identity creation; or identity_disabled when executing against disabled Identity.
  - 429: Rate limited; retry with backoff.
  - 5xx: Server errors; retry with backoff.
- Retry Policy
  - 429 and 5xx are retried with exponential backoff: 1, 2, 4 seconds, up to 3 times.
  - Retried write requests reuse the same Idempotency-Key.
- Stream Recovery
  - Use Last-Event-ID to resume SSE; fetch missing events via event list endpoint; process each event ID once.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

### Data Models and Schemas

- Template
  - Fields: model, tools (up to 128), MCP servers (up to 20), skills, files, environment_id.
- Identity
  - Fields: external_id (unique per account), name (optional).
- Identity Config
  - Fields: system (append/replace), model, tools, toolsets, mcp_servers, skills, files, vaults, environment_variables, enabled.
- Session
  - Fields: id (sess_…), template_id, identity_id, budget (adjustable), metadata, status (idle/running/rescheduling/terminated), stop_reason.type (end_turn/requires_action).
- Event
  - Fields: id (evt_…), type, session_id, processed_at, payload specific to event type.
- File
  - Fields: id (file_…), binding scope (Template/Identity/Session), mount path /data/workspace/<file-name>.
- Usage
  - Fields: model_credits, sandbox_runtime_credits, total_credits; aggregated hourly.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

### AgentDuet SDK Integration Points

- Channel Session
  - AgentDuet initiates inbound messages to Backend Server; Backend Server manages Identity and Session lifecycle.
- Custom Tools
  - Executed by Backend Server through AgentDuet SDK; deduplicated by tool call event ID to ensure one business action per call.
- Turn-Resume Signals
  - For requires_action, Backend Server expects user.custom_tool_result or user.tool_confirmation to continue the turn.
- Message Delivery and Call Control
  - AgentDuet session actions (message delivery, session start, call end) are exposed as custom tools executed by Backend Server using AgentDuet API key.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

### Tool Integration Patterns

- Built-in Tools
  - Execute in Qoder sandbox; permission policy: always_allow/always_ask/always_deny.
- MCP Services
  - Declared via mcp_servers with type http; credentials via Vault (static_bearer or mcp_oauth); called directly by Cloud Agents.
- Custom Tools
  - Executed by Backend Server; use AgentDuet SDK for session actions; deduplicated by tool call event ID.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

## Dependency Analysis

```mermaid
graph LR
TPL["Template"] --> IC["Identity Config"]
IC --> EFF["Effective Config"]
EFF --> SES["Session"]
SES --> EVT["Event"]
SES --> USG["Usage"]
F["File"] --> TPL
F --> IC
F --> SES
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

## Performance Considerations
- Request Size: Up to 4 MB per request; larger content should be uploaded via file endpoint and bound to Session.
- Concurrency: Sessions run in parallel; Backend Server maintains a serial queue per Session to enforce message order within a turn.
- First Reply Time: Measured between user.message and first agent.message; varies with model, context length, and tool use.
- Aggregation: Usage is compiled hourly and kept to 2 decimal places; actual consumption depends on model and context.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

## Troubleshooting Guide

- Duplicate external_id
  - Symptom: 409 on Identity creation.
  - Resolution: Ensure unique external_id per account; check existing Identities.
- Disabled Identity
  - Symptom: 409 identity_disabled on execution.
  - Resolution: Enable Identity via POST /identities/{id}/enable; verify SAT validity.
- Budget Exceeded
  - Symptom: 400 on new execution requests.
  - Resolution: Increase Session budget via POST /sessions/{id}; running execution completes normally.
- Stream Disconnections
  - Symptom: Missing events in SSE stream.
  - Resolution: Resume with Last-Event-ID; fetch missing events via GET /sessions/{id}/events; process each event ID once.
- Tool Callback Idempotency
  - Symptom: Duplicate business actions.
  - Resolution: Deduplicate by tool call event ID; ensure backend processes each ID once.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)

## Conclusion
The B3Networks Qoder Integration provides a robust set of REST and WebSocket APIs for managing Templates, Identities, Sessions, and Events, along with real-time voice capabilities and comprehensive usage analytics. Proper authentication via Administrator and Identity SATs, careful handling of Idempotency-Key, and adherence to retry and stream recovery practices ensure reliable integrations. The AgentDuet SDK delivers inbound notifications over its persistent SessionManager connection and supports custom tool execution, while MCP and built-in tools extend agent capabilities.

## Appendices

### Practical Client Implementation Examples

- Template Creation Flow
  - Create environment (POST /environments).
  - Create template (POST /templates) referencing environment_id and defining model/tools/MCP/skills/files.
- Identity Onboarding
  - Create Identity (POST /identities) with external_id.
  - Optionally create Identity Config (POST /identities/{identity_id}/templates/{template_id}/config) to override behavior.
- Session Turn Flow
  - Create Session (POST /sessions) with template_id and identity_id.
  - Submit user.message (POST /sessions/{id}/events).
  - Subscribe to SSE (GET /sessions/{id}/events/stream) with Last-Event-ID and event_deltas[]=agent.message.
  - Handle agent.message, tool_use/result, and session.usage events.
- Realtime Voice Flow
  - Create conversation (POST /realtime/conversations) with identity_id, template_id, and Idempotency-Key.
  - Connect WebSocket (GET /realtime?conversation_id=conv_…) with Authorization: Bearer <Identity SAT>.
  - Send audio.append frames (PCM16, 16 kHz, mono, Base64).
  - Receive transcript.final and audio.delta/done; handle work.* events and playback receipts.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:136-195](file://B3Networks%20Qoder%20Integration%20Architecture.html#L136-L195)
# System Architecture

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

## Introduction
This document describes the architectural design of the B3Networks Qoder Integration system, which bridges telecom communications with Qoder Cloud Agents (AI runtime) in Forward Mode. The Backend Server (integration layer) receives WhatsApp messages and Telco voice calls through the `agentduet==1.1.0b13` Python SDK, forwards user turns to Qoder Cloud Agents Sessions, consumes SSE event streams, executes custom tools against B3 business systems, and delivers replies back to the originating channel. Voice calls additionally relay audio to the Qoder Realtime API (Beta).

**Channel scope**: WhatsApp (`WA`) and Virtual Number / Telco Voice (`TELCO`) are in scope. DDUET / BaChat is out of scope. There is no SMS channel, no HTTP webhooks, and no SIP/CTI integration in the Backend Server — AgentDuet is the telecom layer and the SDK's persistent connection is the only inbound path.

## Project Structure
The repository contains an architecture overview artifact that captures the system's components, boundaries, and flows. The documentation below synthesizes the high-level design from this artifact and presents it in a structured, code-agnostic format suitable for both technical and non-technical readers.

```mermaid
graph TB
subgraph "Channels"
WA["WhatsApp (WA)"]
TELCO["Virtual Number / Telco Voice (TELCO)"]
end
subgraph "AgentDuet (Telecom Layer)"
AD["Numbers · Messaging · Voice · Sessions"]
end
subgraph "Backend Server (Integration Layer)"
SDKA["AgentDuet SDK Adapter<br/>SessionManager · text replies · audio relay"]
MAP["Identity & Session Mapper"]
FC["Forward Client<br/>Sessions · SSE · retry backoff"]
TH["Tool Handlers<br/>Business APIs · session actions"]
TM["Token Manager<br/>Administrator SAT · Identity SAT"]
ADM["Admin Module"]
end
subgraph "Qoder Cloud Agents (AI Runtime)"
FW["Forward API<br/>api.qoder.com"]
RT["Realtime API (Beta)<br/>WSS PCM16"]
AL["Agent Loop · Sandbox · Model Catalog"]
end
WA --> AD
TELCO --> AD
AD --> SDKA
SDKA --> MAP
MAP --> FC
FC --> FW
FW --> AL
AL --> |agent.custom_tool_use| FC
FC --> TH
TH --> FC
FC --> SDKA
SDKA --> AD
SDKA -. audio relay .-> RT
TM --> FW
ADM --> TM
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Core Components
- AgentDuet SDK Adapter: The Backend Server's telecom integration layer. Holds one persistent `SessionManager` connection (`async with SessionManager(config)`); receives `IncomingMessage` via `@sm.on_incoming_message` and `IncomingCallNotification` via `@sm.on_incoming_call`; sends WhatsApp replies with `session.send_message(SendWAMessage(...))`; relays call audio between AgentDuet and the Qoder Realtime API.
- Identity & Session Mapper: Maps external user identifiers (`subscriber_id`, channel addresses) to Qoder `identity_id`, and conversations to Forward `session_id`, maintaining per-user isolation and multi-turn context.
- Forward Client: Creates and owns Qoder Forward Sessions, submits `user.message` / `user.custom_tool_result` events, consumes SSE streams with `Last-Event-ID` recovery, and implements bounded idempotent retries (1→2→4 s, max 3, same `Idempotency-Key`).
- Tool Handlers: Execute custom tools (`type: custom`) against B3 internal APIs (orders, CRM) or AgentDuet session actions; results are posted back as `user.custom_tool_result` keyed by the tool-call event ID.
- Token Manager: Reads the SA Key from a secrets store, exchanges it for an Administrator SAT (`POST /api/v1/serviceToken/exchange`) and per-Identity SATs (`POST /identities/{id}/service_account_tokens`); caches tokens in process memory and renews before expiry (≤12 h).
- Admin Module: Administrative operations against Qoder (templates, identities, usage reconciliation) using the Administrator SAT.

Key responsibilities and relationships are illustrated in the class diagram below.

```mermaid
classDiagram
class AgentDuetSDKAdapter {
+handle_incoming_message(msg)
+handle_incoming_call(noti)
+deliver_text_reply(session, msg)
+relay_call_audio(call, realtime)
}
class IdentitySessionMapper {
+map_user_to_identity(external_id) identity_id
+map_conversation_to_session(conversation) session_id
}
class ForwardClient {
+create_session(template_id, identity_id)
+submit_event(session_id, event)
+consume_sse_stream(session_id)
+retry_backoff(request)
}
class ToolHandlers {
+execute_business_api(tool_call)
+execute_agentduet_session_action(tool_call)
}
class TokenManager {
+get_administrator_sat() Token
+get_identity_sat(identity_id) Token
}
class AdminModule {
+manage_templates()
+manage_identities()
+reconcile_usage()
}
AgentDuetSDKAdapter --> IdentitySessionMapper : "resolves identity/session"
AgentDuetSDKAdapter --> ForwardClient : "user turns and replies"
ForwardClient --> ToolHandlers : "agent.custom_tool_use"
ToolHandlers --> ForwardClient : "user.custom_tool_result"
ForwardClient --> TokenManager : "Identity SAT"
AdminModule --> TokenManager : "Administrator SAT"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Architecture Overview
The system follows these architectural patterns:
- Forward Mode separation: the Backend Server owns Sessions and Events; Qoder hosts the Agent Loop, managed sandbox, and model catalog.
- Event-driven communication via SSE: agent replies and tool calls stream from Qoder to the Forward Client; inbound telecom events arrive over the SDK's persistent connection, not webhooks.
- Token-based authentication: SA Key → Administrator SAT (admin APIs) and Identity SAT (per-user session requests), both short-lived and cached.
- Template-based configuration: a shared Template plus per-Identity Config compile into each Session's effective configuration.

System boundaries:
- Telecom boundary: channels connect to AgentDuet; AgentDuet delivers to the Backend Server exclusively through the `agentduet` SDK.
- Internal boundary: the Backend Server orchestrates identity mapping, event submission, tool execution, and reply delivery.
- AI boundary: Qoder Cloud Agents execute AI workloads; custom tool execution stays in the Backend Server, MCP tools run in Qoder with Vault credentials.

```mermaid
sequenceDiagram
participant CH as "Channel (WA / TELCO)"
participant AD as "AgentDuet"
participant SDKA as "AgentDuet SDK Adapter"
participant MAP as "Identity & Session Mapper"
participant FC as "Forward Client"
participant CA as "Qoder Cloud Agents"
participant TH as "Tool Handlers"
CH->>AD : "Inbound message or call"
AD->>SDKA : "IncomingMessage / IncomingCallNotification"
SDKA->>MAP : "Resolve identity_id, session_id"
MAP-->>SDKA : "identity_id · session_id"
SDKA->>FC : "Prepare user.message"
FC->>CA : "POST user.message (Identity SAT)"
CA-->>FC : "SSE: agent.custom_tool_use"
FC->>TH : "Execute custom tool"
TH-->>FC : "Tool result"
FC->>CA : "POST user.custom_tool_result"
CA-->>FC : "SSE: agent.message"
FC-->>SDKA : "Reply payload"
SDKA->>AD : "send_message(SendWAMessage(...))"
AD->>CH : "Delivered reply"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Detailed Component Analysis

### AgentDuet SDK Adapter
- Purpose: Encapsulates communication with AgentDuet through the `agentduet==1.1.0b13` SDK and bridges it to the Forward Client and Realtime relay.
- Key behaviors:
  - Connects with `SessionManagerConfig.create(api_key=..., connector_uuid=..., call_audio=CallAudioConfig(...))`; `async with` connects, `run_forever()` runs delivery until shutdown (`start()` alone does not connect).
  - Claims inbound calls with `session.process_call(noti)` within the 10-second claim window.
  - Sends replies echoing the inbound `conversation`; checks `SendMessageResult.success` and retries with a stable `client_msg_id`.
  - Relays audio: `call.caller.audio_stream()` → Realtime `audio.append`; Realtime `audio.delta` → `call.send_audio()`; resamples between the Telco rate (8000/16000/24000 Hz) and Realtime's 16 kHz in / 24 kHz out.

```mermaid
flowchart TD
Start(["Inbound notification"]) --> Kind{"Message or call?"}
Kind --> |IncomingMessage| Open["open_session(session_id, subscriber_id)"]
Open --> Resolve["Resolve identity/session via Mapper"]
Resolve --> Submit["Forward Client: user.message"]
Kind --> |IncomingCallNotification| Claim["process_call(noti) within 10 s"]
Claim --> Realtime["Create Realtime conversation, relay audio"]
Submit --> Reply["agent.message → SendWAMessage reply"]
Realtime --> Hangup["CallClosedError / on_hangup → cleanup"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Identity & Session Mapper
- Purpose: Resolves external user identifiers to Qoder Identities and conversations to Forward Sessions, preserving multi-turn context and per-user isolation.
- Key behaviors:
  - Maps `external_id` (channel-level identifier) to `identity_id`; creates the Identity on first contact (duplicate `external_id` returns 409 conflict).
  - Maps each conversation to a `session_id`; a silence window triggers a new Session while the Memory Store preserves cross-session context.
  - Identities isolate state, files, memory, drive, and usage aggregation per end user.

```mermaid
flowchart TD
Enter(["Identity Received"]) --> Resolve["Resolve external_id → identity_id"]
Resolve --> Exists{"Identity exists?"}
Exists --> |Yes| Conv["Resolve conversation → session_id"]
Exists --> |No| Create["Create Identity, then Session"]
Conv --> Active{"Session active?"}
Active --> |Yes| Return(["Return identity_id, session_id"])
Active --> |No| New["Create new Session (Template + Identity Config)"]
Create --> Return
New --> Return
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Forward Client
- Purpose: Owns the Qoder Forward Session lifecycle and event exchange with bounded, idempotent resilience.
- Key behaviors:
  - Submits `user.message` and `user.custom_tool_result` with an Identity SAT; a new message during a processing turn returns 409 until the turn finishes.
  - Retries `429`/`5xx` with 1→2→4 s backoff, max 3 attempts, reusing the same `Idempotency-Key`.
  - Recovers SSE streams with `Last-Event-ID` and the paginated events list; processes each event exactly once by event ID.
  - Routes on `stop_reason.type`: `end_turn` → deliver reply; `requires_action` → execute pending custom tools.

```mermaid
flowchart TD
Start(["Forward Request"]) --> Send["Send to Forward API (Identity SAT)"]
Send --> Resp{"Response OK?"}
Resp --> |429 / 5xx| Retry["Retry 1→2→4 s, same Idempotency-Key"]
Retry --> MaxRetries{"3 retries exceeded?"}
MaxRetries --> |Yes| Fail["Surface error, log for audit"]
MaxRetries --> |No| Send
Resp --> |409 processing| Wait["Wait for turn to finish"]
Wait --> Send
Resp --> |Yes| Return["Consume SSE / return result"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Tool Handlers
- Purpose: Execute custom tools declared in the Template (`type: custom`) inside the Backend Server, giving exactly-once business action semantics.
- Key behaviors:
  - Triggered by `agent.custom_tool_use` events while the session is `idle · requires_action`.
  - Call B3 internal APIs (orders, CRM) or AgentDuet session actions; validate inputs and enforce policies.
  - Post `user.custom_tool_result` keyed by the tool-call event ID to resume the session; emit telemetry and audit logs.

```mermaid
flowchart TD
In(["agent.custom_tool_use"]) --> Validate["Validate Parameters"]
Validate --> Policy{"Policy Allowed?"}
Policy --> |No| Deny["Return denial result"]
Policy --> |Yes| Execute["Execute business API / session action"]
Execute --> Post["POST user.custom_tool_result"]
Post --> Log["Log Telemetry & Audit"]
Log --> Out(["Session resumes"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Token Manager
- Purpose: Manages the SA Key → SAT token chain for secure access to Qoder Cloud Agents.
- Key behaviors:
  - Reads the SA Key from B3Networks' secrets store; exchanges it at `POST /api/v1/serviceToken/exchange` for an Administrator SAT (scope `qca.access forward.access`, TTL ≤12 h).
  - Issues per-Identity SATs at `POST /identities/{id}/service_account_tokens`; caches per Identity and renews before expiry; revocable via `auth_token_id`.
  - Rotation/revocation of the SA Key happens in the Qoder console.

```mermaid
flowchart TD
Req(["Token Request"]) --> Kind{"Admin or Identity?"}
Kind --> |Admin| Exchange["SA Key → serviceToken/exchange"]
Kind --> |Identity| Issue["POST identities/{id}/service_account_tokens"]
Exchange --> Cache["Cache in process memory"]
Issue --> Cache
Cache --> Use["Use in Forward API requests"]
Use --> Expired{"Near expiry?"}
Expired --> |Yes| Renew["Renew before expiry"]
Expired --> |No| Continue["Continue Access"]
Renew --> Cache
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Admin Module
- Purpose: Administrative operations against Qoder Cloud Agents using the Administrator SAT.
- Key behaviors:
  - Manage Templates (model, system prompt, up to 128 tools, up to 20 MCP servers) and Identities (disable/enable, clear, delete).
  - Reconcile usage via hourly Identity/Template aggregates (`GET /usage/identities|templates`, Beijing-time hours, ≤744 h window) against the B3-side ledger.
  - Monitor session health and operational metrics.

```mermaid
flowchart TD
AdminStart(["Admin Action"]) --> Type{"Action Type"}
Type --> |Configure| Templates["Manage Templates / Identity Configs"]
Type --> |Lifecycle| Identities["Manage Identities"]
Type --> |Audit| Usage["Usage reconciliation ladder"]
Templates --> Persist["Persist via Forward admin APIs"]
Identities --> Persist
Usage --> Report["Compare with B3 ledger"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Dependency Analysis
The integration layer depends on:
- AgentDuet (via the `agentduet==1.1.0b13` SDK) for inbound WhatsApp/Telco events, outbound messaging, and call audio.
- Qoder Cloud Agents for AI execution via the Forward API (HTTPS + SSE) and Realtime API (WSS).
- Token Manager for secure authorization on every Qoder hop.
- Admin Module for configuration and usage oversight.

```mermaid
graph LR
CH["Channels (WA / TELCO)"] --> AD["AgentDuet"]
AD --> SDKA["AgentDuet SDK Adapter"]
SDKA --> MAP["Identity & Session Mapper"]
MAP --> FC["Forward Client"]
FC --> CA["Qoder Cloud Agents"]
FC --> TH["Tool Handlers"]
SDKA -. audio .-> RT["Realtime API"]
TM["Token Manager"] --> FC
ADM["Admin Module"] --> TM
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Performance Considerations
- Concurrency: the SDK delivers connector-wide competing-consumer notifications concurrently; scale handler processing while deduplicating on `IncomingMessage.id` / `call_id`.
- Claim latency: claim inbound calls within 10 seconds; do slow work after `process_call`.
- Streaming: consume SSE with cursor-based recovery; apply backpressure on audio relay (`BufferFullError` on `send_audio()`).
- Caching: cache SATs in process memory and session mappings to reduce per-turn latency.
- Timeouts & retries: bounded idempotent retries (1→2→4 s, max 3) protect the Forward API; the SDK link auto-reconnects with 1–8 s full-jitter backoff.
- Observability: instrument all components with metrics, tracing, and structured logging; use the event/audit model as the error record.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Authentication failures: verify SAT scope and expiry; check the SA Key in the secrets store; on the AgentDuet leg check `AGENTDUET_API_KEY` / `AGENTDUET_CONNECTOR_UUID` (`AuthenticationError` / `ChannelNotConfiguredError`).
- SSE disconnections: reconnect with `Last-Event-ID`; recover missing frames via the paginated events list; dedup by event ID.
- Send failures: inspect `SendMessageResult.error_code` (`REMOTE_ERROR`, `SEND_IN_PROGRESS`, `QUOTA_EXCEEDED`, `SERVER_DRAINING`); retry with the same `client_msg_id` where the code calls for it.
- Missed calls: a claim after the 10-second window raises `CallNotFoundError`; the connector's `call_fallback` policy applies. Check adapter load and handler latency.
- Session mismatches: confirm Identity & Session Mapper mappings; a disabled Identity returns 409 `identity_disabled` at the API boundary.
- Configuration drift: use the Admin Module to compare deployed Templates/Identity Configs against desired state.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Conclusion
The B3Networks Qoder Integration system provides a robust, scalable bridge between WhatsApp/Telco communications and AI-powered agents. The Backend Server owns the telecom edge (via the real `agentduet` SDK) and the Qoder Session lifecycle, while Qoder Cloud Agents host the agent loop, sandbox, and models. Clear boundaries, short-lived scoped tokens, idempotent retries, cursor-based stream recovery, and an event-audited error model make the design reliable and observable within its declared scope: WhatsApp and Telco voice only.

[No sources needed since this section summarizes without analyzing specific files]
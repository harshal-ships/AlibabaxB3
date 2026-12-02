# Communication Layer Architecture

<cite>
**Referenced Files in This Document**
- [adapter.py](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [handlers.py](file://b3-qoder-backend/src/b3_backend/forward/handlers.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [test_forward_client.py](file://b3-qoder-backend/tests/unit/test_forward_client.py)
- [test_whatsapp_adapter.py](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py)
- [test_sse_consumer.py](file://b3-qoder-backend/tests/unit/test_sse_consumer.py)
</cite>

## Update Summary
**Changes Made**
- Updated TelecomAdapter section to reflect enhanced retryable error codes including SERVER_DRAINING and REMOTE_ERROR.
- Added documentation for TransportError exception handling in WhatsApp message sending.
- Updated per-conversation lock implementation details to document WeakValueDictionary usage for automatic cleanup.
- Enhanced error containment documentation within handler tasks to show improved isolation patterns.
- Updated troubleshooting guide with new error codes and retry behaviors.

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
This document explains the communication layer that connects WhatsApp channels to AI conversations powered by the Qoder API. It focuses on:
- The TelecomAdapter as the entry point for WhatsApp messages and its integration with AgentDuet SDK session management.
- The ForwardClient for REST calls, SSE streaming, and retry logic against the Qoder API.
- Message routing patterns, error handling, retry strategies with exponential backoff, and connection state management.
- End-to-end message flow diagrams from WhatsApp to Qoder and back, including common scenarios such as tool use confirmations and proactive outreach.

## Project Structure
The communication layer spans two main subsystems:
- Telecom adapter: handles inbound WhatsApp messages via AgentDuet and routes them into AI turns.
- Forward client and consumers: manage Qoder API sessions, event submission, SSE consumption, and durable processing.

```mermaid
graph TB
subgraph "Telecom Adapter"
TA["TelecomAdapter<br/>WhatsApp entry + AgentDuet session"]
end
subgraph "Forward Layer"
TS["TurnService<br/>Session mapping + turn orchestration"]
FC["ForwardClient<br/>REST + SSE client"]
SC["SseConsumer<br/>Crash-safe SSE consumer"]
RH["RequiresActionHandler<br/>Tool confirmation policy"]
EV["Event types<br/>user.message / agent.message / idle"]
end
subgraph "External Systems"
WA["WhatsApp (AgentDuet)"]
QA["Qoder API<br/>Sessions + Events + Stream"]
end
WA --> TA
TA --> TS
TS --> FC
FC --> QA
FC --> SC
SC --> RH
SC --> EV
```

**Diagram sources**
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

**Section sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [config.py:8-50](file://b3-qoder-backend/src/b3_backend/config.py#L8-L50)

## Core Components
- TelecomAdapter: Entry point for WhatsApp inbound messages; integrates with AgentDuet SessionManager; manages per-conversation locks using WeakValueDictionary for automatic cleanup; deduplicates incoming messages; sends replies with retryable backoff for transient failures including TransportError exceptions.
- TurnService: Orchestrates a single inbound text into a Qoder turn; resolves identity and session; submits user.message; consumes SSE until idle/end_turn; composes RequiresActionHandler and CustomToolExecutor.
- ForwardClient: HTTP client for Qoder API; supports session creation, file upload, event submission, event history, and SSE streaming; implements idempotency keys, 401 refresh, and 429/5xx retries.
- SseConsumer: Durable SSE consumer with crash-safe ordering; uses DedupRepo and CursorRepo; reconnects on EOF or transport errors; refreshes auth on 401.
- RequiresActionHandler: Resolves requires_action events by allowing/denying built-in/MCP tools and executing custom tools through an executor.
- Event model: Defines event constants and the Event dataclass used across the pipeline.

**Section sources**
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

## Architecture Overview
End-to-end flow from WhatsApp to Qoder and back:

```mermaid
sequenceDiagram
participant WA as "WhatsApp (AgentDuet)"
participant TA as "TelecomAdapter"
participant TS as "TurnService"
participant FC as "ForwardClient"
participant QA as "Qoder API"
participant SC as "SseConsumer"
participant RH as "RequiresActionHandler"
WA->>TA : IncomingMessage(text, conversation, session_id)
TA->>TA : Deduplicate + per-conversation lock
TA->>TS : run_turn(external_id, conversation, text, message_id, outreach)
TS->>FC : create_session(identity_id, template_id)
FC-->>QA : POST /sessions
QA-->>FC : {id}
TS->>FC : submit_event(user.message)
FC-->>QA : POST /sessions/{id}/events
QA-->>FC : {data : [{id}]}
TS->>SC : start consumer(handler)
SC->>FC : GET /sessions/{id}/events/stream
FC-->>QA : GET stream
QA-->>SC : agent.message deltas
SC->>RH : process event
RH-->>FC : submit_event(user.tool_confirmation) when required
SC-->>TS : collect agent.message text until idle/end_turn
TS-->>TA : reply text
TA->>WA : SendWAMessage(reply)
```

**Diagram sources**
- [adapter.py:101-147](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L101-L147)
- [turn.py:99-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L99-L187)
- [client.py:143-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L244)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [handlers.py:62-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L62-L92)

## Detailed Component Analysis

### TelecomAdapter: WhatsApp Entry Point and AgentDuet Integration
Responsibilities:
- Register AgentDuet handlers and dispatch incoming messages to per-conversation tasks.
- Maintain per-conversation locks using WeakValueDictionary to serialize turns for the same conversation while allowing concurrency across different conversations. Weak values ensure automatic cleanup when conversations become idle.
- Deduplicate incoming messages using DedupRepo to ensure at-least-once delivery semantics.
- Open or adopt AgentDuet sessions, keeping them alive during turn execution.
- Send replies back to WhatsApp with retryable backoff for transient failures including OutboundOverflowError, RequestTimeoutError, and TransportError exceptions.

Key behaviors:
- Non-WA messages are ignored; only text payloads are processed.
- Retryable send error codes include OUTBOUND_MSG_OVERFLOW, SERVER_DRAINING, and REMOTE_ERROR for comprehensive back-pressure handling.
- Reply messages reuse a stable client_msg_id to allow server-side deduplication.
- Error containment ensures handler task failures don't escape into the shared TaskGroup, preventing cascading failures.

```mermaid
flowchart TD
Start(["IncomingMessage"]) --> CheckNetwork{"Network == WA?"}
CheckNetwork --> |No| Ignore["Ignore non-WA"]
CheckNetwork --> |Yes| GetLock["Get per-conversation lock from WeakValueDictionary"]
GetLock --> DedupClaim["Dedup claim(wa_msg, msg.id)"]
DedupClaim --> Claimed{"Claimed?"}
Claimed --> |No| Exit["Skip redelivery"]
Claimed --> |Yes| ExtractText["Extract text body"]
ExtractText --> HasText{"Has text?"}
HasText --> |No| Skip["Log and skip"]
HasText --> |Yes| OpenSession["Open/adopt AgentDuet session"]
OpenSession --> KeepAlive["session.keep_alive()"]
KeepAlive --> RunTurn["TurnService.run_turn(...)"]
RunTurn --> SendReply{"Reply exists?"}
SendReply --> |Yes| SendWA["SendWAMessage with retry/backoff"]
SendReply --> |No| Done["Mark done + release lease if needed"]
SendWA --> RetryCheck{"Retryable error?"}
RetryCheck --> |Yes| Backoff["Exponential backoff"]
Backoff --> SendWA
RetryCheck --> |No| Done
```

**Updated** Enhanced retry logic now includes TransportError exception handling and additional retryable error codes (SERVER_DRAINING, REMOTE_ERROR). Per-conversation locks use WeakValueDictionary for automatic memory management.

**Diagram sources**
- [adapter.py:101-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L101-L187)

**Section sources**
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [test_whatsapp_adapter.py:132-286](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L132-L286)

### TurnService: One Inbound Text to One AI Turn
Responsibilities:
- Resolve identity and active session; roll over sessions after silence window.
- Create new sessions when necessary and persist mapping between conversation and session.
- Submit user.message events and consume SSE until session.status_idle with end_turn.
- Compose RequiresActionHandler to resolve tool confirmations and execute custom tools.
- Enforce turn timeouts and gracefully stop SSE consumers.

Key behaviors:
- Template resolution is cached and thread-safe.
- Uses SseConsumer for durable event processing within turns.
- Supports optional business tools and outbox integration.

```mermaid
flowchart TD
TStart(["run_turn"]) --> Resolve["Resolve identity + session"]
Resolve --> NewSession{"New session needed?"}
NewSession --> |Yes| Create["POST /sessions"]
NewSession --> |No| UseExisting["Use existing session"]
Create --> Map["Persist mapping"]
UseExisting --> Submit["submit_event(user.message)"]
Map --> Submit
Submit --> Consume["Start SseConsumer(handler)"]
Consume --> Collect["Collect agent.message text"]
Collect --> Idle{"session.status_idle + end_turn?"}
Idle --> |No| Wait["Wait for collector.done"]
Idle --> |Yes| Return["Return collected text"]
Wait --> Timeout{"Timeout?"}
Timeout --> |Yes| Raise["Raise ForwardError(timeout)"]
Timeout --> |No| Stop["Stop consumer gracefully"]
```

**Diagram sources**
- [turn.py:85-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L85-L187)

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

### ForwardClient: Qoder API REST and SSE Client
Responsibilities:
- Create sessions, upload files, submit events, list event history, and stream events.
- Attach Authorization headers via token provider; handle 401 by invalidating and refreshing tokens.
- Implement retry logic for 429/5xx responses with exponential backoff and idempotency keys.
- Map specific HTTP statuses to domain-specific errors (SessionBusyError, IdentityDisabledError, BudgetExceededError).

Key behaviors:
- Idempotency-Key header ensures safe retries without duplicate operations.
- SSE streaming uses Last-Event-ID for gap recovery.
- Upload size limit enforced (500 MiB).

```mermaid
flowchart TD
Req["_request(method, path, identity_id, ...)"] --> Auth["Attach Bearer token"]
Auth --> Call["HTTP request"]
Call --> Status{"Status code"}
Status --> |401| Refresh["Invalidate SAT + re-issue token"]
Refresh --> RetryOnce["Retry once"]
Status --> |429/5xx| Backoff["Sleep delay[attempt]"]
Backoff --> Retry["Retry"]
Status --> |2xx/other| Return["Return response"]
Return --> MapErr{"Map status to error?"}
MapErr --> |Yes| Throw["Raise ForwardError subclass"]
MapErr --> |No| Ok["Success"]
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)

**Section sources**
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [test_forward_client.py:44-160](file://b3-qoder-backend/tests/unit/test_forward_client.py#L44-160)

### SseConsumer: Crash-Safe SSE Consumer
Responsibilities:
- Consume SSE events with ordering guarantees and durable state persistence.
- Use DedupRepo to claim events before processing and mark done after successful handling.
- Advance CursorRepo position with CAS monotonicity; never rewind.
- Reconnect on clean EOF, 401, or transport errors with bounded backoff.

Key behaviors:
- Premature EOF triggers gap-fill via list_events then reconnect with Last-Event-ID.
- Handler failures release dedup leases so failed events can be retried immediately.
- Graceful stop allows finishing in-flight events before shutdown.

```mermaid
flowchart TD
CStart(["consumer.run"]) --> GetCursor["Get cursor(session_id)"]
GetCursor --> GapFill{"Cursor exists?"}
GapFill --> |Yes| ListEvents["list_events(after_id=cursor)"]
ListEvents --> Process["Process each event"]
GapFill --> |No| Connect["Connect to stream(last_event_id=cursor)"]
Connect --> Status{"HTTP status"}
Status --> |401| RefreshSAT["Refresh Identity SAT"]
RefreshSAT --> Reconnect["Reconnect"]
Status --> |200| Iterate["Iterate SSE frames"]
Status --> |Other| Error["Raise ForwardError"]
Iterate --> Parse["Parse event"]
Parse --> Claim["Dedup claim(event.id)"]
Claim --> Handle["handler(event)"]
Handle --> MarkDone["Dedup mark_done(event.id)"]
MarkDone --> Advance["CursorRepo.advance(expected=cursor)"]
Advance --> UpdateCursor["Update cursor"]
UpdateCursor --> Next["Next event"]
Next --> Iterate
Error --> Backoff["Bounded backoff reconnect"]
Backoff --> Connect
```

**Diagram sources**
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)

**Section sources**
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [test_sse_consumer.py:69-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L69-L210)

### RequiresActionHandler: Tool Confirmation Policy
Responsibilities:
- Track tool_use events by id.
- On session.status_idle with requires_action:
  - For custom tools: invoke custom_executor if wired.
  - For built-in/MCP tools: call decider to allow/deny and submit user.tool_confirmation.
- Ensure idempotent confirmation submissions using stable Idempotency-Key.

Key behaviors:
- Deny-by-default when no decider is provided.
- Always_ask policy must never auto-allow without explicit decision.

```mermaid
flowchart TD
HStart(["event received"]) --> IsTool{"Is tool_use?"}
IsTool --> |Yes| Track["Track by event.id"]
IsTool --> |No| IsIdle{"Is session.status_idle?"}
IsIdle --> |No| Ignore["Ignore"]
IsIdle --> |Yes| StopReason{"stop_reason.type == requires_action?"}
StopReason --> |No| Ignore
StopReason --> |Yes| ForEach["For each pending event_id"]
ForEach --> Custom{"Custom tool?"}
Custom --> |Yes| Execute["custom_executor(tool_event)"]
Custom --> |No| Decide["decider(tool_event) -> allow/deny"]
Decide --> Confirm["submit_event(user.tool_confirmation)"]
Execute --> Next["Next event"]
Confirm --> Next
```

**Diagram sources**
- [handlers.py:62-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L62-L92)

**Section sources**
- [handlers.py:1-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L92)

### Event Model
Defines event type constants and the Event dataclass used throughout the pipeline. Includes properties like stop_reason_type for determining terminal conditions.

**Section sources**
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

## Dependency Analysis
High-level dependencies among components:

```mermaid
graph LR
TA["TelecomAdapter"] --> TS["TurnService"]
TS --> FC["ForwardClient"]
TS --> SC["SseConsumer"]
SC --> FC
SC --> RH["RequiresActionHandler"]
RH --> FC
TA --> AD["AgentDuet SDK"]
FC --> QA["Qoder API"]
```

**Diagram sources**
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)

Coupling and cohesion:
- TelecomAdapter depends on TurnService and DedupRepo; it remains focused on WhatsApp ingress and outbound delivery.
- TurnService orchestrates ForwardClient and SseConsumer; it encapsulates session lifecycle and turn completion.
- SseConsumer depends on ForwardClient and repositories for durability; it isolates SSE concerns.
- RequiresActionHandler depends on ForwardClient for confirmation submissions; it encapsulates policy logic.

Potential circular dependencies:
- None observed; dependencies are layered and unidirectional.

External integrations:
- AgentDuet SDK for WhatsApp session management and messaging.
- Qoder API for sessions, events, and SSE streaming.

**Section sources**
- [app.py:91-136](file://b3-qoder-backend/src/b3_backend/app.py#L91-L136)

## Performance Considerations
- Per-conversation locking prevents head-of-line blocking across users while serializing turns for the same conversation. WeakValueDictionary ensures automatic cleanup of locks when conversations become idle.
- Exponential backoff for retries reduces pressure on overloaded services and respects rate limits. Enhanced retry logic now covers TransportError exceptions and additional error codes.
- SSE consumer uses durable cursors and deduplication to avoid redundant processing and ensure ordering.
- Turn timeouts prevent long-running sessions from holding resources indefinitely.
- Shared httpx.AsyncClient minimizes connection overhead across admin and forward paths.
- Error containment within handler tasks prevents cascading failures across the application.

## Troubleshooting Guide
Common issues and resolutions:
- WhatsApp send failures due to outbound overflow, timeouts, or transport errors:
  - Retries are applied with configured delays for OutboundOverflowError, RequestTimeoutError, and TransportError exceptions. Check logs for retryable error codes including SERVER_DRAINING and REMOTE_ERROR, and adjust send_retry_delays if needed.
- Qoder API 401 Unauthorized:
  - Token refresh is triggered automatically; verify token provider and SAT TTL settings.
- Qoder API 429 Too Many Requests or 5xx Server Errors:
  - Automatic retries with exponential backoff; monitor retry counts and consider increasing retry_delays.
- Session busy (409):
  - Caller should queue and retry after session becomes idle; TurnService enforces per-session serialization.
- Identity disabled or budget exceeded:
  - Terminal errors surfaced as IdentityDisabledError or BudgetExceededError; take corrective action (enable identity or increase budget).
- SSE premature EOF:
  - Consumer reconnects with Last-Event-ID and performs gap-fill; ensure cursor persistence is working.
- Handler failures in SSE:
  - Dedup lease released; event will be retried; inspect handler logic and database connectivity.
- WeakValueDictionary cleanup issues:
  - Per-conversation locks are automatically cleaned up when conversations become idle; verify that conversation keys remain consistent across message flows.

**Section sources**
- [adapter.py:149-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L149-L187)
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [test_forward_client.py:65-139](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L139)
- [test_sse_consumer.py:94-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L94-L210)
- [test_whatsapp_adapter.py:236-264](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L236-L264)

## Conclusion
The communication layer provides a robust, durable, and scalable bridge between WhatsApp and the Qoder AI system. TelecomAdapter ensures reliable ingestion and delivery for WhatsApp messages with enhanced error handling for TransportError exceptions and additional retryable error codes. The use of WeakValueDictionary for per-conversation locks provides automatic memory management while maintaining proper serialization. TurnService orchestrates AI turns with proper session management. ForwardClient abstracts Qoder API interactions with strong retry and idempotency guarantees, and SseConsumer delivers crash-safe, ordered event processing. Together, these components implement clear routing patterns, comprehensive error handling, and resilient connection state management suitable for production workloads.
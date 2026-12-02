# Server-Sent Events (SSE) Streaming

<cite>
**Referenced Files in This Document**
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [handlers.py](file://b3-qoder-backend/src/b3_backend/forward/handlers.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [test_sse_consumer.py](file://b3-qoder-backend/tests/unit/test_sse_consumer.py)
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
This document explains the Server-Sent Events (SSE) streaming API used by the B3 Networks Qoder Integration Backend to deliver real-time AI conversation responses. It covers connection establishment, event lifecycle management, reconnection strategies, payload formats, and operational concerns such as timeouts, retries, monitoring, and debugging. The implementation is built around a durable consumer that guarantees ordering, idempotency, and crash-safe recovery while streaming incremental agent replies.

## Project Structure
The SSE streaming logic spans several modules:
- Forward client for REST and SSE transport
- Event model and type constants
- Per-session SSE consumer with deduplication and cursor persistence
- Turn orchestration that submits user messages and collects agent replies
- Handler for tool-use confirmations
- Configuration for timeouts and session behavior
- Storage models for cursors and deduplication state

```mermaid
graph TB
subgraph "Forward Transport"
FC["ForwardClient<br/>REST + SSE"]
end
subgraph "Streaming Engine"
SC["SseConsumer<br/>Dedup + Cursor"]
EH["RequiresActionHandler<br/>Tool confirmation"]
RC["_ReplyCollector<br/>Text accumulation"]
end
subgraph "Orchestration"
TS["TurnService<br/>run_turn"]
end
subgraph "Storage"
CUR["CursorRepo / SseCursor"]
DED["DedupRepo / Dedup"]
end
TS --> FC
TS --> SC
TS --> EH
TS --> RC
SC --> FC
SC --> CUR
SC --> DED
EH --> FC
```

**Diagram sources**
- [client.py:230-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L230-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [turn.py:38-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L38-L187)
- [models.py:67-89](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L89)

**Section sources**
- [client.py:1-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L244)
- [sse.py:1-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L129)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [handlers.py:1-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L92)
- [turn.py:1-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L187)
- [config.py:1-77](file://b3-qoder-backend/src/b3_backend/config.py#L1-L77)
- [models.py:67-89](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L89)

## Core Components
- ForwardClient: HTTP/SSE transport with retry, idempotency keys, and auth refresh.
- SseConsumer: Per-session consumer with crash-safe ordering, dedup, cursor advancement, and reconnect/backoff.
- Event: Immutable event envelope with id, type, session_id, processed_at, and data.
- RequiresActionHandler: Resolves requires_action events by submitting user.tool_confirmation or executing custom tools.
- TurnService: Orchestrates one inbound message turn, including session resolution, event submission, and reply collection.

Key responsibilities:
- Establish SSE connections with Last-Event-ID for gap recovery.
- Parse SSE frames into typed events.
- Guarantee exactly-once processing via claim/mark_done and CAS cursor updates.
- Handle 401 SAT refresh, non-200 errors, and clean EOF reconnection.
- Collect incremental text from agent.message content blocks until end_turn.

**Section sources**
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:36-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L36-L129)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

## Architecture Overview
The streaming pipeline connects an inbound turn request to the Qoder forward API over SSE, ensuring durability and correctness across failures.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant TS as "TurnService"
participant FC as "ForwardClient"
participant SC as "SseConsumer"
participant DB as "Cursor/Dedup Store"
participant Q as "Qoder Forward API"
Caller->>TS : run_turn(external_id, conversation, text, message_id)
TS->>FC : create_session(...)
TS->>FC : submit_event(USER_MESSAGE, ...)
TS->>SC : run(identity_id, session_id, handler)
SC->>DB : get(session_id) -> cursor
SC->>Q : GET /sessions/{id}/events/stream?event_deltas[]=agent.message<br/>Last-Event-ID=cursor
Q-->>SC : SSE frames {id,type,data}
SC->>DB : claim(event.id)
SC->>SC : process(handler)
SC->>DB : mark_done(event.id)
SC->>DB : advance(session_id, event.id, expected=cursor)
SC-->>TS : events delivered
TS-->>Caller : collected agent.message text on end_turn
```

**Diagram sources**
- [turn.py:119-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L119-L187)
- [client.py:194-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L194-L244)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [models.py:67-89](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L89)

## Detailed Component Analysis

### SSE Connection Establishment and Lifecycle
- Connection parameters:
  - Endpoint: GET /api/v1/forward/sessions/{session_id}/events/stream
  - Query parameter: event_deltas[]=agent.message
  - Header: Authorization: Bearer <identity SAT>
  - Header: Last-Event-ID=<last persisted event id> when resuming
- Lifecycle:
  - On connect, check status code; 401 triggers identity SAT refresh and reconnect.
  - Non-200 raises a typed error; consumer applies bounded backoff and retries.
  - Clean EOF without terminal event triggers reconnect with Last-Event-ID set to the last known cursor.
  - Each event is parsed, claimed for processing, handled, marked done, and cursor advanced atomically.

```mermaid
flowchart TD
Start(["Connect"]) --> CheckStatus{"HTTP Status"}
CheckStatus --> |401| RefreshSAT["Refresh Identity SAT"]
RefreshSAT --> Reconnect["Reconnect with new token"]
CheckStatus --> |200| Stream["Iterate SSE frames"]
CheckStatus --> |Other| RaiseError["Raise typed error"]
Stream --> Parse["Parse JSON frame to Event"]
Parse --> Claim["Claim event.id"]
Claim --> |Already done| Skip["Skip event"]
Claim --> |Processing| Handle["Call handler(event)"]
Handle --> Done["Mark event.done"]
Done --> Advance["CAS advance(cursor)"]
Advance --> Next["Next event"]
Next --> Stream
Stream --> EOF{"Clean EOF?"}
EOF --> |Yes| Reconnect
EOF --> |No| End(["Stop"])
```

**Diagram sources**
- [client.py:230-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L230-L244)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)

**Section sources**
- [client.py:230-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L230-L244)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)

### Event Model and Payloads
- Event envelope fields:
  - id: unique event identifier
  - type: event type string
  - session_id: owning session identifier
  - processed_at: timestamp string
  - data: raw payload dict
- Supported event types:
  - user.message
  - agent.message
  - session.status_running
  - session.status_idle
  - agent.tool_use
  - agent.tool_result
  - agent.mcp_tool_use
  - agent.mcp_tool_result
  - agent.custom_tool_use
  - user.custom_tool_result
  - user.tool_confirmation
  - span.model_request_end
  - session.usage
- Stop reason:
  - stop_reason.type indicates termination reasons such as end_turn or requires_action.

Notes:
- Incremental delta frames without id are skipped by the parser.
- agent.message payloads include content blocks; text blocks carry the incremental reply text.

**Section sources**
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [sse.py:36-53](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L36-L53)
- [turn.py:38-57](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L38-L57)

### Ordering Invariant and Crash-Safe Replay
- Ordering invariant:
  1. Claim event.id as processing
  2. Perform durable handling (outbox/reply send/ledger append)
  3. Mark event.id as done
  4. CAS-advance cursor to event.id
- Recovery behaviors:
  - Premature clean EOF: reconnect with Last-Event-ID = stored cursor; gap-fill via list_events() first.
  - 401 on connect: refresh Identity SAT and reconnect.
  - Transport errors/non-200: bounded backoff reconnect.
  - Handler failure: release dedup lease so redelivery retries immediately.
  - 'done' events are permanently skipped; fresh 'processing' leases may be in flight elsewhere; stale leases reclaimed on startup.

```mermaid
flowchart TD
A["Receive event"] --> B["claim(event.id)"]
B --> C{"claimed?"}
C --> |No| D["Skip (done or lease in flight)"]
C --> |Yes| E["handler(event)"]
E --> F{"success?"}
F --> |No| G["release(event.id)"]
G --> H["Retry after backoff"]
F --> |Yes| I["mark_done(event.id)"]
I --> J["CAS advance(session_id, event.id, expected=cursor)"]
J --> K{"CAS success?"}
K --> |Yes| L["cursor = event.id"]
K --> |No| M["Adopt stored cursor"]
L --> N["Next event"]
M --> N
```

**Diagram sources**
- [sse.py:115-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L115-L129)

**Section sources**
- [sse.py:1-18](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L18)
- [sse.py:115-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L115-L129)

### Tool Use Confirmation Flow
- When the agent pauses with requires_action:
  - Built-in/MCP tool uses route through decider; deny-by-default if no decider wired.
  - Custom tool uses execute via custom_executor when available.
  - Confirmation submitted as user.tool_confirmation with stable idempotency key per tool event.

```mermaid
sequenceDiagram
participant SC as "SseConsumer"
participant RA as "RequiresActionHandler"
participant FC as "ForwardClient"
participant Q as "Qoder API"
SC->>RA : on event (tool_use tracked)
SC->>RA : on session.status_idle with requires_action
alt custom tool use
RA->>RA : custom_executor(tool_event)
else built-in/MCP tool use
RA->>RA : decider(tool_event)
end
RA->>FC : submit_event(USER_TOOL_CONFIRMATION, {tool_use_id, result})
FC->>Q : POST /sessions/{id}/events
Q-->>FC : 200 with created ids
```

**Diagram sources**
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [client.py:194-214](file://b3-qoder-backend/src/b3_backend/forward/client.py#L194-L214)

**Section sources**
- [handlers.py:1-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L92)

### Turn Orchestration and Reply Collection
- Session resolution:
  - Ensure identity exists; reuse active session within silence window or create a new one.
- Submit user.message with content blocks.
- Start SseConsumer task with handler chain:
  - RequiresActionHandler processes tool confirmations.
  - _ReplyCollector accumulates text from agent.message content blocks.
- Completion:
  - Wait for session.status_idle with stop_reason=end_turn or timeout.
  - Graceful stop ensures in-flight event completes before unwinding.

```mermaid
sequenceDiagram
participant TS as "TurnService"
participant FC as "ForwardClient"
participant SC as "SseConsumer"
participant COL as "_ReplyCollector"
TS->>FC : create_session(template_id, identity_id)
TS->>FC : submit_event(USER_MESSAGE, content)
TS->>SC : run(identity_id, session_id, handler)
SC-->>TS : stream events
TS->>COL : observe(agent.message)
TS->>COL : observe(session.status_idle, end_turn)
COL-->>TS : done
TS-->>TS : collect text
```

**Diagram sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

**Section sources**
- [turn.py:1-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L187)

### Client Transport, Retries, and Auth Refresh
- Retries:
  - 429/5xx with exponential delays up to configured limits.
  - Same Idempotency-Key preserved across retries.
- Auth refresh:
  - On 401, invalidate cached Identity SAT and retry once with a new token.
- Error mapping:
  - 409 identity_disabled -> terminal error.
  - 409 session busy -> caller queues and retries after idle.
  - 400 budget exceeded -> surface budget error.

**Section sources**
- [client.py:33-64](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L64)
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)

### Storage Models for Durability
- Dedup table:
  - kind, key, status (processing/done), timestamps.
- SseCursor table:
  - session_id, last_event_id, updated_at.

These tables underpin the ordering invariant and gap recovery.

**Section sources**
- [models.py:67-89](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L89)

## Dependency Analysis
- ForwardClient depends on httpx and httpx-sse for transport and SSE iteration.
- SseConsumer depends on ForwardClient, DedupRepo, and CursorRepo for durable processing.
- RequiresActionHandler depends on ForwardClient to submit confirmations.
- TurnService composes ForwardClient, SseConsumer, RequiresActionHandler, and storage repos.

```mermaid
classDiagram
class ForwardClient {
+create_session(...)
+submit_event(...)
+list_events(...)
+stream(...)
+refresh_auth(...)
}
class SseConsumer {
+run(identity_id, session_id, handler)
+stop()
-_process(...)
}
class RequiresActionHandler {
+__call__(event)
}
class TurnService {
+run_turn(...)
}
class Event {
+id
+type
+session_id
+processed_at
+data
}
TurnService --> ForwardClient : "uses"
TurnService --> SseConsumer : "orchestrates"
TurnService --> RequiresActionHandler : "composes"
SseConsumer --> ForwardClient : "streams"
SseConsumer --> Event : "parses"
RequiresActionHandler --> ForwardClient : "submits confirmations"
```

**Diagram sources**
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

**Section sources**
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

## Performance Considerations
- Throughput:
  - Use small retry delays for tests; production should tune retry_delays to balance responsiveness and server load.
  - Avoid blocking handlers; keep event processing fast and asynchronous.
- Memory:
  - _ReplyCollector accumulates text parts; ensure content blocks are text-only and avoid unbounded growth.
- Timeouts:
  - forward_turn_timeout_seconds caps turn duration; configure based on expected response latency.
- Backpressure:
  - The consumer advances cursor only after successful handling; slow consumers will naturally lag but remain ordered.
- Idempotency:
  - Always provide stable idempotency keys for submit_event calls to prevent duplicates during retries.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- 401 Unauthorized:
  - The consumer refreshes the Identity SAT and reconnects automatically. Verify token provider and invalidation callback.
- Premature EOF:
  - Consumer reconnects with Last-Event-ID set to the last persisted cursor; ensure cursor persistence is working.
- Handler failures:
  - Lease released on exception; event retried immediately after backoff. Inspect logs for transient errors.
- Timeout:
  - If turn exceeds forward_turn_timeout_seconds, a timeout error is raised; review downstream latency and handler performance.
- Monitoring and logging:
  - Log warnings on malformed SSE frames and transport errors.
  - Track cursor progression and dedup states for auditability.

Operational checks:
- Validate that Last-Event-ID is present on reconnect attempts.
- Confirm that event_deltas[] includes agent.message.
- Ensure idempotency keys are stable across retries.

**Section sources**
- [sse.py:36-53](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L36-L53)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [turn.py:169-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L169-L187)
- [config.py:48-50](file://b3-qoder-backend/src/b3_backend/config.py#L48-L50)

## Conclusion
The SSE streaming layer provides a robust, crash-safe mechanism for delivering real-time AI conversation responses. It combines durable ordering, idempotent processing, and resilient reconnection with clear event semantics and comprehensive error handling. By tuning timeouts, retries, and monitoring, teams can achieve high-throughput, low-latency streaming experiences suitable for production workloads.
# Server-Sent Events Streaming

<cite>
**Referenced Files in This Document**
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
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
This document explains the Server-Sent Events (SSE) streaming implementation used to consume real-time events from the Qoder Forward API. It focuses on:
- Real-time event consumption using httpx-sse
- Connection management with Last-Event-ID for gap recovery
- Event delta filtering for agent.message events
- Async context manager pattern for stream lifecycle management
- Event parsing and transformation into typed Event objects
- Connection resilience strategies, including reconnection and authentication refresh
- Practical examples for establishing connections, consuming streams, handling drops, and implementing reconnection logic
- Performance optimization, memory management for long-running streams, and monitoring approaches for health

## Project Structure
The SSE streaming feature is implemented under the forward module:
- Client layer: HTTP client and SSE connection helper
- Consumer layer: per-session consumer with crash-safe replay
- Data model: typed Event dataclass
- Tests: unit tests validating ordering, EOF recovery, 401 refresh, dedup, and handler failure behavior

```mermaid
graph TB
subgraph "Forward Module"
FC["ForwardClient<br/>HTTP + SSE helpers"]
SC["SseConsumer<br/>Per-session consumer"]
EV["Event<br/>Typed dataclass"]
end
subgraph "External"
QF["Qoder Forward API<br/>GET /sessions/{id}/events/stream"]
QE["Qoder Forward API<br/>GET /sessions/{id}/events"]
end
FC --> QF
FC --> QE
SC --> FC
SC --> EV
```

**Diagram sources**
- [client.py:243-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

**Section sources**
- [client.py:1-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L271)
- [sse.py:1-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L129)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [test_sse_consumer.py:1-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L1-L210)

## Core Components
- ForwardClient: Provides REST methods and an async context manager that opens an SSE stream with Last-Event-ID and event_deltas[]=agent.message.
- SseConsumer: Per-session consumer that:
  - Loads the last cursor
  - Gap-fills via list_events()
  - Streams events with aiter_sse()
  - Parses frames into Event objects
  - Enforces exactly-once processing via DedupRepo
  - Advances CursorRepo atomically
  - Reconnects with bounded backoff on errors or clean EOF
- Event: Frozen dataclass representing parsed SSE payloads with type constants for routing.

Key responsibilities:
- Delta subscription to agent.message
- Crash-safe replay with Last-Event-ID and history endpoint
- Exactly-once semantics with claim/mark_done/release
- Graceful stop and cancellation handling

**Section sources**
- [client.py:243-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L271)
- [sse.py:36-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L36-L129)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

## Architecture Overview
The system establishes one SSE stream per active session. The consumer uses Last-Event-ID to resume after reconnects and fetches missing events through the history endpoint. Agent message deltas are filtered server-side by passing event_deltas[]=agent.message.

```mermaid
sequenceDiagram
participant App as "Application"
participant Consumer as "SseConsumer"
participant Client as "ForwardClient"
participant API as "Qoder Forward API"
App->>Consumer : run(identity_id, session_id, handler)
Consumer->>Client : list_events(session_id, after_id=cursor)
Client-->>Consumer : list[Event]
Consumer->>Client : stream(session_id, last_event_id=cursor)
Client->>API : GET /sessions/{session_id}/events/stream?event_deltas[]=agent.message
API-->>Client : text/event-stream
loop For each SSE frame
Client-->>Consumer : ServerSentEvent
Consumer->>Consumer : _parse_sse -> Event
Consumer->>Consumer : _process (dedup + handler + cursor advance)
end
Note over Consumer,API : On EOF or error, reconnect with Last-Event-ID
```

**Diagram sources**
- [client.py:243-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L271)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)

## Detailed Component Analysis

### SseConsumer: Lifecycle, Parsing, and Resilience
SseConsumer implements a robust, crash-safe consumer loop:
- Loads the persisted cursor for the session
- Gap-fills missed events via list_events()
- Opens an SSE stream with Last-Event-ID
- Iterates frames with aiter_sse(), parses them into Event objects, and processes them
- Uses DedupRepo to ensure exactly-once processing
- Advances CursorRepo atomically; never rewinds if a CAS race occurs
- Handles 401 by refreshing Identity SAT and raising a ForwardError to trigger reconnect
- Implements bounded backoff retry on transport errors, non-200 connects, and handler failures
- Supports graceful stop via an asyncio.Event

```mermaid
flowchart TD
Start(["run()"]) --> LoadCursor["Load cursor for session"]
LoadCursor --> HasCursor{"Cursor present?"}
HasCursor --> |Yes| GapFill["list_events(after_id=cursor)"]
GapFill --> ProcessGap["Process each gap event"]
HasCursor --> |No| OpenStream["Open SSE stream with Last-Event-ID"]
ProcessGap --> OpenStream
OpenStream --> CheckStatus{"HTTP status"}
CheckStatus --> |401| RefreshAuth["refresh_auth() and raise ForwardError"]
CheckStatus --> |200| Iterate["Iterate SSE frames"]
CheckStatus --> |Other| RaiseError["Raise ForwardError"]
Iterate --> Parse["_parse_sse() -> Event"]
Parse --> Valid{"Valid Event?"}
Valid --> |No| NextFrame["Next frame"]
Valid --> |Yes| Process["_process(event)"]
Process --> StopCheck{"Stopped?"}
StopCheck --> |Yes| End(["Exit"])
StopCheck --> |No| NextFrame
NextFrame --> Iterate
RefreshAuth --> Reconnect["Reconnect with new token"]
RaiseError --> Backoff["Bounded backoff sleep"]
Backoff --> OpenStream
```

**Diagram sources**
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)

**Section sources**
- [sse.py:36-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L36-L129)

### ForwardClient: Stream Context Manager and Delta Filtering
ForwardClient provides:
- A stream() async context manager that sets Authorization and optional Last-Event-ID headers
- Connects to GET /sessions/{session_id}/events/stream with params event_deltas[]=agent.message
- Yields an EventSource for iteration via aiter_sse()

```mermaid
sequenceDiagram
participant C as "SseConsumer"
participant F as "ForwardClient"
participant H as "httpx.AsyncClient"
participant A as "aconnect_sse"
C->>F : stream(identity_id, session_id, last_event_id)
F->>H : request("GET", "/sessions/{session_id}/events/stream")
H->>A : aconnect_sse(headers, params=event_deltas[]=agent.message)
A-->>F : EventSource
F-->>C : yield EventSource
C->>C : iterate source.aiter_sse()
```

**Diagram sources**
- [client.py:257-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L257-L271)

**Section sources**
- [client.py:243-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L271)

### Event Model and Delta Filtering
- Event is a frozen dataclass with id, type, session_id, processed_at, and data payload
- Type constants include AGENT_MESSAGE for agent.message
- Delta filtering is performed server-side by passing event_deltas[]=agent.message when opening the stream
- Parser _parse_sse() validates JSON, ensures presence of id, and constructs Event objects

```mermaid
classDiagram
class Event {
+string id
+string type
+string session_id
+string processed_at
+dict data
+stop_reason_type() string|None
}
class Constants {
+AGENT_MESSAGE = "agent.message"
+USER_MESSAGE = "user.message"
+SESSION_STATUS_RUNNING = "session.status_running"
+SESSION_STATUS_IDLE = "session.status_idle"
}
Event <.. Constants : "uses type values"
```

**Diagram sources**
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

**Section sources**
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [sse.py:36-52](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L36-L52)

### Event Processing Invariant and Deduplication
Processing follows a strict invariant:
- Claim event id in DedupRepo (status='processing')
- Execute handler (outbox/reply send/ledger append)
- Mark done in DedupRepo
- Advance CursorRepo with CAS monotonicity

If the handler fails, the lease is released so redelivery retries immediately. If a CAS race is lost, the stored cursor is adopted and never rewound.

```mermaid
flowchart TD
Enter["_process(event)"] --> Claim{"DedupRepo.claim(id)?"}
Claim --> |No| ReturnCursor["Return current cursor"]
Claim --> |Yes| TryHandler["await handler(event)"]
TryHandler --> HandlerOK{"Success?"}
HandlerOK --> |No| Release["DedupRepo.release(id)"] --> Reraise["Reraise exception"]
HandlerOK --> |Yes| MarkDone["DedupRepo.mark_done(id)"]
MarkDone --> CAS{"CursorRepo.advance(expected=cursor)?"}
CAS --> |Yes| UpdateCursor["Return event.id"]
CAS --> |No| Adopt["Adopt stored cursor"]
Adopt --> ReturnStored["Return stored cursor"]
```

**Diagram sources**
- [sse.py:115-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L115-L129)

**Section sources**
- [sse.py:115-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L115-L129)

### Reconnection Strategy and Authentication Refresh
- Clean EOF without cancellation triggers reconnect with Last-Event-ID set to the last processed cursor
- 401 response triggers identity SAT refresh and raises ForwardError to restart the loop
- Transport errors and non-200 connect responses trigger bounded backoff retry
- Tests verify premature EOF reconnects with correct Last-Event-ID header and that 401 causes token refresh

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Connecting : "open stream"
Connecting --> Streaming : "200 OK"
Connecting --> AuthRefresh : "401 Unauthorized"
Connecting --> Backoff : "non-200"
Streaming --> Streaming : "process events"
Streaming --> EOF : "clean EOF"
Streaming --> Error : "transport/handler error"
EOF --> Connecting : "reconnect with Last-Event-ID"
AuthRefresh --> Connecting : "refresh SAT and retry"
Error --> Backoff : "bounded delay"
Backoff --> Connecting : "retry"
```

**Diagram sources**
- [sse.py:74-113](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L113)
- [test_sse_consumer.py:94-158](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L94-L158)

**Section sources**
- [sse.py:74-113](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L113)
- [test_sse_consumer.py:94-158](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L94-L158)

### Practical Examples
- Establishing an SSE connection:
  - Use ForwardClient.stream() with identity_id, session_id, and optional last_event_id
  - The context manager sets Authorization and Last-Event-ID headers and passes event_deltas[]=agent.message
- Consuming event streams:
  - Iterate source.aiter_sse() and parse frames with _parse_sse()
  - Transform frames into Event objects and pass to your handler
- Handling connection drops:
  - Catch exceptions in the consumer loop; apply bounded backoff and reconnect
  - On clean EOF, reconnect with Last-Event-ID set to the last processed cursor
- Implementing reconnection logic:
  - Maintain cursor in CursorRepo; use list_events() to gap-fill before resuming the stream
  - On 401, call refresh_auth() to invalidate and re-issue the Identity SAT

Reference test scenarios:
- Ordering and persistence: events processed in order and cursors/dedup updated
- Premature clean EOF: reconnects with Last-Event-ID set to the last event id
- 401 refresh: SAT refreshed and subsequent requests carry new token
- Done events skipped on replay: dedup prevents reprocessing
- Handler failure: lease released and event retried

**Section sources**
- [client.py:243-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L271)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [test_sse_consumer.py:69-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L69-L210)

## Dependency Analysis
- SseConsumer depends on:
  - ForwardClient for list_events() and stream()
  - DedupRepo for claim/mark_done/release
  - CursorRepo for get/advance
  - httpx_sse.ServerSentEvent for frame parsing
- ForwardClient depends on:
  - httpx.AsyncClient and httpx_sse.aconnect_sse
  - Token provider for Authorization headers
  - Qoder Forward API endpoints for stream and history

```mermaid
graph LR
SC["SseConsumer"] --> FC["ForwardClient"]
SC --> DR["DedupRepo"]
SC --> CR["CursorRepo"]
FC --> HTTPX["httpx.AsyncClient"]
FC --> SSE["httpx_sse.aconnect_sse"]
FC --> API["Qoder Forward API"]
```

**Diagram sources**
- [sse.py:20-30](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L20-L30)
- [client.py:17-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L17-L271)

**Section sources**
- [sse.py:20-30](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L20-L30)
- [client.py:17-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L17-L271)

## Performance Considerations
- Memory management:
  - Consume frames incrementally via aiter_sse() to avoid buffering large payloads
  - Avoid accumulating event lists; process and advance cursor promptly
- Throughput:
  - Keep handlers lightweight; offload heavy work to background tasks where appropriate
  - Batch downstream sends if the channel supports it
- Reliability:
  - Use bounded backoff to prevent thundering herds during outages
  - Ensure dedup and cursor advances are atomic to avoid duplicates or gaps
- Monitoring:
  - Log stream lifecycle events (connect, EOF, reconnect, auth refresh)
  - Track metrics like events processed per second, reconnect frequency, and latency between event arrival and handler completion

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Malformed SSE frames: parser logs warnings and skips invalid frames; continue processing subsequent frames
- Premature EOF: reconnect with Last-Event-ID; gap-fill via list_events()
- 401 Unauthorized: refresh Identity SAT and retry; ensure token provider returns fresh tokens
- Handler failures: dedup lease released; event retried immediately on next attempt
- Cursor races: adopt stored cursor; never rewind to avoid duplicate processing

Validation references:
- Ordering and persistence verified by tests
- Premature EOF reconnects with correct Last-Event-ID
- 401 triggers token refresh and subsequent requests carry new token
- Done events skipped on replay
- Handler failure releases lease and retries

**Section sources**
- [sse.py:36-52](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L36-L52)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [test_sse_consumer.py:69-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L69-L210)

## Conclusion
The SSE streaming implementation provides reliable, ordered, and exactly-once processing of real-time events with robust reconnection and authentication handling. By combining httpx-sse, Last-Event-ID-based gap recovery, and deterministic cursor advancement, the system ensures resilience against network failures and crashes while maintaining low-latency delivery of agent.message deltas. Proper monitoring and performance tuning further support long-running, production-grade sessions.
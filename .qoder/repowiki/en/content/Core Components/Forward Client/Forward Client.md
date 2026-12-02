# Forward Client

<cite>
**Referenced Files in This Document**
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [handlers.py](file://b3-qoder-backend/src/b3_backend/forward/handlers.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [test_forward_client.py](file://b3-qoder-backend/tests/unit/test_forward_client.py)
- [test_sse_consumer.py](file://b3-qoder-backend/tests/unit/test_sse_consumer.py)
- [test_turn_service.py](file://b3-qoder-backend/tests/unit/test_turn_service.py)
</cite>

## Update Summary
**Changes Made**
- Updated transport error handling section to reflect comprehensive httpx.TransportError exception handling
- Enhanced retry logic documentation to specify exponential backoff pattern (1→2→4 seconds, max 3 attempts)
- Added 4 MB request body cap enforcement details
- Updated event pagination support to document cursor-based pagination with has_more and last_id fields
- Enhanced troubleshooting guide with new transport error scenarios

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
This document explains the Forward Client component that handles all communication with the Qoder API for WhatsApp-to-AI conversations. It covers:
- REST API client implementation (sessions, events, file uploads)
- Server-Sent Events (SSE) streaming and gap recovery
- Session management and identity mapping
- Retry logic with exponential backoff and idempotency keys
- Event processing pipeline and message routing between WhatsApp and AI
- Error handling strategies and debugging techniques

The Forward Client is used by TurnService to run a single inbound text turn, submit user messages, consume agent replies via SSE, and resolve requires_action tool confirmations.

## Project Structure
The Forward subsystem lives under src/b3_backend/forward and consists of:
- client.py: HTTP/SSE client, retries, auth refresh, error mapping
- events.py: Event dataclass and event type constants
- sse.py: Per-session SSE consumer with crash-safe ordering and replay
- handlers.py: RequiresActionHandler for tool confirmation and custom tools
- turn.py: TurnService orchestrating identity/session resolution, submission, and reply collection

```mermaid
graph TB
subgraph "Forward Subsystem"
A["ForwardClient<br/>REST + SSE"]
B["SseConsumer<br/>Per-session consumer"]
C["RequiresActionHandler<br/>Tool confirmations"]
D["TurnService<br/>One turn flow"]
E["Event types & Event"]
end
subgraph "External"
X["Qoder API<br/>Sessions / Events / Stream"]
end
subgraph "Storage"
S1["DedupRepo"]
S2["CursorRepo"]
end
D --> A
D --> B
D --> C
B --> A
B --> S1
B --> S2
A --> X
C --> A
E -.-> A
E -.-> B
```

**Diagram sources**
- [client.py:76-304](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L304)
- [sse.py:55-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L131)
- [handlers.py:34-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L113)
- [turn.py:68-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L68-L245)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

**Section sources**
- [client.py:1-304](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L304)
- [sse.py:1-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L131)
- [handlers.py:1-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L113)
- [turn.py:1-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L245)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

## Core Components
- ForwardClient: Encapsulates all HTTP calls to Qoder's forward API, including session creation, file upload, event submission, event history, and SSE streaming. Implements comprehensive transport error handling with httpx.TransportError exceptions, retry on 429/5xx with exponential backoff (1→2→4 seconds, max 3 attempts), one-time 401 auth refresh, and 4 MB request body cap enforcement.
- SseConsumer: Consumes SSE per session, enforces ordering invariant (claim -> handle -> done -> cursor advance), supports premature EOF reconnection with Last-Event-ID, and handles 401 SAT refresh.
- RequiresActionHandler: Observes every event in a session, tracks tool_use events, and on idle/requires_action routes built-in/MCP tool confirmations to a decider or executes custom tools.
- TurnService: Orchestrates a single inbound text turn: resolves identity and session, submits user.message, consumes SSE until idle/end_turn, collects agent.message text, and times out if needed.
- Event model and constants: Typed event structure and well-known event types used across the pipeline.

Key responsibilities:
- REST endpoints: POST /sessions, POST /files, POST /sessions/{id}/events, GET /sessions/{id}/events, GET /sessions/{id}/events/stream
- Idempotency: All mutating requests carry stable Idempotency-Key headers
- Auth: Bearer token from token_provider; 401 triggers refresh and one retry
- Errors: Maps HTTP codes to typed errors (SessionBusyError, IdentityDisabledError, BudgetExceededError)
- Transport resilience: Comprehensive httpx.TransportError handling with exponential backoff
- Request validation: 4 MB request body cap enforcement
- Pagination: Cursor-based pagination with has_more and last_id fields

**Section sources**
- [client.py:76-304](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L304)
- [sse.py:55-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L131)
- [handlers.py:34-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L113)
- [turn.py:68-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L68-L245)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

## Architecture Overview
The Forward Client integrates with Qoder's REST and SSE APIs to implement a robust, ordered, and crash-safe conversation pipeline.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant TS as "TurnService"
participant FC as "ForwardClient"
participant SC as "SseConsumer"
participant RAH as "RequiresActionHandler"
participant QA as "Qoder API"
Caller->>TS : run_turn(external_id, conversation, text, message_id)
TS->>QA : ensure_identity + create_session (POST /sessions)
TS->>FC : submit_event(user.message)
FC->>QA : POST /sessions/{id}/events
TS->>SC : start consumer(identity_id, session_id, handler)
SC->>QA : GET /sessions/{id}/events/stream (Last-Event-ID optional)
loop SSE frames
QA-->>SC : agent.message deltas
SC->>RAH : observe(event)
RAH->>FC : submit_event(user.tool_confirmation) when requires_action
SC->>TS : collect text parts
end
QA-->>SC : session.status_idle(end_turn)
SC-->>TS : done
TS-->>Caller : reply text
```

**Diagram sources**
- [turn.py:130-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L130-L245)
- [client.py:235-304](file://b3-qoder-backend/src/b3_backend/forward/client.py#L235-L304)
- [sse.py:74-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L131)
- [handlers.py:64-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L64-L113)

## Detailed Component Analysis

### ForwardClient: REST + SSE with Enhanced Transport Resilience
Responsibilities:
- Base URL composition and header injection (Authorization, Idempotency-Key)
- Comprehensive transport error handling with httpx.TransportError exceptions
- Retry loop for 429/5xx AND httpx.TransportError with exponential backoff (1→2→4 seconds, max 3 attempts) and same Idempotency-Key
- One-time 401 refresh: invalidate cached token and retry once
- Methods:
  - create_session: POST /sessions with template_id, identity_id, optional budget and resources
  - upload_file: multipart POST /files up to 500 MiB
  - submit_event: POST /sessions/{id}/events returning created event ids with 4 MB body cap
  - list_events: GET /sessions/{id}/events with cursor-based pagination (has_more, last_id)
  - stream: async context manager for SSE with Last-Event-ID and event_deltas[]

**Updated** Enhanced transport error handling and retry logic

Retry and backoff:
- Delays are configurable via retry_delays tuple; default (1.0, 2.0, 4.0)
- Retries only for 429, 5xx, AND httpx.TransportError exceptions
- Maximum 3 retry attempts with exponential backoff
- Same Idempotency-Key preserved across all retry attempts

Request body validation:
- 4 MB request body cap enforced via MAX_REQUEST_BYTES constant
- Larger payloads must be uploaded via /files endpoint instead

Error mapping:
- 409 with code identity_disabled -> IdentityDisabledError (terminal)
- 409 without specific code -> SessionBusyError (caller queues)
- 400 with budget code -> BudgetExceededError
- Others -> ForwardError with status_code and code

SSE streaming:
- Uses httpx-sse aconnect_sse
- Accepts Last-Event-ID for reconnects
- Filters event_deltas[] to agent.message

Example usage patterns (described):
- Create a session with an idempotency key derived from conversation and UUID
- Upload a file and bind it via create_session(resources)
- Submit a user.message with content blocks and idempotency key (enforced 4 MB limit)
- List events with cursor-based pagination using has_more and last_id fields
- Stream events with last_event_id for resuming

```mermaid
flowchart TD
Start(["_request"]) --> Build["Build URL + Headers<br/>Authorization + Idempotency-Key"]
Build --> Send["http.request(...)"]
Send --> TryCatch{"Try/Catch<br/>httpx.TransportError"}
TryCatch --> |Transport Error| CheckAttempts{"attempt < 3?"}
CheckAttempts --> |Yes| Sleep["sleep(retry_delays[attempt])"]
Sleep --> Inc["attempt += 1"]
Inc --> Send
CheckAttempts --> |No| Raise["Raise ForwardError"]
TryCatch --> |Success| Check401{"Status 401?"}
Check401 --> |Yes and not refreshed| Refresh["refresh_auth() + re-issue token"]
Refresh --> Send
Check401 --> |No| CheckRetry{"Status 429 or >=500<br/>and attempts < 3"}
CheckRetry --> |Yes| Sleep2["sleep(retry_delays[attempt])"]
Sleep2 --> Inc2["attempt += 1"]
Inc2 --> Send
CheckRetry --> |No| ReturnResp["Return response"]
```

**Diagram sources**
- [client.py:102-144](file://b3-qoder-backend/src/b3_backend/forward/client.py#L102-L144)

**Section sources**
- [client.py:76-304](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L304)
- [test_forward_client.py:44-239](file://b3-qoder-backend/tests/unit/test_forward_client.py#L44-L239)

### SseConsumer: Ordered, Crash-Safe SSE Pipeline
Responsibilities:
- Maintain ordering invariant: claim(event.id) -> durable handling -> mark_done(event.id) -> CAS advance(cursor)
- Gap recovery: on connect, fetch missed events via list_events(after_id=cursor) with full pagination support
- Reconnect on clean EOF using Last-Event-ID
- Handle 401 inside stream by refreshing Identity SAT and reconnecting
- Bounded backoff on transport errors and non-200 connects
- Release dedup lease on handler failure so redelivery retries immediately

Processing flow:
- For each SSE frame, parse into Event
- Claim dedup lease; if already done, skip
- Call handler; on exception, release lease and raise
- On success, mark done and advance cursor with CAS; adopt stored cursor on race

```mermaid
flowchart TD
Run(["run(identity_id, session_id, handler)"]) --> GetCursor["cursor = cursors.get(session_id)"]
GetCursor --> TryConnect["list_events(after_id=cursor) then stream(last_event_id=cursor)"]
TryConnect --> Parse["Parse SSE -> Event"]
Parse --> Claim{"dedup.claim(event.id)?"}
Claim --> |No| Skip["Skip (done or lease in flight)"]
Claim --> |Yes| Handle["handler(event)"]
Handle --> Ok{"Success?"}
Ok --> |No| Release["dedup.release(event.id)"]
Release --> Backoff["Backoff delay"]
Ok --> |Yes| MarkDone["dedup.mark_done(event.id)"]
MarkDone --> Advance{"cursors.advance(expected=cursor)?"}
Advance --> |Yes| Update["cursor = event.id"]
Advance --> |No| Adopt["cursor = cursors.get(session_id)"]
Update --> Next["Next event"]
Adopt --> Next
Next --> TryConnect
Skip --> Next
Backoff --> TryConnect
```

**Diagram sources**
- [sse.py:74-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L131)

**Section sources**
- [sse.py:1-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L131)
- [test_sse_consumer.py:69-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L69-L210)

### RequiresActionHandler: Tool Confirmation Routing
Responsibilities:
- Track tool_use events by id
- On session.status_idle with stop_reason.type == requires_action:
  - For AGENT_CUSTOM_TOOL_USE: execute via custom_executor if provided
  - For built-in/MCP tools: call decider to allow/deny
- Post user.tool_confirmation with stable idempotency key per tool event

Behavior:
- Default decider denies (always_ask must never auto-allow)
- Deny payload may include deny_message

```mermaid
flowchart TD
In(["on(event)"]) --> IsTool{"event.type in {tool_use_types}?"}
IsTool --> |Yes| Store["store tool event by id"]
IsTool --> |No| IsIdle{"event.type == session.status_idle?"}
IsIdle --> |No| Ignore["ignore"]
IsIdle --> |Yes| StopReason{"stop_reason.type == requires_action?"}
StopReason --> |No| Ignore
StopReason --> |Yes| LoopTools["for event_id in stop_reason.event_ids"]
LoopTools --> Custom{"tool_event.type == agent.custom_tool_use?"}
Custom --> |Yes| Exec["custom_executor(tool_event) if present"]
Custom --> |No| Decide["decider(tool_event)"]
Decide --> Post["submit_event(user.tool_confirmation,<br/>tool_use_id, result, idempotency_key='confirm-{event_id}')"]
Exec --> LoopTools
```

**Diagram sources**
- [handlers.py:64-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L64-L113)

**Section sources**
- [handlers.py:1-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L113)

### TurnService: End-to-End Turn Orchestration
Responsibilities:
- Resolve identity and active session; rollover past silence window
- Create new session if needed; persist mapping
- Submit user.message with idempotency key
- Compose RequiresActionHandler and ReplyCollector
- Run SseConsumer task and wait for idle/end_turn within timeout
- Graceful shutdown of consumer task

Silence window:
- If last_turn_at is within session_silence_window_seconds, reuse session
- Otherwise create new session and archive old one

Timeout:
- forward_turn_timeout_seconds controls maximum wait for end_turn

Custom tools and outreach:
- When business/outbox are bound, CustomToolExecutor is wired to handle custom tool use and send WhatsApp messages scoped to the caller's conversation

```mermaid
sequenceDiagram
participant TS as "TurnService"
participant AD as "AdminClient"
participant FC as "ForwardClient"
participant SC as "SseConsumer"
participant RAH as "RequiresActionHandler"
participant QA as "Qoder API"
TS->>AD : ensure_identity(external_id)
TS->>TS : _resolve(conversation) -> identity_id, session_id
TS->>FC : submit_event(USER_MESSAGE, content blocks, idempotency_key)
TS->>SC : run(identity_id, session_id, handler)
SC->>QA : stream(..., event_deltas[]=agent.message)
loop events
SC->>RAH : requires(event)
RAH->>FC : submit_event(USER_TOOL_CONFIRMATION) when requires_action
SC->>TS : collector.observe(event)
end
QA-->>SC : session.status_idle(end_turn)
SC-->>TS : done
TS-->>TS : return collected text
```

**Diagram sources**
- [turn.py:130-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L130-L245)
- [handlers.py:64-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L64-L113)
- [client.py:235-304](file://b3-qoder-backend/src/b3_backend/forward/client.py#L235-L304)

**Section sources**
- [turn.py:1-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L245)
- [test_turn_service.py:106-335](file://b3-qoder-backend/tests/unit/test_turn_service.py#L106-L335)

### Event Model and Types
- Event dataclass carries id, type, session_id, processed_at, and raw data
- Constants define known event types such as user.message, agent.message, session.status_running/idle, tool use/result variants, span.model_request_end, session.usage
- Event.stop_reason_type helper extracts stop reason type for control flow

**Section sources**
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

## Dependency Analysis
High-level dependencies:
- ForwardClient depends on httpx and httpx_sse for HTTP and SSE
- SseConsumer depends on ForwardClient and storage repos (DedupRepo, CursorRepo)
- RequiresActionHandler depends on ForwardClient and event types
- TurnService composes AdminClient, ForwardClient, SseConsumer, RequiresActionHandler, and storage repos

```mermaid
graph LR
FC["ForwardClient"] --> HTTP["httpx.AsyncClient"]
FC --> SSE["httpx_sse.aconnect_sse"]
SC["SseConsumer"] --> FC
SC --> DR["DedupRepo"]
SC --> CR["CursorRepo"]
RAH["RequiresActionHandler"] --> FC
TS["TurnService"] --> FC
TS --> SC
TS --> RAH
TS --> ADM["AdminClient"]
TS --> REPO["MappingRepo/DedupRepo/CursorRepo"]
```

**Diagram sources**
- [client.py:76-304](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L304)
- [sse.py:55-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L131)
- [handlers.py:34-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L113)
- [turn.py:68-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L68-L245)

**Section sources**
- [client.py:76-304](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L304)
- [sse.py:55-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L131)
- [handlers.py:34-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L113)
- [turn.py:68-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L68-L245)

## Performance Considerations
- Connection reuse: ForwardClient uses a shared httpx.AsyncClient; configure timeouts at the client level for network I/O
- SSE efficiency: Use event_deltas[] filter to receive only agent.message deltas; avoid unnecessary parsing
- Dedup and cursor: The claim -> handle -> done -> CAS advance pattern ensures exactly-once semantics and monotonic progress; keep handlers fast and idempotent
- Backoff tuning: retry_delays defaults to (1.0, 2.0, 4.0); adjust based on upstream load and latency
- Timeout policy: forward_turn_timeout_seconds prevents long-hanging turns; set appropriately for expected agent response time
- File upload limit: Enforced at 500 MiB; split large payloads before upload where possible
- Request body cap: 4 MB limit enforced for event submissions; larger content must use /files endpoint
- Silence window: Reuse sessions within session_silence_window_seconds to reduce overhead; rollover beyond window to maintain state isolation
- Transport resilience: Comprehensive httpx.TransportError handling prevents cascading failures during network issues

## Troubleshooting Guide
Common issues and resolutions:
- 401 Unauthorized:
  - ForwardClient refreshes auth once; verify token_provider invalidation callback is wired
  - SseConsumer detects 401 on connect and refreshes SAT; check admin SAT issuance path
- 429 Too Many Requests / 5xx:
  - Automatic retries with exponential backoff (1→2→4 seconds, max 3 attempts); inspect logs for retry counts and delays
  - Ensure Idempotency-Key is stable for retries
- Transport Errors (httpx.TransportError):
  - Network connectivity issues, connection resets, timeouts are automatically retried with exponential backoff
  - Max 3 retry attempts before raising ForwardError with transport failure details
  - Same Idempotency-Key preserved across all retry attempts for request deduplication
- 409 Conflict:
  - SessionBusyError: caller should queue and retry after session.status_idle
  - IdentityDisabledError: terminal for the turn; surface to user and do not retry
- 400 Budget Exceeded:
  - BudgetExceededError indicates credits reached; increase budget via session update endpoint
- Request Body Size:
  - 4 MB request body cap enforced; larger payloads must be uploaded via /files endpoint first
  - Check event payload size before submission to avoid ForwardError
- Premature SSE EOF:
  - Consumer reconnects with Last-Event-ID and gap-fills via list_events; verify cursor persistence
- Handler failures:
  - Lease released automatically; event will be retried; ensure handlers are resilient and short-running
- Timeouts:
  - TurnService raises ForwardError on timeout; tune forward_turn_timeout_seconds and monitor agent latency
- Event Pagination Issues:
  - Verify has_more and last_id fields are properly handled in list_events calls
  - Ensure cursor-based pagination continues until has_more is false

Debugging tips:
- Log request/response status codes and error codes returned by Qoder API
- Inspect idempotency keys used for create_session, submit_event, and confirmations
- Verify Last-Event-ID headers on reconnects and after_id parameters on gap-fill
- Validate event types and stop_reason fields during requires_action flows
- Monitor retry attempt counts and exponential backoff delays in transport error scenarios
- Check request body sizes against the 4 MB limit for event submissions
- Verify pagination completion by checking has_more field transitions to false

**Section sources**
- [client.py:102-155](file://b3-qoder-backend/src/b3_backend/forward/client.py#L102-L155)
- [client.py:235-289](file://b3-qoder-backend/src/b3_backend/forward/client.py#L235-L289)
- [sse.py:74-131](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L131)
- [handlers.py:64-113](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L64-L113)
- [turn.py:170-245](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L170-L245)
- [test_forward_client.py:195-239](file://b3-qoder-backend/tests/unit/test_forward_client.py#L195-L239)
- [test_sse_consumer.py:94-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L94-L210)

## Conclusion
The Forward Client provides a robust, ordered, and crash-safe integration with Qoder's REST and SSE APIs. With enhanced transport error handling, comprehensive retry logic with exponential backoff, request body validation, and improved pagination support, it enables reliable WhatsApp-to-AI conversations with strong guarantees around idempotency, retry/backoff, auth refresh, and ordering. Combined with SseConsumer and RequiresActionHandler, it delivers a production-ready solution for handling external API communication issues while maintaining performance and reliability. TurnService ties these pieces together to deliver a single-turn experience with proper session lifecycle management, timeout handling, and extensibility for custom tools and outreach.
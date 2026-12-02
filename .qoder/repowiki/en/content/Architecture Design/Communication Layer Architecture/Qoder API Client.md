# Qoder API Client

<cite>
**Referenced Files in This Document**
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [handlers.py](file://b3-qoder-backend/src/b3_backend/forward/handlers.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [test_forward_client.py](file://b3-qoder-backend/tests/unit/test_forward_client.py)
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
This document explains the Qoder API client implementation used by the backend to communicate with Qoder Cloud services. It focuses on the ForwardClient class, which provides REST calls for session and file management, event submission, and real-time SSE streaming for conversation responses. The documentation covers authentication using Service Account Tokens, request/response handling, error management, SSE event consumption, connection reuse via httpx, timeout handling, and failure recovery patterns. Code examples are referenced through source paths rather than inline code blocks.

## Project Structure
The Qoder integration lives under the forward package:
- client.py implements ForwardClient, the HTTP/SSE client over httpx.
- sse.py implements SseConsumer, a per-session SSE consumer with crash-safe replay.
- handlers.py implements RequiresActionHandler for tool confirmation flows.
- events.py defines shared event constants and the Event data model.
- turn.py implements TurnService, orchestrating one inbound message into a complete agent reply.
- config.py contains Settings, including Qoder base URLs, SAT TTLs, and timeouts.

```mermaid
graph TB
subgraph "Forward Package"
A["client.py<br/>ForwardClient"]
B["sse.py<br/>SseConsumer"]
C["handlers.py<br/>RequiresActionHandler"]
D["events.py<br/>Event + constants"]
E["turn.py<br/>TurnService"]
end
subgraph "External"
F["Qoder Cloud REST + SSE"]
G["httpx AsyncClient"]
end
E --> A
E --> B
E --> C
B --> A
A --> G
A --> F
B --> F
C --> A
D --> A
D --> B
D --> C
```

**Diagram sources**
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

**Section sources**
- [client.py:1-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L271)
- [sse.py:1-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L129)
- [handlers.py:1-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L92)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [turn.py:1-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L187)
- [config.py:1-78](file://b3-qoder-backend/src/b3_backend/config.py#L1-L78)

## Core Components
- ForwardClient: Encapsulates all outbound HTTP interactions with Qoder Cloud, including session creation, file upload, event submission, event history retrieval, and SSE streaming. It injects Authorization headers from a token provider, handles 401 refresh, retries transient errors with exponential backoff, and maps specific HTTP codes to typed errors.
- SseConsumer: Consumes SSE streams per session, enforces ordering and durability through deduplication and cursor advancement, reconnects on EOF or transport errors, and refreshes auth on 401.
- RequiresActionHandler: Intercepts tool_use events and resolves requires_action pauses by invoking a decider or custom executor, then submits user.tool_confirmation responses idempotently.
- TurnService: Orchestrates a single inbound text message into a full agent reply, managing identity/session resolution, event submission, SSE consumption, and timeout handling.

Key responsibilities and contracts:
- REST endpoints: POST /sessions, POST /files, GET /sessions/{id}/events, GET /sessions/{id}/events/stream, POST /realtime/conversations.
- Authentication: Bearer tokens obtained from a token provider; 401 triggers invalidation and re-issue.
- Retries: 429/5xx with delays (1s, 2s, 4s), max attempts equal to number of delays; same Idempotency-Key is preserved across retries.
- Errors: SessionBusyError (409), IdentityDisabledError (409 identity_disabled), BudgetExceededError (400 budget).

**Section sources**
- [client.py:33-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L141)
- [client.py:143-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

## Architecture Overview
The client uses an asynchronous httpx.AsyncClient instance for connection pooling and SSE streaming. ForwardClient composes token injection, retry logic, and error mapping. SseConsumer wraps the stream lifecycle, gap-filling via list_events, and durable processing with dedup and cursors. TurnService coordinates identity/session resolution, event submission, and SSE consumption until idle/end_turn.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Turn as "TurnService"
participant Client as "ForwardClient"
participant SSE as "SseConsumer"
participant Qoder as "Qoder Cloud"
participant HTTP as "httpx.AsyncClient"
Caller->>Turn : run_turn(external_id, conversation, text)
Turn->>Client : create_session(identity_id, template_id)
Client->>HTTP : POST /api/v1/forward/sessions
HTTP-->>Client : 200/201 {id}
Client-->>Turn : session_id
Turn->>Client : submit_event(USER_MESSAGE, payload)
Client->>HTTP : POST /api/v1/forward/sessions/{id}/events
HTTP-->>Client : 200 {data[].id}
Turn->>SSE : run(identity_id, session_id, handler)
SSE->>Client : list_events(after_id?)
Client->>HTTP : GET /api/v1/forward/sessions/{id}/events
HTTP-->>Client : events[]
SSE->>Client : stream(last_event_id?)
Client->>HTTP : GET /api/v1/forward/sessions/{id}/events/stream
HTTP-->>Client : SSE frames
SSE-->>Turn : events -> collect agent.message
Turn-->>Caller : reply text
```

**Diagram sources**
- [turn.py:119-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L119-L187)
- [client.py:143-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L271)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)

## Detailed Component Analysis

### ForwardClient
ForwardClient is the central HTTP client for Qoder Cloud. It:
- Injects Authorization headers from a token provider callable.
- Supports optional Idempotency-Key headers for safe retries.
- Implements retry loops for 429/5xx with configurable delays.
- Handles 401 by calling refresh_auth and reissuing the token once.
- Maps status codes and error codes to typed exceptions.
- Provides methods for session creation, file upload, realtime conversation creation, event submission, event listing, and SSE streaming.

```mermaid
classDiagram
class ForwardClient {
-_http : httpx.AsyncClient
-_token_provider : Callable[[str], Awaitable[str]]
-_base : str
-_retry_delays : tuple[float,...]
+refresh_auth(identity_id) void
+create_session(identity_id, template_id, budget?, file_ids?, idempotency_key) str
+upload_file(identity_id, content, filename, content_type?, idempotency_key?) str
+create_realtime_conversation(identity_id, template_id, voice?, idempotency_key) str
+submit_event(identity_id, session_id, event_type, payload, idempotency_key) str[]
+list_events(identity_id, session_id, after_id?) Event[]
+stream(identity_id, session_id, last_event_id?) AsyncIterator[EventSource]
}
class Event {
+id : str
+type : str
+session_id : str
+processed_at : str
+data : dict
}
ForwardClient --> Event : "parses"
```

**Diagram sources**
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

Key behaviors:
- Token injection and 401 refresh: See _request and refresh_auth.
- Retry policy: See _request loop for 429/5xx with delays.
- Error mapping: See _error and typed exceptions.
- SSE streaming: See stream context manager using httpx_sse.

Usage references:
- Session creation and body composition: [client.py:143-164](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L164)
- File upload with size limit: [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- Realtime conversation creation: [client.py:194-219](file://b3-qoder-backend/src/b3_backend/forward/client.py#L194-L219)
- Event submission and response parsing: [client.py:221-241](file://b3-qoder-backend/src/b3_backend/forward/client.py#L221-L241)
- Event history for gap-fill: [client.py:243-255](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L255)
- SSE stream context: [client.py:257-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L257-L271)

**Section sources**
- [client.py:33-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L141)
- [client.py:143-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L271)

### SseConsumer
SseConsumer manages per-session SSE consumption with crash-safe replay:
- Maintains a cursor per session to resume after reconnects.
- Performs gap-fill via list_events before connecting to the stream.
- Enforces ordering invariant: claim -> handle -> mark_done -> advance cursor.
- Releases lease on handler failure to allow immediate redelivery.
- Reconnects on clean EOF, non-200 connect, or transport errors with bounded backoff.
- Refreshes Identity SAT on 401 during connect.

```mermaid
flowchart TD
Start(["run()"]) --> GetCursor["Load cursor for session"]
GetCursor --> GapFill{"cursor exists?"}
GapFill --> |Yes| ListEvents["list_events(after_id=cursor)"]
ListEvents --> ProcessList["Process each event"]
ProcessList --> StreamConnect["Connect to /events/stream"]
GapFill --> |No| StreamConnect
StreamConnect --> CheckStatus{"status == 200?"}
CheckStatus --> |No| HandleError["Log error, schedule reconnect"]
CheckStatus --> |Yes| IterateSSE["Iterate SSE frames"]
IterateSSE --> Parse["Parse frame to Event"]
Parse --> Claim["DedupRepo.claim(event.id)"]
Claim --> Handler["handler(event)"]
Handler --> MarkDone["DedupRepo.mark_done(event.id)"]
MarkDone --> Advance["CursorRepo.advance(session_id, event.id)"]
Advance --> NextFrame{"More frames?"}
NextFrame --> |Yes| IterateSSE
NextFrame --> |No| CleanEOF["Clean EOF detected"]
CleanEOF --> Reconnect["Reconnect with Last-Event-ID"]
HandleError --> Reconnect
Reconnect --> Backoff["Bounded backoff delay"]
Backoff --> GetCursor
```

**Diagram sources**
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)

Behavioral highlights:
- Premature EOF recovery: Reconnect with stored cursor and Last-Event-ID.
- 401 handling: Invalidate SAT and reconnect.
- Ordering invariant: Dedup claim/marking and CAS cursor advancement ensure monotonic progress.

**Section sources**
- [sse.py:1-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L129)

### RequiresActionHandler
RequiresActionHandler integrates into the SSE handler chain to resolve requires_action pauses:
- Tracks tool_use events by id.
- On session.status_idle with stop_reason.requires_action, routes:
  - Custom tool_use to custom_executor if provided.
  - Built-in/MCP tool_use to decider; deny-by-default if no decider.
- Submits user.tool_confirmation with stable idempotency keys per tool event.

```mermaid
flowchart TD
Enter(["on event"]) --> IsToolUse{"event.type in tool_use types?"}
IsToolUse --> |Yes| Track["Store event by id"]
IsToolUse --> |No| IsIdle{"event.type == session.status_idle?"}
IsIdle --> |No| Exit["Return"]
IsIdle --> |Yes| StopReason{"stop_reason.type == requires_action?"}
StopReason --> |No| Exit
StopReason --> |Yes| ForEach["For each pending event_id"]
ForEach --> IsCustom{"tool_use type == custom?"}
IsCustom --> |Yes| Exec["custom_executor(tool_event)"]
IsCustom --> |No| Decide["decider(tool_event)"]
Decide --> Submit["submit_event(user.tool_confirmation, result)"]
Exec --> Submit
Submit --> Exit
```

**Diagram sources**
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)

**Section sources**
- [handlers.py:1-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L92)

### TurnService
TurnService orchestrates a single inbound message into a complete agent reply:
- Resolves identity and active session, rolling over past silence window.
- Creates a new session when needed and persists mapping.
- Submits user.message with idempotency key per message.
- Wires RequiresActionHandler and optional custom tool executor.
- Uses SseConsumer to consume events until session.status_idle with end_turn.
- Enforces a global turn timeout and graceful shutdown of the consumer task.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Turn as "TurnService"
participant Admin as "AdminClient"
participant Forward as "ForwardClient"
participant Consumer as "SseConsumer"
participant Handler as "RequiresActionHandler"
Caller->>Turn : run_turn(...)
Turn->>Admin : ensure_identity(external_id)
Turn->>Forward : create_session(identity_id, template_id)
Turn->>Forward : submit_event(USER_MESSAGE, payload)
Turn->>Consumer : run(identity_id, session_id, handler)
Consumer->>Handler : process events
Handler->>Forward : submit_event(USER_TOOL_CONFIRMATION) when required
Consumer-->>Turn : events until idle/end_turn
Turn-->>Caller : collected agent.message text
```

**Diagram sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)

Timeout behavior:
- If the collector does not complete within forward_turn_timeout_seconds, a ForwardError is raised.
- Graceful stop ensures in-flight events finish before cancellation.

**Section sources**
- [turn.py:1-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L187)

## Dependency Analysis
ForwardClient depends on:
- httpx.AsyncClient for connection pooling and SSE streaming.
- httpx_sse.EventSource for SSE iteration.
- Token provider callable for dynamic SAT acquisition.
- Event data model for consistent parsing.

SseConsumer depends on:
- ForwardClient for REST and SSE operations.
- DedupRepo and CursorRepo for durable ordering and replay.

TurnService depends on:
- AdminClient for identity/template management.
- ForwardClient for session/event operations.
- SseConsumer and RequiresActionHandler for event processing.
- Settings for timeouts and environment configuration.

```mermaid
graph LR
Turn["TurnService"] --> Forward["ForwardClient"]
Turn --> Consumer["SseConsumer"]
Turn --> Handler["RequiresActionHandler"]
Consumer --> Forward
Handler --> Forward
Forward --> HTTP["httpx.AsyncClient"]
Forward --> SSELib["httpx_sse"]
Consumer --> Dedup["DedupRepo"]
Consumer --> Cursor["CursorRepo"]
Turn --> Admin["AdminClient"]
Turn --> Config["Settings"]
```

**Diagram sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

## Performance Considerations
- Connection pooling: ForwardClient receives an httpx.AsyncClient instance, enabling connection reuse across requests and SSE streams.
- Streaming efficiency: SSE frames are iterated asynchronously; only agent.message content blocks are accumulated into the reply.
- Retry backoff: Exponential delays reduce load on transient failures while preserving idempotency keys.
- Timeout control: TurnService enforces a global timeout to prevent long-running turns from blocking resources.
- Upload limits: File uploads enforce a hard limit to avoid oversized payloads.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and strategies:
- 401 Unauthorized:
  - ForwardClient refreshes the Identity SAT once and retries the request.
  - SseConsumer detects 401 on connect, invalidates the token, and reconnects.
- 429 Too Many Requests / 5xx Server Errors:
  - ForwardClient retries up to the number of configured delays with exponential backoff, preserving Idempotency-Key.
- 409 Conflict:
  - SessionBusyError indicates the session is processing a turn; caller should queue and retry after idle.
  - IdentityDisabledError is terminal for the turn; surface without retry.
- 400 Budget Exceeded:
  - BudgetExceededError signals credits reached; increase budget via session update endpoint.
- Premature SSE EOF:
  - SseConsumer reconnects with Last-Event-ID and performs gap-fill via list_events.
- Handler failures:
  - SseConsumer releases the dedup lease so the failed event is retried immediately.

Verification references:
- 401 refresh and retry behavior: [test_forward_client.py:77-88](file://b3-qoder-backend/tests/unit/test_forward_client.py#L77-L88)
- 429 retry with same idempotency key: [test_forward_client.py:65-74](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L74)
- 409 mappings: [test_forward_client.py:111-139](file://b3-qoder-backend/tests/unit/test_forward_client.py#L111-L139)
- SSE 401 refresh inside reconnect: [test_sse_consumer.py:120-158](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L120-L158)
- Premature EOF recovery: [test_sse_consumer.py:94-118](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L94-L118)
- Handler failure release and retry: [test_sse_consumer.py:185-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L185-L210)

**Section sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [test_forward_client.py:65-139](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L139)
- [test_sse_consumer.py:94-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L94-L210)

## Conclusion
The Qoder API client provides a robust, async-first interface for interacting with Qoder Cloud services. ForwardClient encapsulates REST and SSE communication with strong error handling, retry policies, and idempotency support. SseConsumer ensures durable, ordered processing with crash-safe replay. TurnService ties these components together to deliver reliable, timeout-controlled conversations. Together, they form a resilient integration layer suitable for production workloads.

[No sources needed since this section summarizes without analyzing specific files]
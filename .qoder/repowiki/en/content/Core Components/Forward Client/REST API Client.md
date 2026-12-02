# REST API Client

<cite>
**Referenced Files in This Document**
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [test_forward_client.py](file://b3-qoder-backend/tests/unit/test_forward_client.py)
- [test_files.py](file://b3-qoder-backend/tests/unit/test_files.py)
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
This document explains the REST API client implementation inside the `ForwardClient` class. It covers:
- HTTP endpoints for session creation, file upload, event submission, and event listing.
- Authentication using Service Account Tokens (SAT).
- Idempotency key handling.
- Request and response schemas.
- Retry behavior with exponential backoff for rate-limited and server errors.
- Automatic token refresh on 401 responses.
- Error classification into specific exception types.
- Concrete usage examples, parameter validation, error handling patterns, performance considerations, connection pooling, and debugging techniques.

The client is designed to be robust against transient failures while preserving request semantics through idempotency keys and controlled retry behavior.

## Project Structure
The REST client lives under the forward module and is used by application entry points, HTTP handlers, SSE consumers, turn processing, tools, and voice relays.

```mermaid
graph TB
App["Application Startup<br/>app.py"] --> ForwardClient["ForwardClient<br/>forward/client.py"]
AdminAPI["Admin File Upload Endpoint<br/>http_api/admin.py"] --> ForwardClient
Handlers["Forward Handlers<br/>forward/handlers.py"] --> ForwardClient
SSEConsumer["SSE Consumer<br/>forward/sse.py"] --> ForwardClient
TurnService["Turn Processing<br/>forward/turn.py"] --> ForwardClient
ToolsExecutor["Tools Executor<br/>tools/executor.py"] --> ForwardClient
VoiceRelay["Voice Call Relay<br/>voice/call_relay.py"] --> ForwardClient
EventsModel["Event Model<br/>forward/events.py"] --> ForwardClient
```

**Diagram sources**
- [app.py:97-105](file://b3-qoder-backend/src/b3_backend/app.py#L97-L105)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

**Section sources**
- [client.py:1-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L271)
- [app.py:97-105](file://b3-qoder-backend/src/b3_backend/app.py#L97-L105)
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

## Core Components
- `ForwardClient`: Main REST client wrapping an `httpx.AsyncClient`, providing methods for sessions, files, events, and streaming.
- `ForwardError` and subclasses: Typed exceptions for general errors, busy sessions, disabled identities, and budget exceeded conditions.
- `_error_code`: Helper that extracts error codes from JSON responses.
- `_parse_event`: Converts raw event dictionaries into typed `Event` objects.
- `Event`: Frozen dataclass representing a parsed event with metadata and payload.

Key responsibilities:
- Build authenticated requests with SAT headers.
- Enforce idempotency via the `Idempotency-Key` header.
- Implement retry logic for 429 and 5xx responses.
- Refresh tokens automatically on 401 responses.
- Map HTTP status codes and error codes to domain-specific exceptions.
- Provide both REST and SSE interfaces for event consumption.

**Section sources**
- [client.py:33-74](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L74)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

## Architecture Overview
The client composes authentication, HTTP transport, and domain operations. It delegates token acquisition to a pluggable provider, enabling caching and invalidation strategies.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Client as "ForwardClient"
participant TokenProvider as "Token Provider"
participant HTTP as "httpx.AsyncClient"
participant Server as "Qoder Forward API"
Caller->>Client : create_session(identity_id, template_id, idempotency_key)
Client->>TokenProvider : get SAT for identity_id
TokenProvider-->>Client : Bearer token
Client->>HTTP : POST /api/v1/forward/sessions {template_id, identity_id, ...}
HTTP-->>Client : Response
alt 401 Unauthorized
Client->>TokenProvider : refresh SAT
Client->>HTTP : Retry with new token
HTTP-->>Client : Response
end
alt 429 or 5xx
Client->>Client : wait backoff delay
Client->>HTTP : Retry with same Idempotency-Key
HTTP-->>Client : Response
end
Client-->>Caller : session_id or raise typed error
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [client.py:143-164](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L164)

## Detailed Component Analysis

### Authentication Mechanism (Service Account Tokens)
- The client obtains a Service Account Token (SAT) per identity via a callable provider.
- Every request includes an `Authorization: Bearer <token>` header.
- On receiving a 401 response, the client calls `refresh_auth(identity_id)` to invalidate cached tokens and re-fetches a fresh token before retrying once.
- The optional `on_auth_error` callback allows external systems to observe token invalidation events.

```mermaid
flowchart TD
Start(["Request"]) --> GetToken["Get SAT from provider"]
GetToken --> SendRequest["Send HTTP request"]
SendRequest --> StatusCheck{"Status code?"}
StatusCheck --> |401| Invalidate["Invalidate cached SAT"]
Invalidate --> RefreshToken["Fetch new SAT"]
RefreshToken --> RetryOnce["Retry request once"]
StatusCheck --> |429 or 5xx| Backoff["Apply backoff delay"]
Backoff --> RetrySameKey["Retry with same Idempotency-Key"]
StatusCheck --> |Success| Return["Return response"]
RetryOnce --> StatusCheck
RetrySameKey --> StatusCheck
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)

**Section sources**
- [client.py:76-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L141)
- [test_forward_client.py:77-88](file://b3-qoder-backend/tests/unit/test_forward_client.py#L77-L88)

### Idempotency Key Handling
- All mutating endpoints accept an `idempotency_key` parameter.
- The client sets the `Idempotency-Key` header when provided.
- Retries preserve the same idempotency key, ensuring safe retries without duplicate side effects.
- Tests assert that retries do not change the idempotency key.

```mermaid
flowchart TD
Begin(["Mutating Operation"]) --> HasKey{"Idempotency-Key provided?"}
HasKey --> |Yes| SetHeader["Set Idempotency-Key header"]
HasKey --> |No| NoKey["Proceed without key"]
SetHeader --> Send["Send request"]
NoKey --> Send
Send --> Retry{"Retry needed?"}
Retry --> |Yes| KeepKey["Keep same Idempotency-Key"]
Retry --> |No| Done(["Complete"])
KeepKey --> Send
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [test_forward_client.py:65-74](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L74)

**Section sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [test_forward_client.py:65-74](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L74)

### Request and Response Schemas

#### Session Creation
- Endpoint: `POST /sessions`
- Base path: `/api/v1/forward`
- Request body fields:
  - `template_id` (required): Template identifier.
  - `identity_id` (required): Identity identifier.
  - `budget` (optional): Integer budget value.
  - `resources` (optional): Array of resource bindings; when `file_ids` are provided, they are bound as `{"type": "file", "file_id": "<id>"}`.
- Success responses:
  - Status codes: 200 or 201.
  - Body contains `id` field representing the created session ID.
- Errors:
  - Mapped to typed exceptions based on status and error code.

```mermaid
flowchart TD
Input(["create_session parameters"]) --> BuildBody["Build JSON body<br/>template_id, identity_id, budget?, resources?"]
BuildBody --> Request["POST /sessions"]
Request --> Success{"200 or 201?"}
Success --> |Yes| ExtractID["Extract session id"]
Success --> |No| RaiseError["Raise typed error"]
ExtractID --> Return(["Return session_id"])
RaiseError --> End(["Exit"])
```

**Diagram sources**
- [client.py:143-164](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L164)

**Section sources**
- [client.py:143-164](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L164)
- [test_forward_client.py:44-62](file://b3-qoder-backend/tests/unit/test_forward_client.py#L44-L62)

#### File Upload
- Endpoint: `POST /files`
- Content type: multipart/form-data
- Form fields:
  - `file`: Binary content with filename and MIME type.
  - `name`: Filename string.
- Size limit:
  - Hard limit enforced at 500 MiB; exceeding this raises `ForwardError`.
- Success responses:
  - Status codes: 200 or 201.
  - Body contains `id` field representing the uploaded file ID.
- Usage:
  - Bind the returned file ID via session creation `file_ids`, template configuration, or identity configuration.

```mermaid
flowchart TD
Start(["upload_file(content, filename)"]) --> CheckSize{"Content size <= 500 MiB?"}
CheckSize --> |No| RaiseLimit["Raise ForwardError"]
CheckSize --> |Yes| Multipart["Multipart form: file + name"]
Multipart --> Request["POST /files"]
Request --> Success{"200 or 201?"}
Success --> |Yes| ExtractFileID["Extract file id"]
Success --> |No| RaiseError["Raise typed error"]
ExtractFileID --> Return(["Return file_id"])
RaiseError --> End(["Exit"])
```

**Diagram sources**
- [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

**Section sources**
- [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- [test_files.py:72-93](file://b3-qoder-backend/tests/unit/test_files.py#L72-L93)

#### Event Submission
- Endpoint: `POST /sessions/{session_id}/events`
- Request body:
  - `events`: Array containing one event object with `type` and payload fields.
- Success response:
  - Status code: 200.
  - Body contains `data` array; each item has an `id`.
  - Method returns a list of created event IDs.

```mermaid
flowchart TD
Input(["submit_event(session_id, event_type, payload)"]) --> WrapEvent["Wrap payload as {events: [{type, ...}]}"]
WrapEvent --> Request["POST /sessions/{id}/events"]
Request --> Success{"200?"}
Success --> |Yes| ExtractIDs["Extract ids from data[]"]
Success --> |No| RaiseError["Raise typed error"]
ExtractIDs --> Return(["Return list of event ids"])
RaiseError --> End(["Exit"])
```

**Diagram sources**
- [client.py:221-241](file://b3-qoder-backend/src/b3_backend/forward/client.py#L221-L241)

**Section sources**
- [client.py:221-241](file://b3-qoder-backend/src/b3_backend/forward/client.py#L221-L241)
- [test_forward_client.py:91-108](file://b3-qoder-backend/tests/unit/test_forward_client.py#L91-L108)

#### Event Listing
- Endpoint: `GET /sessions/{session_id}/events`
- Query parameters:
  - `after_id` (optional): Cursor for pagination/gap recovery.
- Success response:
  - Status code: 200.
  - Body contains `data` array of event items.
  - Each item is parsed into an `Event` dataclass instance.

```mermaid
flowchart TD
Input(["list_events(session_id, after_id?)"]) --> Params["Build query params"]
Params --> Request["GET /sessions/{id}/events"]
Request --> Success{"200?"}
Success --> |Yes| ParseEvents["Parse data[] to Event objects"]
Success --> |No| RaiseError["Raise typed error"]
ParseEvents --> Return(["Return list[Event]"])
RaiseError --> End(["Exit"])
```

**Diagram sources**
- [client.py:243-255](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L255)

**Section sources**
- [client.py:243-255](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L255)
- [test_forward_client.py:142-160](file://b3-qoder-backend/tests/unit/test_forward_client.py#L142-L160)

### Error Classification System
The client maps HTTP responses to domain-specific exceptions:
- `SessionBusyError`: 409 conflict during processing; callers should queue and retry after idle.
- `IdentityDisabledError`: 409 with `identity_disabled`; terminal for the current turn.
- `BudgetExceededError`: 400 with budget-related error code; caller should increase credits.
- `ForwardError`: General fallback for other non-success responses.

Error code extraction supports nested `error.code` or top-level `code` fields.

```mermaid
flowchart TD
Resp(["HTTP Response"]) --> ExtractCode["Extract error code"]
ExtractCode --> Classify{"Status and code"}
Classify --> |409 + identity_disabled| Disabled["IdentityDisabledError"]
Classify --> |409| Busy["SessionBusyError"]
Classify --> |400 + budget code| Budget["BudgetExceededError"]
Classify --> |Other| Generic["ForwardError"]
Disabled --> ReturnErr(["Raise exception"])
Busy --> ReturnErr
Budget --> ReturnErr
Generic --> ReturnErr
```

**Diagram sources**
- [client.py:52-63](file://b3-qoder-backend/src/b3_backend/forward/client.py#L52-L63)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)

**Section sources**
- [client.py:52-63](file://b3-qoder-backend/src/b3_backend/forward/client.py#L52-L63)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)
- [test_forward_client.py:111-139](file://b3-qoder-backend/tests/unit/test_forward_client.py#L111-L139)

### Retry Logic with Exponential Backoff
- Triggered for:
  - 429 Too Many Requests.
  - 5xx Server Errors.
- Behavior:
  - Sleeps for configured delays: default `(1.0, 2.0, 4.0)` seconds.
  - Retries up to the number of configured delays.
  - Preserves the same `Idempotency-Key` across retries.
- Configuration:
  - `retry_delays` tuple passed to constructor controls backoff schedule.

```mermaid
flowchart TD
Start(["Attempt Request"]) --> Receive["Receive Response"]
Receive --> Check429{"429 or 5xx?"}
Check429 --> |Yes| DelayIndex{"Has delay index?"}
DelayIndex --> |Yes| Sleep["Sleep delay[index]"]
Sleep --> Increment["Increment attempt index"]
Increment --> Retry["Retry request"]
Check429 --> |No| Continue["Continue normal flow"]
Retry --> Receive
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)

**Section sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [test_forward_client.py:65-74](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L74)

### Automatic Token Refresh on 401
- On 401 Unauthorized:
  - Invalidate cached SAT via `refresh_auth(identity_id)`.
  - Fetch a new token from the provider.
  - Retry the request exactly once with the new token.
- Observability:
  - `on_auth_error` callback receives the identity ID when invalidation occurs.

```mermaid
sequenceDiagram
participant Client as "ForwardClient"
participant Provider as "Token Provider"
participant Server as "Qoder Forward API"
Client->>Server : Request with old SAT
Server-->>Client : 401 Unauthorized
Client->>Provider : Invalidate and fetch new SAT
Client->>Server : Retry with new SAT
Server-->>Client : Success or error
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [test_forward_client.py:77-88](file://b3-qoder-backend/tests/unit/test_forward_client.py#L77-L88)

**Section sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [test_forward_client.py:77-88](file://b3-qoder-backend/tests/unit/test_forward_client.py#L77-L88)

### Concrete Usage Examples

#### Create a Session
- Parameters:
  - `identity_id`: String identifier for the identity.
  - `template_id`: String identifier for the template.
  - `budget`: Optional integer budget.
  - `file_ids`: Optional list of file IDs to bind as resources.
  - `idempotency_key`: Required unique key for idempotent creation.
- Example call pattern:
  - Invoke `create_session(identity_id="idn_1", template_id="tmpl_1", budget=500, idempotency_key="sess-wa_123-1")`.
  - Returns the created session ID.

**Section sources**
- [client.py:143-164](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L164)
- [test_forward_client.py:44-62](file://b3-qoder-backend/tests/unit/test_forward_client.py#L44-L62)

#### Upload a File
- Parameters:
  - `identity_id`: String identifier for the identity.
  - `content`: Bytes of the file content.
  - `filename`: String filename.
  - `content_type`: Optional MIME type; defaults to `application/octet-stream`.
  - `idempotency_key`: Optional key for idempotent uploads.
- Validation:
  - Content length must not exceed 500 MiB; otherwise raises `ForwardError`.
- Example call pattern:
  - Invoke `upload_file(identity_id="idn_1", content=b"data", filename="example.bin")`.
  - Returns the uploaded file ID.

**Section sources**
- [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- [test_files.py:72-93](file://b3-qoder-backend/tests/unit/test_files.py#L72-L93)

#### Submit an Event
- Parameters:
  - `identity_id`: String identifier for the identity.
  - `session_id`: String identifier for the session.
  - `event_type`: String event type (e.g., `user.message`).
  - `payload`: Dictionary payload merged into the event object.
  - `idempotency_key`: Required unique key for idempotent submission.
- Example call pattern:
  - Invoke `submit_event(identity_id="idn_1", session_id="s1", event_type="user.message", payload={"content": [{"type": "text", "text": "hello"}]}, idempotency_key="msg-1")`.
  - Returns a list of created event IDs.

**Section sources**
- [client.py:221-241](file://b3-qoder-backend/src/b3_backend/forward/client.py#L221-L241)
- [test_forward_client.py:91-108](file://b3-qoder-backend/tests/unit/test_forward_client.py#L91-L108)

#### List Events
- Parameters:
  - `identity_id`: String identifier for the identity.
  - `session_id`: String identifier for the session.
  - `after_id`: Optional cursor for pagination.
- Example call pattern:
  - Invoke `list_events(identity_id="idn_1", session_id="s1", after_id="evt_1")`.
  - Returns a list of `Event` objects.

**Section sources**
- [client.py:243-255](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L255)
- [test_forward_client.py:142-160](file://b3-qoder-backend/tests/unit/test_forward_client.py#L142-L160)

### Error Handling Patterns
- Use try/except blocks around client methods to catch typed exceptions:
  - `SessionBusyError`: Queue the operation and retry after the session becomes idle.
  - `IdentityDisabledError`: Surface the error and stop further attempts for the current turn.
  - `BudgetExceededError`: Prompt the user to increase credits or adjust budget.
  - `ForwardError`: Log and handle generic failures.
- Inspect `status_code` and `code` attributes on exceptions for detailed diagnostics.

**Section sources**
- [client.py:33-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L50)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)
- [test_forward_client.py:111-139](file://b3-qoder-backend/tests/unit/test_forward_client.py#L111-L139)

## Dependency Analysis
The client depends on:
- `httpx.AsyncClient` for asynchronous HTTP transport.
- `httpx_sse.EventSource` and `aconnect_sse` for Server-Sent Events streaming.
- `b3_backend.forward.events.Event` for structured event parsing.

External integration points:
- Application startup constructs the client with an `httpx.AsyncClient`, a token provider, base URL, and optional callbacks.
- Admin API uses the client for file uploads, mapping `ForwardError` to HTTP 502 responses.

```mermaid
graph LR
App["app.py"] --> Client["ForwardClient"]
Admin["http_api/admin.py"] --> Client
Client --> HTTPX["httpx.AsyncClient"]
Client --> SSE["httpx_sse"]
Client --> Events["forward/events.Event"]
```

**Diagram sources**
- [app.py:97-105](file://b3-qoder-backend/src/b3_backend/app.py#L97-L105)
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)
- [client.py:23-27](file://b3-qoder-backend/src/b3_backend/forward/client.py#L23-L27)

**Section sources**
- [client.py:23-27](file://b3-qoder-backend/src/b3_backend/forward/client.py#L23-L27)
- [app.py:97-105](file://b3-qoder-backend/src/b3_backend/app.py#L97-L105)
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)

## Performance Considerations
- Connection Pooling:
  - Reuse a single `httpx.AsyncClient` instance across requests to benefit from connection pooling and reduce TCP/TLS overhead.
- Retry Delays:
  - Tune `retry_delays` to balance responsiveness and server load; shorter delays improve latency but may increase contention.
- Upload Limits:
  - Enforce 500 MiB limit locally to avoid unnecessary network transfers.
- Streaming:
  - Use the SSE stream endpoint for real-time deltas instead of polling event history where possible.
- Token Caching:
  - Cache SATs per identity and invalidate only on 401 to minimize token acquisition overhead.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Rate Limiting (429):
  - Observe retry behavior and backoff delays; ensure idempotency keys are stable across retries.
- Server Errors (5xx):
  - Verify retry configuration and monitor upstream service health.
- Authentication Failures (401):
  - Confirm token provider returns valid tokens; check `on_auth_error` callback logs for invalidation events.
- Session Busy (409):
  - Implement per-session serial queues and retry after idle status.
- Identity Disabled (409 identity_disabled):
  - Treat as terminal for the turn; surface error to users or admin workflows.
- Budget Exceeded (400 budget):
  - Prompt users to increase credits; update session budget accordingly.

Debugging techniques:
- Enable logging for the client module to capture request/response details.
- Inspect exception attributes (`status_code`, `code`) for precise error classification.
- Validate request payloads and headers using test mocks similar to existing unit tests.

**Section sources**
- [client.py:33-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L50)
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [test_forward_client.py:65-139](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L139)

## Conclusion
The `ForwardClient` provides a robust, typed, and configurable REST API client for interacting with the Qoder Forward service. It enforces idempotency, handles transient failures with exponential backoff, automatically refreshes tokens on 401, and classifies errors into actionable exceptions. By following the documented schemas, validation rules, and error handling patterns, callers can build reliable integrations for sessions, file uploads, event submissions, and event listings.

[No sources needed since this section summarizes without analyzing specific files]
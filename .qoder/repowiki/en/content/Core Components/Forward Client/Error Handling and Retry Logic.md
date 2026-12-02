# Error Handling and Retry Logic

<cite>
**Referenced Files in This Document**
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [test_forward_client.py](file://b3-qoder-backend/tests/unit/test_forward_client.py)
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
This document explains the error handling and retry mechanisms implemented by ForwardClient, which is the HTTP/SSE client used to interact with the Qoder Forward API. It covers:
- The custom exception hierarchy for business-specific errors
- Automatic token refresh on 401 responses
- Retry strategy with exponential backoff delays (1s, 2s, 4s), maximum attempts, and idempotency key preservation
- Error code extraction from response bodies and classification into domain exceptions
- Integration points with turn processing, timeouts, and graceful degradation strategies
- Practical examples for handling different error scenarios, implementing circuit breaker patterns, and logging strategies

## Project Structure
ForwardClient lives under the forward module alongside event definitions and turn orchestration. The relevant files are:
- ForwardClient implementation and exception types: [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- Event model constants and dataclass: [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- Turn service that uses ForwardClient and enforces timeouts: [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- Unit tests validating retry, auth refresh, and error mapping: [test_forward_client.py](file://b3-qoder-backend/tests/unit/test_forward_client.py)

```mermaid
graph TB
subgraph "Forward Module"
Client["ForwardClient<br/>HTTP + SSE client"]
Events["Event model<br/>constants + dataclass"]
Turn["TurnService<br/>orchestration + timeout"]
end
Client --> Events
Turn --> Client
```

**Diagram sources**
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [turn.py:158-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L158-L187)

**Section sources**
- [client.py:1-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L271)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [turn.py:158-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L158-L187)

## Core Components
- Custom exception hierarchy:
  - ForwardError: base exception carrying status_code and code
  - SessionBusyError: maps to 409 conflict while a session is processing
  - IdentityDisabledError: terminal 409 identity_disabled
  - BudgetExceededError: terminal 400 budget exceeded
- ForwardClient:
  - Handles authentication via token_provider
  - Implements automatic 401 refresh and retry once
  - Implements retry loop for 429/5xx with exponential backoff
  - Preserves Idempotency-Key across retries
  - Classifies errors using response body codes
- Event model:
  - Typed event structure consumed by higher layers

Key responsibilities:
- Request lifecycle: build headers, attach idempotency keys, handle auth refresh, retry transient failures
- Error classification: map HTTP status and body codes to specific exceptions
- SSE streaming: provide an async context manager for event deltas

**Section sources**
- [client.py:33-63](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L63)
- [client.py:76-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L141)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

## Architecture Overview
The following sequence diagram shows how ForwardClient processes a request, handles authentication, retries transient errors, and classifies business errors.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Client as "ForwardClient"
participant Token as "Token Provider"
participant API as "Qoder Forward API"
Caller->>Client : create_session(..., idempotency_key)
Client->>Token : get_token(identity_id)
Token-->>Client : Bearer token
Client->>API : POST /sessions {idempotency-key}
alt 401 Unauthorized
API-->>Client : 401
Client->>Token : invalidate + re-fetch token
Client->>API : retry POST /sessions (same key)
else 429 Too Many Requests or 5xx
API-->>Client : 429/5xx
Client->>Client : sleep(backoff[attempt])
Client->>API : retry POST /sessions (same key)
else Success
API-->>Client : 200/201 {id}
Client-->>Caller : session_id
else Business Error
API-->>Client : 409/400 with code
Client-->>Caller : SessionBusyError/IdentityDisabledError/BudgetExceededError
end
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [client.py:143-164](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L164)

## Detailed Component Analysis

### Exception Hierarchy and Error Classification
ForwardClient defines a small but expressive exception hierarchy:
- ForwardError: base exception with optional status_code and code fields
- SessionBusyError: indicates a 409 conflict where the session is busy; callers should queue and retry after idle
- IdentityDisabledError: indicates a terminal 409 identity_disabled condition; do not retry
- BudgetExceededError: indicates a terminal 400 budget exceeded condition; caller should top up credits

Error code extraction:
- _error_code parses JSON responses and looks for nested error.code or top-level code
- _error builds a message including context, HTTP status, and extracted code
- Mapping rules:
  - 409 + code == "identity_disabled" -> IdentityDisabledError
  - 409 (other) -> SessionBusyError
  - 400 + code containing "budget" -> BudgetExceededError
  - Otherwise -> ForwardError

```mermaid
flowchart TD
Start(["Response Received"]) --> ParseCode["Extract error code from body"]
ParseCode --> Check409{"Status 409?"}
Check409 --> |Yes| CheckIdentityDisabled{"code == 'identity_disabled'?"}
CheckIdentityDisabled --> |Yes| RaiseIdentity["Raise IdentityDisabledError"]
CheckIdentityDisabled --> |No| RaiseBusy["Raise SessionBusyError"]
Check409 --> |No| Check400{"Status 400 and code contains 'budget'?"}
Check400 --> |Yes| RaiseBudget["Raise BudgetExceededError"]
Check400 --> |No| RaiseBase["Raise ForwardError"]
```

**Diagram sources**
- [client.py:52-63](file://b3-qoder-backend/src/b3_backend/forward/client.py#L52-L63)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)

**Section sources**
- [client.py:33-63](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L63)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)

### Retry Strategy and Exponential Backoff
Retry behavior is implemented in the internal _request method:
- Retries on 429 and any 5xx responses
- Uses configured retry_delays tuple with default values (1.0, 2.0, 4.0) seconds
- Maximum number of retries equals the length of retry_delays
- Sleeps for delay[attempt] before each retry
- Preserves the same Idempotency-Key header across all retries
- On 401, invalidates cached token via refresh_auth and retries exactly once with a fresh token

```mermaid
flowchart TD
Enter(["_request(method, path, ...)"]) --> BuildHeaders["Build Authorization + Idempotency-Key"]
BuildHeaders --> SendReq["Send HTTP request"]
SendReq --> StatusCheck{"Status 401?"}
StatusCheck --> |Yes & not refreshed| RefreshAuth["refresh_auth() + re-fetch token"]
RefreshAuth --> RetryOnce["Retry once with new token"]
RetryOnce --> SendReq
StatusCheck --> |No| TransientCheck{"Status 429 or >= 500 and attempt < len(delays)?"}
TransientCheck --> |Yes| SleepDelay["sleep(retry_delays[attempt])"]
SleepDelay --> IncrementAttempt["attempt += 1"]
IncrementAttempt --> SendReq
TransientCheck --> |No| ReturnResp["Return response"]
```

**Diagram sources**
- [client.py:97-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L130)

**Section sources**
- [client.py:97-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L130)

### Automatic Token Refresh on 401
- When a 401 is received, ForwardClient calls refresh_auth(identity_id)
- refresh_auth invokes the provided on_auth_error callback if present, allowing token caches to be invalidated
- A new token is fetched via token_provider and the request is retried once
- Tests verify that invalidation is recorded and that two tokens are used (initial and refreshed)

```mermaid
sequenceDiagram
participant Client as "ForwardClient"
participant Callback as "on_auth_error"
participant Token as "Token Provider"
participant API as "Qoder Forward API"
Client->>API : Request
API-->>Client : 401
Client->>Callback : on_auth_error(identity_id)
Client->>Token : fetch new token
Client->>API : retry request with new token
```

**Diagram sources**
- [client.py:92-96](file://b3-qoder-backend/src/b3_backend/forward/client.py#L92-L96)
- [client.py:119-123](file://b3-qoder-backend/src/b3_backend/forward/client.py#L119-L123)
- [test_forward_client.py:77-88](file://b3-qoder-backend/tests/unit/test_forward_client.py#L77-L88)

**Section sources**
- [client.py:92-96](file://b3-qoder-backend/src/b3_backend/forward/client.py#L92-L96)
- [client.py:119-123](file://b3-qoder-backend/src/b3_backend/forward/client.py#L119-L123)
- [test_forward_client.py:77-88](file://b3-qoder-backend/tests/unit/test_forward_client.py#L77-L88)

### Idempotency Key Preservation Across Retries
- All mutating operations pass an idempotency_key to _request
- _request attaches the Idempotency-Key header when provided
- Retries preserve the same key, ensuring server-side deduplication
- Tests assert that even after 429 retries, the same key is sent

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Client as "ForwardClient"
participant API as "Qoder Forward API"
Caller->>Client : create_session(idempotency_key="k1")
Client->>API : POST /sessions {Idempotency-Key : k1}
API-->>Client : 429
Client->>API : retry POST /sessions {Idempotency-Key : k1}
API-->>Client : 200 {id}
```

**Diagram sources**
- [client.py:143-164](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L164)
- [client.py:97-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L130)
- [test_forward_client.py:65-74](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L74)

**Section sources**
- [client.py:143-164](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L164)
- [test_forward_client.py:65-74](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L74)

### Business-Specific Error Scenarios and Handling Examples
- SessionBusyError (409):
  - Use case: session is currently processing a turn
  - Recommended handling: enqueue the operation and retry after receiving session.status_idle
- IdentityDisabledError (409 identity_disabled):
  - Use case: identity is disabled
  - Recommended handling: treat as terminal; surface to user; do not retry
- BudgetExceededError (400 with budget-related code):
  - Use case: session credits exhausted
  - Recommended handling: prompt user to increase budget; do not retry

Tests validate these mappings:
- 409 without identity_disabled -> SessionBusyError
- 409 with identity_disabled -> IdentityDisabledError
- 400 with budget code -> BudgetExceededError

**Section sources**
- [client.py:40-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L40-L50)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)
- [test_forward_client.py:111-139](file://b3-qoder-backend/tests/unit/test_forward_client.py#L111-L139)

### SSE Streaming and Event Processing
- stream provides an async context manager for SSE events
- Attaches Authorization and optional Last-Event-ID headers
- Subscribes to agent.message deltas via query parameter
- list_events supports gap recovery by fetching history after a given event ID

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Client as "ForwardClient"
participant API as "Qoder Forward API"
Caller->>Client : stream(identity_id, session_id, last_event_id?)
Client->>API : GET /sessions/{id}/events/stream?event_deltas[]=agent.message
API-->>Client : SSE events
Client-->>Caller : AsyncIterator[EventSource]
```

**Diagram sources**
- [client.py:257-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L257-L271)

**Section sources**
- [client.py:257-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L257-L271)

### Timeout Configuration and Graceful Degradation
- TurnService wraps ForwardClient usage and enforces a per-turn timeout
- If the collector does not complete within forward_turn_timeout_seconds, a ForwardError is raised indicating timeout
- Finally block ensures graceful shutdown: consumer.stop(), bounded wait for task completion, cancellation if needed

```mermaid
flowchart TD
Start(["Start Turn"]) --> RunConsumer["Run SSE consumer"]
RunConsumer --> WaitDone["Wait for collector.done(timeout)"]
WaitDone --> Done{"Completed in time?"}
Done --> |Yes| ReturnText["Return collected text"]
Done --> |No| RaiseTimeout["Raise ForwardError('timed out')"]
RaiseTimeout --> Cleanup["consumer.stop() + graceful task stop"]
ReturnText --> Cleanup
```

**Diagram sources**
- [turn.py:158-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L158-L187)

**Section sources**
- [turn.py:158-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L158-L187)

## Dependency Analysis
ForwardClient depends on:
- httpx.AsyncClient for HTTP requests
- httpx_sse.EventSource for SSE streaming
- Token provider callable for dynamic authentication
- Optional on_auth_error callback for cache invalidation
- Event model for structured event parsing

```mermaid
classDiagram
class ForwardClient {
-httpx.AsyncClient _http
-Callable token_provider
-str _base
-Callable on_auth_error
-tuple retry_delays
+refresh_auth(identity_id) void
+create_session(...) str
+upload_file(...) str
+create_realtime_conversation(...) str
+submit_event(...) str[]
+list_events(...) Event[]
+stream(...) AsyncIterator
}
class ForwardError {
+int status_code
+string code
}
class SessionBusyError
class IdentityDisabledError
class BudgetExceededError
class Event {
+string id
+string type
+string session_id
+string processed_at
+dict data
}
ForwardClient --> Event : "parses"
SessionBusyError --|> ForwardError
IdentityDisabledError --|> ForwardError
BudgetExceededError --|> ForwardError
```

**Diagram sources**
- [client.py:33-63](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L63)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

**Section sources**
- [client.py:33-63](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L63)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [events.py:19-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L19-L29)

## Performance Considerations
- Retry backoff:
  - Default delays are (1.0, 2.0, 4.0) seconds; adjust based on external service SLAs
  - Maximum retries equal the number of configured delays
- Connection pool management:
  - ForwardClient uses a shared httpx.AsyncClient; ensure proper configuration of connection limits and keep-alive settings at the client level
- Upload size limit:
  - MAX_UPLOAD_BYTES enforces a hard 500 MiB limit for file uploads to prevent oversized payloads
- Timeouts:
  - Per-turn timeout enforced by TurnService prevents long-running turns from blocking resources
- Streaming efficiency:
  - SSE streaming avoids polling and reduces latency for real-time deltas

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and diagnostics:
- Frequent 401 responses:
  - Verify token_provider returns valid tokens and that on_auth_error invalidates caches
  - Confirm refresh_auth is invoked and a new token is used on retry
- Repeated 429/5xx:
  - Increase retry_delays or reduce concurrency; check external service health
  - Ensure Idempotency-Key is stable across retries to avoid duplicate mutations
- SessionBusyError:
  - Implement a per-session serial queue; retry only after session.status_idle
- IdentityDisabledError:
  - Treat as terminal; notify users and disable further operations for the identity
- BudgetExceededError:
  - Prompt users to increase credits; do not retry until budget is updated
- Turn timeouts:
  - Inspect forward_turn_timeout_seconds; consider increasing if legitimate workloads exceed defaults
  - Review SSE consumer behavior and event collection logic

Logging recommendations:
- Log request context (method, path, identity_id, session_id)
- Log extracted error codes and status codes for downstream analysis
- Record retry attempts and backoff durations
- Emit metrics for 401/429/5xx rates and retry counts

**Section sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [turn.py:158-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L158-L187)

## Conclusion
ForwardClient centralizes robust error handling and retry logic for interacting with the Qoder Forward API. Its design:
- Provides clear, typed exceptions for business-specific conditions
- Automatically refreshes authentication on 401 and retries once
- Applies exponential backoff for transient failures while preserving idempotency keys
- Integrates cleanly with turn orchestration and SSE streaming
Operational teams can rely on these mechanisms to build resilient integrations, implement circuit breakers at higher layers, and apply targeted logging and metrics for troubleshooting external service failures.

[No sources needed since this section summarizes without analyzing specific files]
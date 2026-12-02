# Testing Strategy

<cite>
**Referenced Files in This Document**
- [pyproject.toml](file://b3-qoder-backend/pyproject.toml)
- [conftest.py](file://b3-qoder-backend/tests/conftest.py)
- [test_token_manager.py](file://b3-qoder-backend/tests/unit/test_token_manager.py)
- [test_forward_client.py](file://b3-qoder-backend/tests/unit/test_forward_client.py)
- [test_sse_consumer.py](file://b3-qoder-backend/tests/unit/test_sse_consumer.py)
- [test_turn_service.py](file://b3-qoder-backend/tests/unit/test_turn_service.py)
- [test_whatsapp_adapter.py](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py)
- [test_db_pragmas.py](file://b3-qoder-backend/tests/unit/test_db_pragmas.py)
- [test_dedup_repo.py](file://b3-qoder-backend/tests/unit/test_dedup_repo.py)
- [test_auth.py](file://b3-qoder-backend/tests/unit/test_auth.py)
- [test_qoder_tokens.py](file://b3-qoder-backend/tests/contract/test_qoder_tokens.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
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
This document describes the testing strategy for the B3 Networks Qoder Integration Backend. It covers the pytest and asyncio setup, test organization across unit and contract lanes, fixture management for configuration and database access, mocking strategies for external services (Qoder API and WhatsApp), data management patterns, async operation testing, error handling scenarios, performance considerations, continuous integration guidance, coverage expectations, quality gates, and best practices for reliability in distributed systems.

## Project Structure
The test suite is organized under tests with a clear separation:
- Unit tests: fast, deterministic, network-free, using respx to mock HTTP calls and in-memory SQLite for persistence.
- Contract tests: opt-in, hitting real Qoder endpoints when enabled via environment variables.

```mermaid
graph TB
subgraph "Tests"
U["tests/unit"]
C["tests/contract"]
CF["tests/conftest.py"]
end
subgraph "Application"
A1["b3_backend/tokens/manager.py"]
A2["b3_backend/forward/client.py"]
A3["b3_backend/forward/sse.py"]
A4["b3_backend/forward/turn.py"]
A5["b3_backend/telecom/adapter.py"]
A6["b3_backend/store/db.py"]
end
U --> A1
U --> A2
U --> A3
U --> A4
U --> A5
U --> A6
C --> A1
```

**Diagram sources**
- [conftest.py:11-52](file://b3-qoder-backend/tests/conftest.py#L11-L52)
- [test_token_manager.py:1-134](file://b3-qoder-backend/tests/unit/test_token_manager.py#L1-L134)
- [test_forward_client.py:1-160](file://b3-qoder-backend/tests/unit/test_forward_client.py#L1-L160)
- [test_sse_consumer.py:1-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L1-L210)
- [test_turn_service.py:1-335](file://b3-qoder-backend/tests/unit/test_turn_service.py#L1-L335)
- [test_whatsapp_adapter.py:1-286](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L1-L286)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

**Section sources**
- [pyproject.toml:43-50](file://b3-qoder-backend/pyproject.toml#L43-L50)
- [conftest.py:11-52](file://b3-qoder-backend/tests/conftest.py#L11-L52)

## Core Components
- Test runner and asyncio: pytest with pytest-asyncio configured for automatic async test discovery and function-scoped event loops.
- External HTTP mocking: respx used extensively to intercept httpx calls to Qoder APIs and internal services.
- Database fixtures: an in-memory SQLite engine with StaticPool, session maker, and a reusable db_session fixture.
- Settings fixture: provides a minimal Settings instance with test values and an in-memory database URL.
- Opt-in lanes: contract and chaos markers are skipped by default; they require explicit environment flags.

Key responsibilities:
- Unit tests validate component behavior, error mapping, retry logic, idempotency, and state transitions.
- Contract tests validate request/response shapes against live Qoder endpoints.
- DB-related tests verify engine pragmas and repository semantics like deduplication and lease recovery.

**Section sources**
- [pyproject.toml:27-50](file://b3-qoder-backend/pyproject.toml#L27-L50)
- [conftest.py:22-52](file://b3-qoder-backend/tests/conftest.py#L22-L52)
- [test_db_pragmas.py:1-18](file://b3-qoder-backend/tests/unit/test_db_pragmas.py#L1-L18)

## Architecture Overview
The backend integrates several components that are exercised by tests:
- TokenManager manages short-lived tokens for admin and identity scopes, caching and refreshing as needed.
- ForwardClient implements REST interactions with Qoder’s forward API, including retries, idempotency keys, and error mapping.
- SseConsumer streams events from Qoder, persists cursor state, deduplicates events, and handles reconnection and auth refresh.
- TurnService orchestrates identity/session mapping, silence windows, custom tool execution, and outbox publishing.
- TelecomAdapter coordinates per-conversation concurrency, session reuse, keep-alive, retries, and outreach callbacks.

```mermaid
sequenceDiagram
participant WA as "WhatsApp Adapter"
participant TS as "TurnService"
participant FC as "ForwardClient"
participant TM as "TokenManager"
participant Q as "Qoder API"
WA->>TS : run_turn(external_id, conversation, text, message_id)
TS->>FC : create_session / submit_event
FC->>TM : get token (identity or admin)
TM-->>FC : access token
FC->>Q : HTTP call (Bearer + idempotency-key)
Q-->>FC : response or error
FC-->>TS : result or mapped exception
TS-->>WA : reply text
```

**Diagram sources**
- [test_turn_service.py:57-88](file://b3-qoder-backend/tests/unit/test_turn_service.py#L57-L88)
- [test_forward_client.py:34-41](file://b3-qoder-backend/tests/unit/test_forward_client.py#L34-L41)
- [test_token_manager.py:30-46](file://b3-qoder-backend/tests/unit/test_token_manager.py#L30-L46)

## Detailed Component Analysis

### Token Manager Tests
Focus areas:
- Admin SAT exchange and caching.
- Near-expiry refresh behavior.
- Error propagation on authentication failures.
- Identity SAT issuance with SA key usage and metadata recording without persisting secrets.
- Invalidation forcing reissue.

Mocking strategy:
- respx mocks Qoder endpoints for token exchange and identity token issuance.
- A lightweight DictSecrets provider supplies the service account key.

```mermaid
flowchart TD
Start(["admin_sat()"]) --> CheckCache{"Cached valid?"}
CheckCache --> |Yes| ReturnCached["Return cached token"]
CheckCache --> |No| Exchange["POST /serviceToken/exchange"]
Exchange --> Success{"HTTP 200?"}
Success --> |Yes| CacheAndReturn["Cache token<br/>Return token"]
Success --> |No| RaiseError["Raise TokenError"]
```

**Diagram sources**
- [test_token_manager.py:30-70](file://b3-qoder-backend/tests/unit/test_token_manager.py#L30-L70)

**Section sources**
- [test_token_manager.py:1-134](file://b3-qoder-backend/tests/unit/test_token_manager.py#L1-L134)

### Forward Client Tests
Focus areas:
- Correct request bodies, headers (authorization, idempotency-key).
- Retry on rate limiting with same idempotency key.
- 401 triggers token invalidation and one retry.
- Event submission wraps payloads and maps HTTP codes to domain errors (session busy, identity disabled, budget exceeded).
- Event listing with pagination parameters and model parsing.

Mocking strategy:
- respx routes for sessions and events endpoints.
- FakeTokens callable simulates token acquisition and invalidation hooks.

```mermaid
sequenceDiagram
participant FC as "ForwardClient"
participant Tokens as "FakeTokens"
participant Q as "Qoder API"
FC->>Tokens : __call__(identity_id)
Tokens-->>FC : "sat-N"
FC->>Q : POST /sessions (Authorization, Idempotency-Key)
alt 429 Too Many Requests
Q-->>FC : 429
FC->>Q : Retry with same Idempotency-Key
else 401 Unauthorized
Q-->>FC : 401
FC->>Tokens : invalidate(identity_id)
FC->>Tokens : __call__(identity_id)
FC->>Q : Retry with new token
else Success
Q-->>FC : 200 {id}
end
```

**Diagram sources**
- [test_forward_client.py:44-89](file://b3-qoder-backend/tests/unit/test_forward_client.py#L44-L89)

**Section sources**
- [test_forward_client.py:1-160](file://b3-qoder-backend/tests/unit/test_forward_client.py#L1-L160)

### SSE Consumer Tests
Focus areas:
- Ordered processing and persistence of cursor and dedup records.
- Premature EOF recovery with last-event-id replay.
- 401 handling: refresh identity SAT and reconnect.
- Skipping already done events on replay.
- Handler failure releasing lease and retrying.

Mocking strategy:
- respx mocks stream and events endpoints.
- Uses shared FakeTokens and settings/fixtures from other unit tests.

```mermaid
flowchart TD
Start(["SseConsumer.run(idn, session)"]) --> Connect["GET /events/stream"]
Connect --> Events["Parse SSE events"]
Events --> DedupCheck{"Dedup status 'done'?"}
DedupCheck --> |Yes| Skip["Skip event"]
DedupCheck --> |No| Handle["Invoke handler(event)"]
Handle --> Persist["Persist cursor + mark done"]
Persist --> Next["Next event"]
Connect --> |EOF| Reconnect["Reconnect with last-event-id"]
Connect --> |401| Refresh["Refresh identity SAT"]
Refresh --> Reconnect
```

**Diagram sources**
- [test_sse_consumer.py:69-158](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L69-L158)

**Section sources**
- [test_sse_consumer.py:1-210](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L1-L210)

### Turn Service Tests
Focus areas:
- New conversation lifecycle: identity creation, template selection, session creation, streaming events, and reply aggregation.
- Active session reuse within silence window.
- Silence window rollover archiving old sessions.
- Timeout handling raising domain errors.
- Custom tool execution inside turn: business client call, posting user.custom_tool_result, and final agent message.
- Outreach tool callback invoked inside turn with correct scoping.

Mocking strategy:
- respx mocks identities, templates, sessions, events, and stream endpoints.
- BusinessClient and OutboxRepo injected for tool execution and side effects.

```mermaid
sequenceDiagram
participant TS as "TurnService"
participant AC as "AdminClient"
participant FC as "ForwardClient"
participant MC as "MappingRepo"
participant DR as "DedupRepo"
participant CR as "CursorRepo"
participant BC as "BusinessClient"
participant OR as "OutboxRepo"
participant Q as "Qoder API"
TS->>AC : ensure identity/template/session
TS->>FC : submit user.message (idempotency-key)
FC->>Q : POST /sessions/{id}/events
Q-->>FC : 200
TS->>Q : GET /sessions/{id}/events/stream
Q-->>TS : SSE events
alt requires_action
TS->>BC : lookup_order(customer_id)
BC-->>TS : order data
TS->>FC : post user.custom_tool_result
end
TS->>MC : save mappings
TS->>DR : mark done
TS->>CR : update cursor
TS-->>Caller : aggregated reply
```

**Diagram sources**
- [test_turn_service.py:106-149](file://b3-qoder-backend/tests/unit/test_turn_service.py#L106-L149)
- [test_turn_service.py:230-283](file://b3-qoder-backend/tests/unit/test_turn_service.py#L230-L283)

**Section sources**
- [test_turn_service.py:1-335](file://b3-qoder-backend/tests/unit/test_turn_service.py#L1-L335)

### WhatsApp Adapter Tests
Focus areas:
- Per-conversation concurrency without head-of-line blocking.
- Serializing turns within the same conversation.
- Session reuse, participant echo, and conversation echoing.
- Anonymous participants receiving fresh session IDs.
- Keep-alive context around turn execution.
- Outreach callback sending messages back to caller’s conversation with tool key.
- Retryable send failures resend with same client_msg_id; terminal failures release lease for redelivery.
- Redelivery idempotency ensures single processing.
- Ignoring non-text payloads and non-WA networks.

Mocking strategy:
- FakeTurn stands in for TurnService with optional blocking gates.
- FakeSession tracks sent messages and keep-alive lifecycle.
- FakeSm emulates SDK session manager and incoming message routing.

```mermaid
flowchart TD
Start(["IncomingMessage"]) --> Route["Per-conversation gate"]
Route --> Concurrency{"Same conversation?"}
Concurrency --> |No| Parallel["Run concurrently"]
Concurrency --> |Yes| Serialize["Serialize turns"]
Parallel --> KeepAlive["Enter keep_alive()"]
Serialize --> KeepAlive
KeepAlive --> Turn["run_turn(...)"]
Turn --> Send["send_message(..., client_msg_id, conversation)"]
Send --> Retry{"Retryable error?"}
Retry --> |Yes| Resend["Resend same client_msg_id"]
Retry --> |No| Done["Mark done or release lease"]
```

**Diagram sources**
- [test_whatsapp_adapter.py:132-164](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L132-L164)
- [test_whatsapp_adapter.py:230-261](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L230-L261)

**Section sources**
- [test_whatsapp_adapter.py:1-286](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L1-L286)

### Database and Repository Tests
Focus areas:
- SQLite engine applies WAL mode and busy_timeout automatically for file-backed databases.
- DedupRepo supports fresh claims, inflight skipping, done rejection, stale lease recovery, release allowing immediate retry, reset preserving done states, and independent kinds.

```mermaid
flowchart TD
Claim["claim(kind, key)"] --> Exists{"Exists and not done?"}
Exists --> |No| False["Return False"]
Exists --> |Yes| Insert["Insert/Update row<br/>updated_at = now"]
Insert --> True["Return True"]
True --> Release["release(kind, key)"]
Release --> Reset["reset_processing()"]
Reset --> DoneCheck{"Status == 'done'?"}
DoneCheck --> |Yes| KeepDone["Keep done"]
DoneCheck --> |No| Reclaim["Allow claim again"]
```

**Diagram sources**
- [test_dedup_repo.py:11-65](file://b3-qoder-backend/tests/unit/test_dedup_repo.py#L11-L65)

**Section sources**
- [test_db_pragmas.py:1-18](file://b3-qoder-backend/tests/unit/test_db_pragmas.py#L1-L18)
- [test_dedup_repo.py:1-65](file://b3-qoder-backend/tests/unit/test_dedup_repo.py#L1-L65)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

### Authentication Tests
Focus areas:
- BearerAuthASGI rejects missing, wrong, and wrong-scheme tokens.
- Valid bearer token passes through to underlying app.

Mocking strategy:
- ASGI transport via httpx.ASGITransport to exercise middleware-like behavior.

**Section sources**
- [test_auth.py:1-52](file://b3-qoder-backend/tests/unit/test_auth.py#L1-L52)

### Contract Tests
Focus areas:
- Real-endpoint validation for admin SAT exchange and identity SAT issuance.
- Skipped unless RUN_CONTRACT=1 and required credentials are set.

Usage pattern:
- Environment-driven enablement and skip conditions.

**Section sources**
- [test_qoder_tokens.py:1-46](file://b3-qoder-backend/tests/contract/test_qoder_tokens.py#L1-L46)

## Dependency Analysis
External dependencies and their roles in tests:
- pytest and pytest-asyncio: test framework and async support.
- respx: HTTP mocking layer over httpx.
- SQLAlchemy async engine/sessionmaker: in-memory SQLite for deterministic DB tests.
- FastAPI/Uvicorn/websockets/httpx-sse: runtime dependencies exercised indirectly by components under test.

```mermaid
graph LR
PyTest["pytest + pytest-asyncio"] --> Tests["Unit & Contract Tests"]
Respx["respx"] --> Tests
SQLA["SQLAlchemy Async"] --> Tests
HTTPX["httpx"] --> Tests
App["Backend Components"] --> Tests
```

**Diagram sources**
- [pyproject.toml:27-50](file://b3-qoder-backend/pyproject.toml#L27-L50)

**Section sources**
- [pyproject.toml:27-50](file://b3-qoder-backend/pyproject.toml#L27-L50)

## Performance Considerations
- Use in-memory SQLite with StaticPool for fast, isolated DB tests.
- Avoid heavy I/O in unit tests; rely on respx to eliminate network latency.
- For concurrency tests, use small timeouts and controlled blocking gates to prevent flakiness.
- Prefer deterministic assertions over timing-sensitive checks; where necessary, assert counts and state rather than exact timestamps.
- When measuring performance, isolate hot paths (e.g., SSE consumer loop) and avoid unrelated overhead.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Contract tests failing due to missing credentials: ensure RUN_CONTRACT=1 and QODER_SA_KEY are set; optionally QODER_TEST_IDENTITY_ID for identity flows.
- Flaky async tests: use consumer.stop() and graceful task cancellation patterns to avoid poisoning shared connections.
- Database lock contention: confirm SQLite WAL and busy_timeout are applied; use tmp_path-based files for isolation.
- Unexpected retries: verify idempotency keys are stable across retries and that 401 handlers trigger token invalidation before retry.
- WhatsApp adapter ordering: ensure per-conversation gating prevents head-of-line blocking while serializing within the same conversation.

**Section sources**
- [test_qoder_tokens.py:1-46](file://b3-qoder-backend/tests/contract/test_qoder_tokens.py#L1-L46)
- [test_sse_consumer.py:53-67](file://b3-qoder-backend/tests/unit/test_sse_consumer.py#L53-L67)
- [test_db_pragmas.py:1-18](file://b3-qoder-backend/tests/unit/test_db_pragmas.py#L1-L18)
- [test_forward_client.py:65-89](file://b3-qoder-backend/tests/unit/test_forward_client.py#L65-L89)
- [test_whatsapp_adapter.py:132-164](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L132-L164)

## Conclusion
The test suite combines robust unit tests with selective contract tests to cover critical paths: token management, Qoder API interactions, SSE event consumption, turn orchestration, and WhatsApp adapter behavior. The strategy emphasizes deterministic mocks, in-memory databases, and careful async handling to maintain reliability. By following the patterns outlined here—clear lane separation, targeted mocking, and rigorous error-path coverage—the team can sustain high confidence in the system’s correctness and resilience.

[No sources needed since this section summarizes without analyzing specific files]
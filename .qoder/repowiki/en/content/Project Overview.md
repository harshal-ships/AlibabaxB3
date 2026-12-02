# Project Overview

<cite>
**Referenced Files in This Document**
- [pyproject.toml](file://b3-qoder-backend/pyproject.toml)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/__main__.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [adapter.py](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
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
B3 Networks Qoder Integration Backend is a bridge that connects WhatsApp and telecom communications to AI-powered conversations through the Qoder Cloud platform using AgentDuet. It implements forward mode, where inbound messages are translated into Qoder sessions, processed as turns, and streamed back as replies. The service manages identity and session state, handles real-time event consumption via Server-Sent Events (SSE), and provides administrative endpoints for template bootstrap, identity management, and file uploads. It also supports an optional Business MCP pilot for tool-driven interactions scoped by authenticated callers.

Key concepts used throughout this document:
- Forward mode: the integration pattern where the backend submits user events to Qoder and consumes agent events to produce replies.
- Turn service: the component that orchestrates one inbound message into a complete conversation turn with Qoder.
- SAT tokens: short-lived access tokens issued for administrator operations and per-identity operations; managed securely in memory with metadata persisted for revocation.

## Project Structure
The project is organized around clear responsibilities:
- Application composition and lifecycle: FastAPI server, signal handling, shared HTTP client, and background tasks.
- Telecom adapter: integrates with AgentDuet to receive WhatsApp messages and send replies.
- Forward layer: REST + SSE client to Qoder, turn orchestration, and event processing.
- Token management: issues and caches Administrator and Identity SATs, supports revocation.
- Persistence: SQLAlchemy models and repositories for identities, sessions, deduplication, cursors, outbox, and usage.
- Admin API: Bearer-guarded endpoints for bootstrapping templates, ensuring identities, and uploading files.
- MCP bridge: optional Streamable HTTP business tools with caller-scoped permissions.

```mermaid
graph TB
subgraph "Process"
A["FastAPI App<br/>app.py"]
B["Telecom Adapter<br/>adapter.py"]
C["Turn Service<br/>turn.py"]
D["Forward Client<br/>client.py"]
E["SSE Consumer<br/>sse.py"]
F["Token Manager<br/>manager.py"]
G["Admin Client<br/>admin.py"]
H["Store Repositories<br/>repos.py"]
I["DB Models<br/>models.py"]
J["Admin API Router<br/>admin.py"]
K["MCP Bridge Server<br/>server.py"]
end
A --> B
A --> J
A --> K
B --> C
C --> D
C --> E
D --> F
G --> F
C --> H
H --> I
J --> G
J --> D
K --> H
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [admin.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)

**Section sources**
- [pyproject.toml:1-60](file://b3-qoder-backend/pyproject.toml#L1-L60)
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)

## Core Components
- Application entrypoint and lifecycle:
  - Initializes settings, database engine, repositories, token manager, admin client, forward client, turn service, and telecom adapter.
  - Runs FastAPI server and AgentDuet session manager concurrently under a single TaskGroup with unified shutdown.
- Telecom adapter:
  - Receives WhatsApp messages via AgentDuet, deduplicates, opens a session, runs a turn, and sends replies with retry/backoff.
- Turn service:
  - Resolves identity and active session, creates or reuses sessions based on silence window, submits user.message, streams agent events, and collects reply text.
- Forward client:
  - Implements Qoder forward REST and SSE contracts: create session, upload file, submit event, list events, stream events, with retries and auth refresh.
- SSE consumer:
  - Per-session event loop with crash-safe replay, dedup, cursor advancement, and bounded reconnect backoff.
- Token manager:
  - Issues Administrator and Identity SATs, caches them with skew-based refresh, persists metadata for revocation, and invalidates on auth errors.
- Store repositories and models:
  - Exactly-once processing leases, monotonic SSE cursors, identity/session mapping, tool outbox, and usage ledger structures.
- Admin API:
  - Bearer-guarded endpoints to bootstrap templates, ensure identities, and upload files to Qoder.
- MCP bridge:
  - Optional Streamable HTTP business tools with caller-scoped permissions and DNS-rebinding protection.

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)

## Architecture Overview
The system composes several layers:
- Edge integration via AgentDuet receives WhatsApp messages and maintains sessions.
- Turn service orchestrates Qoder forward mode: identity resolution, session lifecycle, event submission, and reply collection.
- Forward client communicates with Qover REST APIs and consumes SSE for streaming agent responses.
- Token manager secures all calls to Qoder with Administrator and Identity SATs.
- Persistence ensures exactly-once processing, monotonic event ordering, and durable session mappings.
- Admin API exposes operational controls; MCP bridge optionally exposes business tools.

```mermaid
sequenceDiagram
participant WA as "WhatsApp / AgentDuet"
participant TA as "TelecomAdapter"
participant TS as "TurnService"
participant FC as "ForwardClient"
participant Q as "Qoder API"
participant SC as "SseConsumer"
participant DB as "SQLAlchemy Repos"
WA->>TA : IncomingMessage
TA->>DB : DedupRepo.claim()
TA->>TS : run_turn(external_id, conversation, text, message_id)
TS->>DB : MappingRepo.get_active_session()
alt Active within silence window
TS->>DB : MappingRepo.touch_session()
else New or expired
TS->>FC : create_session(identity_id, template_id)
TS->>DB : MappingRepo.save_session()/rollover_session()
end
TS->>FC : submit_event(user.message)
TS->>SC : start consumer(identity_id, session_id)
SC->>Q : GET /sessions/{id}/events/stream
Q-->>SC : SSE events (agent.message deltas)
SC->>DB : DedupRepo.mark_done(), CursorRepo.advance()
SC-->>TS : collected text
TS-->>TA : reply text
TA->>WA : SendWAMessage(reply)
```

**Diagram sources**
- [adapter.py:95-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L95-L187)
- [turn.py:99-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L99-L187)
- [client.py:143-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L244)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [repos.py:32-149](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L149)

## Detailed Component Analysis

### Application Composition and Lifecycle
- Builds FastAPI app, mounts MCP sub-app if configured, includes admin router guarded by bearer dependency.
- Manages a shared httpx.AsyncClient, initializes TokenManager, MappingRepo, AdminClient, ForwardClient, TurnService, and TelecomAdapter.
- Runs HTTP server and AgentDuet session manager concurrently; handles SIGINT/SIGTERM and disposes resources.

```mermaid
flowchart TD
Start(["Process Start"]) --> Settings["Load Settings"]
Settings --> Engine["Build Engine & SessionMaker"]
Engine --> Repos["Init Repositories"]
Repos --> Tokens["Init TokenManager"]
Tokens --> Admin["Init AdminClient"]
Admin --> Forward["Init ForwardClient"]
Forward --> Turn["Init TurnService"]
Turn --> Telecom["Init TelecomAdapter"]
Telecom --> ServeHTTP["Start HTTP Server"]
ServeHTTP --> RunAgentDuet["Run AgentDuet SessionManager"]
RunAgentDuet --> WaitSignals["Wait for Signals"]
WaitSignals --> Shutdown["Shutdown: stop HTTP, disconnect AgentDuet, dispose engine"]
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)

### Telecom Adapter (WhatsApp Inbound/Outbound)
- Registers incoming message handler; ignores non-WA networks.
- Serializes per-conversation turns using locks; deduplicates by IncomingMessage.id.
- Opens AgentDuet session, keeps alive during turn, and sends replies with retry/backoff for overflow/timeout.

```mermaid
flowchart TD
A["on_incoming_message"] --> B{"Network == WA?"}
B -- No --> X["Ignore"]
B -- Yes --> C["Get conversation lock"]
C --> D["DedupRepo.claim(wa_msg, id)"]
D --> E{"Claimed?"}
E -- No --> Y["Skip redelivery"]
E -- Yes --> F["Open session + keep_alive"]
F --> G["TurnService.run_turn(...)"]
G --> H{"Reply present?"}
H -- Yes --> I["SendWAMessage(reply) with retries"]
H -- No --> J["No reply sent"]
I --> K["DedupRepo.mark_done"]
J --> K
```

**Diagram sources**
- [adapter.py:95-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L95-L187)

**Section sources**
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)

### Turn Service (One Message -> One Turn)
- Ensures identity exists and resolves active session; rolls over after silence window.
- Submits user.message with idempotency key; streams agent events until idle/end_turn.
- Integrates custom tool execution and requires-action handling; enforces turn timeout.

```mermaid
flowchart TD
S(["run_turn"]) --> R["_resolve(external_id, conversation)"]
R --> T["Submit user.message(idempotency=msg-{message_id})"]
T --> C["Create SseConsumer + RequiresActionHandler"]
C --> W["Wait for collector.done(timeout)"]
W --> O["Return collected text"]
```

**Diagram sources**
- [turn.py:85-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L85-L187)

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

### Forward Client (Qoder REST + SSE)
- Implements session creation, file upload, event submission, event history, and SSE streaming.
- Retries transient errors (429/5xx) with exponential delays; refreshes Identity SAT on 401.
- Maps specific error codes to typed exceptions (SessionBusyError, IdentityDisabledError, BudgetExceededError).

```mermaid
classDiagram
class ForwardClient {
+refresh_auth(identity_id) void
+create_session(identity_id, template_id, budget?, file_ids?, idempotency_key) string
+upload_file(identity_id, content, filename, content_type?, idempotency_key?) string
+submit_event(identity_id, session_id, event_type, payload, idempotency_key) string[]
+list_events(identity_id, session_id, after_id?) Event[]
+stream(identity_id, session_id, last_event_id?) AsyncIterator~EventSource~
}
class Event {
+id string
+type string
+session_id string
+processed_at string
+data dict
+stop_reason_type string?
}
ForwardClient --> Event : "produces"
```

**Diagram sources**
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

**Section sources**
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)

### SSE Consumer (Crash-Safe Replay)
- Maintains monotonic cursor with CAS; processes events with dedup lease lifecycle.
- On 401, refreshes Identity SAT; on transport/handler failures, releases lease and reconnects with backoff.

```mermaid
flowchart TD
L(["run(identity_id, session_id, handler)"]) --> G["Get cursor"]
G --> H["Gap-fill list_events(after_id=cursor)"]
H --> P["Connect stream(last_event_id=cursor)"]
P --> E["Parse SSE -> Event"]
E --> D["DedupRepo.claim(sse_event, event.id)"]
D --> |False| R["Return current cursor"]
D --> |True| N["handler(event)"]
N --> M["DedupRepo.mark_done()"]
M --> A["CursorRepo.advance(expected=cursor)"]
A --> U["Update cursor or adopt stored"]
U --> P
```

**Diagram sources**
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)

**Section sources**
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)

### Token Manager (Administrator and Identity SATs)
- Issues Administrator SAT via openapi exchange; issues Identity SAT per identity_id.
- Caches tokens with skew-based refresh; persists metadata (auth_token_id, timestamps); supports revocation.

```mermaid
classDiagram
class TokenManager {
+admin_sat() string
+identity_sat(identity_id) string
+invalidate(identity_id?) void
+revoke(auth_token_id, reason) void
}
class IssuedToken {
+auth_token_id string
+identity_id string
+issued_at datetime
+expires_at datetime
+revoked_at datetime?
}
TokenManager --> IssuedToken : "persists metadata only"
```

**Diagram sources**
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

**Section sources**
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)

### Admin API (Bearer-Guarded Operations)
- Bootstrap template by name/model/environment; ensure identity by external_id; upload files up to 500 MiB.
- Errors mapped to appropriate HTTP status codes; file upload gated behind ForwardClient availability.

**Section sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

### MCP Bridge (Business Tools Pilot)
- Exposes business tools (lookup order, search knowledge base) with caller scoping from authentication context.
- Supports workspace-scoped and identity-scoped credentials; validates customer_id binding.

**Section sources**
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)

## Dependency Analysis
Technology stack and core dependencies:
- Python 3.12+ runtime.
- FastAPI and uvicorn for HTTP serving.
- AgentDuet SDK for WhatsApp/telecom edge integration.
- httpx and httpx-sse for Qoder REST and SSE communication.
- SQLAlchemy async drivers (asyncpg, aiosqlite) for persistence.
- Alembic for migrations.
- Pydantic-settings for configuration.
- Structlog, Prometheus client, soxr for logging, metrics, and audio resampling.

```mermaid
graph LR
A["Python 3.12+"] --> B["FastAPI + uvicorn"]
A --> C["AgentDuet SDK"]
A --> D["httpx + httpx-sse"]
A --> E["SQLAlchemy async drivers"]
A --> F["Alembic"]
A --> G["Pydantic-settings"]
A --> H["structlog / prometheus-client / soxr"]
```

**Diagram sources**
- [pyproject.toml:1-60](file://b3-qoder-backend/pyproject.toml#L1-L60)

**Section sources**
- [pyproject.toml:1-60](file://b3-qoder-backend/pyproject.toml#L1-L60)

## Performance Considerations
- Concurrency model:
  - Per-conversation locks prevent head-of-line blocking while allowing parallelism across users.
  - Shared httpx.AsyncClient reduces connection overhead.
- Backpressure and retries:
  - ForwardClient and AdminClient implement bounded retries with exponential backoff for 429/5xx.
  - TelecomAdapter retries on OutboundOverflowError/RequestTimeoutError and specific error codes.
- Crash safety:
  - DedupRepo provides exactly-once semantics with processing leases and stale reclaim.
  - CursorRepo uses CAS to ensure monotonic SSE progress.
- Timeouts:
  - TurnService enforces forward_turn_timeout_seconds to avoid hanging sessions.
- Memory and limits:
  - File upload capped at 500 MiB; SAT strings kept in process memory only; metadata persisted.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Authentication failures:
  - 401 responses trigger Identity SAT refresh; verify SA Key secret and SAT TTL configuration.
- Session busy or identity disabled:
  - 409 SessionBusyError indicates a concurrent turn; serialize per conversation and retry after idle.
  - 409 IdentityDisabledError is terminal for the turn; surface to caller and stop retries.
- Budget exceeded:
  - 400 BudgetExceededError requires increasing session credits via session update.
- SSE gaps and replays:
  - Premature EOF triggers gap-fill via list_events; ensure cursor advances only after durable handling.
- Startup cleanup:
  - On startup, reset_processing clears orphaned leases from previous runs.

**Section sources**
- [client.py:33-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L50)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)
- [sse.py:1-18](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L18)
- [repos.py:102-107](file://b3-qoder-backend/src/b3_backend/store/repos.py#L102-L107)

## Conclusion
The B3 Networks Qoder Integration Backend provides a robust, secure, and scalable bridge between WhatsApp/telecom channels and Qoder Cloud agents. It implements forward mode with precise session and identity management, resilient real-time event processing, and strong operational controls. The architecture balances simplicity with reliability through careful use of deduplication, monotonic cursors, bounded retries, and SAT-based authorization. For beginners, it offers a clear path from inbound messages to AI replies; for experienced developers, it exposes well-defined components and contracts for evaluation and extension.

[No sources needed since this section summarizes without analyzing specific files]
# Core Components

<cite>
**Referenced Files in This Document**
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/admin/client.py)
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [adapter.py](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py)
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
This document explains the core components of the B3 Networks Qoder Integration Backend, focusing on responsibilities, interfaces, and integration points. It covers the HTTP API layer with admin endpoints and authentication, the forward client for Qoder API communication with SSE streaming, token management for SAT tokens, and the database layer using a repository pattern. It also details component relationships, data flows, error handling strategies, configuration options, extension points, performance considerations, scaling implications, and troubleshooting approaches.

## Project Structure
The backend is organized by feature areas:
- Application composition and lifecycle: app.py
- Configuration: config.py
- HTTP API: http_api/admin.py, http_api/auth.py
- Forward client and turn orchestration: forward/client.py, forward/turn.py, forward/sse.py, forward/events.py
- Token management: tokens/manager.py
- Secrets provider: secrets/env.py
- Database engine and session factory: store/db.py
- Data models and repositories: store/models.py, store/repos.py
- Admin client for template/identity bootstrap: admin/client.py
- Business API client (optional): tools/business.py
- Telecom adapter (WhatsApp via AgentDuet): telecom/adapter.py

```mermaid
graph TB
subgraph "HTTP Layer"
A["FastAPI App<br/>build_app()"]
B["Admin Router<br/>/admin/*"]
C["Bearer Guard<br/>require_bearer / BearerAuthASGI"]
end
subgraph "Orchestration"
D["TurnService<br/>run_turn()"]
E["SseConsumer<br/>per-session stream"]
end
subgraph "Clients"
F["ForwardClient<br/>REST + SSE"]
G["AdminClient<br/>template/identity"]
H["BusinessClient<br/>optional"]
end
subgraph "Tokens & Secrets"
I["TokenManager<br/>SAT cache + metadata"]
J["EnvSecretsProvider"]
end
subgraph "Persistence"
K["SQLAlchemy Engine/Session"]
L["Repositories<br/>Dedup/Cursor/Mapping/Outbox"]
M["Models<br/>Identity/Session/Dedup/SseCursor/ToolOutbox/IssuedToken"]
end
A --> B
B --> C
A --> D
D --> F
D --> E
D --> G
D --> H
F --> I
G --> I
I --> J
D --> L
E --> L
L --> K
K --> M
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)

## Core Components
- FastAPI application and lifespan: mounts MCP sub-app, health endpoint, and admin router guarded by bearer auth.
- Admin HTTP API: template bootstrap, identity ensure, file upload under an Identity SAT.
- Authentication: constant-time Bearer comparison; ASGI wrapper for mounted sub-apps.
- Forward client: REST calls to create sessions, submit events, list events, upload files, and SSE streaming with retry and idempotency.
- Turn service: resolves identity/session, submits user messages, consumes SSE until idle/end_turn, handles requires_action and custom tools.
- SSE consumer: crash-safe replay with dedup leases, CAS cursor advancement, and bounded reconnect backoff.
- Token manager: caches Administrator and per-Identity SATs, persists metadata only, supports revocation.
- Database layer: async SQLAlchemy engine with SQLite pragmas, session factory, and repositories implementing exactly-once semantics, monotonic cursors, mapping rollover, and outbox claim/complete.
- Secrets provider: environment-based secret retrieval with explicit overrides.
- Admin client: template and identity bootstrap with retries and conflict resolution.
- Business client: optional internal API client enforcing caller scoping.
- Telecom adapter: WhatsApp inbound dispatch and reply delivery with dedup and retry.

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)

## Architecture Overview
High-level flow:
- Requests arrive at FastAPI; admin routes are protected by Bearer auth.
- TurnService orchestrates identity/session resolution, event submission, and SSE consumption.
- ForwardClient communicates with Qoder APIs; TokenManager supplies SATs; SseConsumer ensures durable processing.
- Repositories provide exactly-once guarantees and monotonic cursors over persistent state.

```mermaid
sequenceDiagram
participant Client as "HTTP Client"
participant Admin as "AdminRouter"
participant Auth as "BearerGuard"
participant Turn as "TurnService"
participant AdminC as "AdminClient"
participant Forward as "ForwardClient"
participant Tokens as "TokenManager"
participant Repo as "Repositories"
participant DB as "Database"
Client->>Admin : POST /admin/templates/bootstrap
Admin->>Auth : require_bearer()
Auth-->>Admin : authorized
Admin->>AdminC : ensure_template(...)
AdminC->>Tokens : admin_sat()
Tokens-->>AdminC : access_token
AdminC-->>Admin : template_id
Admin-->>Client : {template_id}
Client->>Turn : run_turn(external_id, conversation, text)
Turn->>AdminC : ensure_identity(external_id)
AdminC->>Repo : save_identity(...)
Repo->>DB : upsert identities
Turn->>Repo : get_active_session(conversation)
Repo->>DB : query sessions
Turn->>Forward : create_session(identity_id, template_id)
Forward->>Tokens : identity_sat(identity_id)
Tokens-->>Forward : access_token
Forward-->>Turn : session_id
Turn->>Forward : submit_event(user.message)
Turn->>Forward : stream(session_id)
Forward-->>Turn : agent.message deltas
Turn->>Repo : mark_done / advance cursor
Repo->>DB : update dedup / sse_cursors
Turn-->>Client : collected reply text
```

**Diagram sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [turn.py:99-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L99-L187)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)

## Detailed Component Analysis

### HTTP API Layer and Authentication
- Admin router provides:
  - Template bootstrap: ensures a template exists for the configured environment/model.
  - Identity ensure: creates or maps external_id to identity_id.
  - File upload: multipart upload bound to an identity; forwarded to Qoder via ForwardClient.
- Authentication:
  - require_bearer validates Authorization header using constant-time comparison against Settings.admin_api_token.
  - BearerAuthASGI wraps mounted sub-apps (e.g., /mcp) to enforce auth outside route dependencies.

```mermaid
flowchart TD
Start(["Request"]) --> CheckAuth{"Authorization header valid?"}
CheckAuth --> |No| Unauthorized["401 unauthorized"]
CheckAuth --> |Yes| Route{"Which endpoint?"}
Route --> |/templates/bootstrap| Bootstrap["ensure_template(...)"]
Route --> |/identities| EnsureId["ensure_identity(...)"]
Route --> |/files| Upload["upload_file -> ForwardClient.upload_file"]
Bootstrap --> Done(["Response"])
EnsureId --> Done
Upload --> Done
```

**Diagram sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)

**Section sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)

### Forward Client (Qoder API + SSE Streaming)
- Responsibilities:
  - Create sessions from template_id and identity_id.
  - Submit events with idempotency keys.
  - List events for gap recovery.
  - Upload files up to a hard limit.
  - Stream SSE with Last-Event-ID support and event_deltas filtering.
- Error handling:
  - Retries on 429/5xx with exponential delays.
  - On 401, invalidates cached Identity SAT and retries once.
  - Maps specific codes to typed errors (SessionBusyError, IdentityDisabledError, BudgetExceededError).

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
class ForwardError
class SessionBusyError
class IdentityDisabledError
class BudgetExceededError
ForwardError <|-- SessionBusyError
ForwardError <|-- IdentityDisabledError
ForwardError <|-- BudgetExceededError
```

**Diagram sources**
- [client.py:33-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L244)

**Section sources**
- [client.py:33-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L244)

### Turn Service (One Inbound Text -> One Turn -> Reply)
- Orchestrates:
  - Identity and session resolution with silence window rollover.
  - Submission of user.message events.
  - SSE consumption until session.status_idle/end_turn.
  - RequiresAction handling and optional custom tool execution.
- Timeouts and graceful shutdown:
  - Enforces forward_turn_timeout_seconds.
  - Stops consumer gracefully and waits briefly before cancellation.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Turn as "TurnService"
participant AdminC as "AdminClient"
participant Mapping as "MappingRepo"
participant Forward as "ForwardClient"
participant SSE as "SseConsumer"
participant Cursor as "CursorRepo"
participant Dedup as "DedupRepo"
Caller->>Turn : run_turn(external_id, conversation, text, message_id)
Turn->>AdminC : ensure_identity(external_id)
Turn->>Mapping : get_active_session(conversation)
alt active within silence window
Mapping-->>Turn : existing session_id
else rollover needed
Turn->>Forward : create_session(...)
Forward-->>Turn : new session_id
Turn->>Mapping : rollover/save_session(...)
end
Turn->>Forward : submit_event(user.message)
Turn->>SSE : run(identity_id, session_id, handler)
SSE->>Dedup : claim(event.id)
SSE->>Cursor : advance(expected=cursor)
SSE-->>Turn : events until idle/end_turn
Turn-->>Caller : collected reply text
```

**Diagram sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [repos.py:32-149](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L149)

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

### SSE Consumer (Crash-Safe Replay)
- Ordering invariant:
  1. Claim event (processing lease).
  2. Durable handling (handler side effects).
  3. Mark done.
  4. CAS-advance cursor.
- Recovery:
  - Gap-fill via list_events when reconnecting.
  - Refresh Identity SAT on 401 connect.
  - Bounded backoff reconnect on transport errors.
  - Release lease on handler failure to allow immediate redelivery.

```mermaid
flowchart TD
Start(["Connect"]) --> GapFill{"Has stored cursor?"}
GapFill --> |Yes| ListEvents["list_events(after_id=cursor)"]
GapFill --> |No| Stream["stream(last_event_id=cursor)"]
ListEvents --> Process["process(event)"]
Stream --> Parse["parse SSE frame"]
Parse --> Valid{"Valid event?"}
Valid --> |No| NextFrame["next frame"]
Valid --> |Yes| Process
Process --> Claim{"claim(event.id)?"}
Claim --> |No| AdoptCursor["adopt stored cursor"]
Claim --> |Yes| Handle["handler(event)"]
Handle --> Done["mark_done(event.id)"]
Done --> CAS{"advance(expected=cursor)?"}
CAS --> |True| Update["update cursor"]
CAS --> |False| AdoptCursor
AdoptCursor --> NextFrame
NextFrame --> End(["EOF or stop"])
```

**Diagram sources**
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)

**Section sources**
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)

### Token Management System (SAT Tokens)
- Responsibilities:
  - Cache Administrator SAT and per-Identity SATs with refresh skew.
  - Persist token metadata (auth_token_id, issued_at, expires_at, revoked_at) without storing SAT strings.
  - Invalidate caches on 401 or explicit revoke.
  - Revoke tokens via Qoder API and update audit trail.

```mermaid
classDiagram
class TokenManager {
+admin_sat() string
+identity_sat(identity_id) string
+invalidate(identity_id?) void
+revoke(auth_token_id, reason) void
}
class _CachedToken {
+token string
+expires_at datetime
+auth_token_id string?
}
TokenManager --> _CachedToken : "caches"
```

**Diagram sources**
- [manager.py:43-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L43-L179)

**Section sources**
- [manager.py:43-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L43-L179)

### Database Layer and Repository Pattern
- Engine and sessions:
  - Async SQLAlchemy engine with pool_pre_ping.
  - SQLite-specific pragmas (WAL, busy_timeout) for concurrency.
  - Session factory with expire_on_commit=False.
- Repositories:
  - DedupRepo: exactly-once guard with processing leases, stale reclaim, and startup reset.
  - CursorRepo: per-session monotonic cursor with CAS advance.
  - MappingRepo: identity mapping and session rollover with partial unique index.
  - OutboxRepo: claim/complete for durable tool results.
  - LedgerRepo: usage ledger and snapshots (interface present).
- Models:
  - Identity, Session, Dedup, SseCursor, ToolOutbox, UsageLedger, SessionUsage, IssuedToken.

```mermaid
erDiagram
IDENTITIES {
string external_id PK
string identity_id UK
boolean enabled
datetime created_at
datetime updated_at
}
SESSIONS {
string session_id PK
string identity_id FK
string conversation
boolean archived
datetime last_turn_at
datetime created_at
}
DEDUP {
string kind PK
string key PK
string status
datetime seen_at
datetime updated_at
}
SSE_CURSORS {
string session_id PK
string last_event_id
datetime updated_at
}
TOOL_OUTBOX {
string tool_event_id PK
string session_id
string tool_name
string status
json result
datetime created_at
datetime updated_at
}
ISSUED_TOKENS {
string auth_token_id PK
string identity_id
datetime issued_at
datetime expires_at
datetime revoked_at
}
SESSIONS ||--o{ DEDUP : "dedup keyed by kind+key"
SESSIONS ||--|| SSE_CURSORS : "monotonic cursor"
SESSIONS ||--o{ TOOL_OUTBOX : "tool results"
IDENTITIES ||--o{ SESSIONS : "owns"
IDENTITIES ||--o{ ISSUED_TOKENS : "metadata"
```

**Diagram sources**
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)

### Admin Client (Template and Identity Bootstrap)
- Ensures templates exist by name and model within an environment; resolves conflicts via listing.
- Ensures identities exist locally and remotely; maps external_id to identity_id.
- Uses Administrator SAT and retries on transient failures.

**Section sources**
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)

### Business Client (Optional Internal API)
- Optional client for internal business APIs with caller scoping enforcement.
- Throws typed errors for permission denied and not found.

**Section sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

### Telecom Adapter (WhatsApp via AgentDuet)
- Registers handlers for incoming WA messages; dispatches per-conversation tasks to avoid head-of-line blocking.
- Maintains per-conversation locks to serialize turns.
- Implements dedup by IncomingMessage.id and retryable send logic with backoff.

**Section sources**
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)

## Dependency Analysis
Key dependency chains:
- FastAPI app composes routers, services, clients, and repositories.
- TurnService depends on AdminClient, ForwardClient, MappingRepo, DedupRepo, CursorRepo, and optionally BusinessClient and OutboxRepo.
- ForwardClient depends on TokenManager and httpx.
- TokenManager depends on SecretsProvider and Settings.
- Repositories depend on SQLAlchemy models and session factory.

```mermaid
graph LR
App["app.py"] --> AdminRouter["http_api/admin.py"]
App --> Auth["http_api/auth.py"]
App --> Turn["forward/turn.py"]
Turn --> AdminClient["admin/client.py"]
Turn --> ForwardClient["forward/client.py"]
Turn --> SseConsumer["forward/sse.py"]
Turn --> Repos["store/repos.py"]
ForwardClient --> TokenManager["tokens/manager.py"]
TokenManager --> Secrets["secrets/env.py"]
Repos --> Models["store/models.py"]
App --> Engine["store/db.py"]
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)

## Performance Considerations
- Database:
  - SQLite WAL mode and busy_timeout reduce contention and improve read concurrency.
  - Partial unique indexes enforce one active session per conversation efficiently.
- Networking:
  - Shared httpx.AsyncClient reduces connection overhead across components.
  - Retry policies with exponential backoff mitigate transient upstream failures.
- Concurrency:
  - Per-conversation locks prevent interleaving while allowing parallelism across users.
  - SseConsumer runs one task per session; TurnService serializes per conversation.
- Memory:
  - Token caching avoids repeated issuance; metadata-only persistence keeps sensitive data out of storage.
- Scaling:
  - Stateless HTTP layer can be horizontally scaled; shared httpx and DB connections should be sized appropriately.
  - Consider sharding or partitioning by identity/conversation if throughput grows significantly.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- 401 Unauthorized on admin routes:
  - Verify ADMIN_API_TOKEN is set and >= 16 characters; ensure Authorization header uses Bearer scheme.
- Template bootstrap fails:
  - Ensure QODER_ENVIRONMENT_ID and QODER_MODEL are configured; check upstream availability and retries.
- Identity conflicts:
  - External_id already exists; AdminClient resolves via listing; verify local mapping consistency.
- Session busy (409):
  - Forward returns 409 while processing; caller must queue and retry after session becomes idle.
- Budget exceeded:
  - Increase session credits via session update; handle BudgetExceededError accordingly.
- SSE stream drops:
  - Consumer reconnects with Last-Event-ID; gap-fill via list_events; check SAT refresh on 401.
- WA send failures:
  - OutboundOverflowError or RequestTimeoutError trigger retries; ensure client_msg_id reuse for dedup.

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py:33-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L244)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [adapter.py:149-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L149-L187)

## Conclusion
The B3 Networks Qoder Integration Backend provides a robust, durable, and scalable foundation for integrating Qoder’s agent capabilities through well-defined HTTP APIs, secure token management, resilient forward communication with SSE streaming, and a repository-backed persistence layer ensuring exactly-once processing and monotonic event ordering. The modular design enables clear extension points for custom tools, additional transports, and advanced reconciliation workflows while maintaining strong error handling and performance characteristics suitable for production deployments.
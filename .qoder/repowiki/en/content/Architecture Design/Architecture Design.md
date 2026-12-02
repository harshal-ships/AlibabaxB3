# Architecture Design

<cite>
**Referenced Files in This Document**
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [admin_client.py](file://b3-qoder-backend/src/b3_backend/admin/client.py)
- [forward_client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [turn_service.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [sse_consumer.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [token_manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [telecom_adapter.py](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py)
- [admin_api.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [store_models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [store_repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [business_client.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [tool_executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [mcp_server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Security and Cross-Cutting Concerns](#security-and-cross-cutting-concerns)
9. [Scalability and Deployment Topology](#scalability-and-deployment-topology)
10. [Troubleshooting Guide](#troubleshooting-guide)
11. [Conclusion](#conclusion)

## Introduction
This document describes the architectural design of the B3 Networks Qoder Integration Backend. The system integrates WhatsApp messaging through AgentDuet, orchestrates conversational turns with Qoder Cloud via a Forward API, manages short-lived service account tokens, persists session state and audit metadata, and optionally exposes business tools through an MCP bridge.

The backend follows a layered design:
- HTTP API layer: FastAPI endpoints for health checks and admin operations.
- Telecom adapter layer: AgentDuet integration for WhatsApp inbound messages and outbound replies.
- Business logic layer: Turn orchestration, session lifecycle, silence-window rollover, and tool execution.
- Data access layer: SQLAlchemy repositories for identity/session mapping, deduplication, SSE cursors, outbox, and token metadata.
- External integration layer: Qoder Forward REST/SSE client, Admin bootstrap client, optional internal business API, and MCP server.

The process owns one shared `httpx.AsyncClient`, one database engine, one TaskGroup for concurrent work, and coordinated shutdown across HTTP intake, AgentDuet, and background tasks.

**Section sources**
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)
- [config.py:8-50](file://b3-qoder-backend/src/b3_backend/config.py#L8-L50)

## Project Structure
The repository is organized by feature and responsibility rather than by file type:
- `src/b3_backend/app.py` composes services, mounts routers, and runs uvicorn plus AgentDuet.
- `src/b3_backend/http_api/` contains FastAPI routes guarded by bearer authentication.
- `src/b3_backend/telecom/adapter.py` adapts AgentDuent’s WhatsApp channel into conversation turns.
- `src/b3_backend/forward/` implements Qoder Forward REST and SSE communication and turn orchestration.
- `src/b3_backend/tokens/manager.py` issues and caches Administrator and Identity SATs.
- `src/b3_backend/store/` defines models and repository abstractions over SQLAlchemy sessions.
- `src/b3_backend/tools/` provides business API clients and durable custom tool execution.
- `src/b3_backend/mcp_bridge/` builds a Streamable HTTP MCP service for business tools.

```mermaid
graph TB
subgraph "HTTP API Layer"
AdminRouter["FastAPI Admin Router"]
Healthz["Health Endpoint"]
end
subgraph "Telecom Adapter Layer"
WAAdapter["WhatsApp Channel Adapter"]
end
subgraph "Business Logic Layer"
TurnService["Turn Service Orchestrator"]
ToolExecutor["Custom Tool Executor"]
end
subgraph "Data Access Layer"
MappingRepo["Mapping Repository"]
DedupRepo["Dedup Repository"]
CursorRepo["SSE Cursor Repository"]
OutboxRepo["Tool Outbox Repository"]
Models["SQLAlchemy Models"]
end
subgraph "External Integrations"
AdminClient["Admin Client"]
ForwardClient["Forward Client"]
TokenManager["Token Manager"]
BusinessClient["Business Client"]
MCPServer["MCP Bridge Server"]
end
AdminRouter --> AdminClient
AdminRouter --> ForwardClient
WAAdapter --> TurnService
TurnService --> ForwardClient
TurnService --> AdminClient
TurnService --> ToolExecutor
ToolExecutor --> BusinessClient
TurnService --> MappingRepo
TurnService --> DedupRepo
TurnService --> CursorRepo
TurnService --> OutboxRepo
TokenManager --> Models
MCPServer --> BusinessClient
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [admin_api.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [telecom_adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [turn_service.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [admin_client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [token_manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [store_repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [store_models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [business_client.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [tool_executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [mcp_server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [config.py:8-50](file://b3-qoder-backend/src/b3_backend/config.py#L8-L50)

## Core Components
- **Application composition root**: Builds settings, database engine, repositories, token manager, admin client, forward client, business client, turn service, telecom adapter, FastAPI app, and uvicorn server. It coordinates startup, signal handling, and shutdown.
- **WhatsApp adapter**: Connects to AgentDuet, registers incoming message handlers, serializes per-conversation turns, maintains session keep-alive, and retries outbound messages under back-pressure.
- **Turn service**: Resolves identity and active session, creates or reuses Qoder sessions within a silence window, submits user messages, consumes agent events via SSE, collects text replies, and handles custom tool actions.
- **Forward client**: Encapsulates Qoder Forward REST calls and SSE streaming, including idempotency keys, retry/backoff, 401 refresh, and specialized error types such as session busy, identity disabled, and budget exceeded.
- **Token manager**: Caches Administrator SAT and per-identity SATs, exchanges credentials against Qoder OpenAPI and Forward APIs, records token metadata, supports revocation, and invalidates cached tokens on auth failures.
- **Repositories**: Provide data abstraction for deduplication leases, SSE cursor advancement, identity/session mapping, and tool outbox persistence.
- **Business client and tool executor**: Call internal business APIs with caller-scoped authorization and persist durable results before posting tool outcomes back to Qoder.
- **MCP bridge**: Exposes business tools through Streamable HTTP with bearer-based authentication and customer scoping.

**Section sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [telecom_adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [turn_service.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [token_manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [store_repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [business_client.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [tool_executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [mcp_server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)

## Architecture Overview
The system fits into a broader ecosystem involving WhatsApp, AgentDuet, Qoder Cloud, and optional internal business systems.

```mermaid
graph TB
User["WhatsApp End User"]
WA["WhatsApp Platform"]
AgentDuet["AgentDuet Connector"]
Backend["B3 Qoder Integration Backend"]
QoderForward["Qoder Forward API"]
QoderOpenAPI["Qoder OpenAPI / Auth"]
BusinessAPI["Internal Business API"]
MCP["MCP Bridge (Optional)"]
User --> WA
WA --> AgentDuet
AgentDuet --> Backend
Backend --> QoderForward
Backend --> QoderOpenAPI
Backend --> BusinessAPI
MCP --> BusinessAPI
```

**Diagram sources**
- [telecom_adapter.py:21-37](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L21-L37)
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [token_manager.py:66-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L125)
- [business_client.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [mcp_server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)

### System Context Diagram
```mermaid
sequenceDiagram
participant User as "WhatsApp User"
participant WA as "WhatsApp Platform"
participant AD as "AgentDuet"
participant BE as "Backend App"
participant TS as "Turn Service"
participant FC as "Forward Client"
participant QA as "Qoder Forward API"
participant TM as "Token Manager"
User->>WA : Send text message
WA->>AD : Webhook delivery
AD->>BE : IncomingMessage handler
BE->>TS : run_turn(external_id, conversation, text)
TS->>TM : identity_sat(identity_id)
TM-->>TS : access_token
TS->>FC : submit_event(user.message)
FC->>QA : POST /sessions/{id}/events
QA-->>FC : 200 event ids
FC->>QA : GET /sessions/{id}/events/stream
QA-->>FC : SSE agent.message deltas
FC-->>TS : Event stream
TS-->>BE : Collected reply text
BE-->>AD : SendWAMessage(reply)
AD-->>WA : Reply delivered
```

**Diagram sources**
- [telecom_adapter.py:101-147](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L101-L147)
- [turn_service.py:119-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L119-L187)
- [forward_client.py:194-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L194-L244)
- [token_manager.py:92-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L92-L125)

## Detailed Component Analysis

### Application Composition and Lifecycle
The application builds all components inside a shared async context, wires the admin router behind bearer authentication, mounts the optional MCP app, starts uvicorn, and runs the telecom adapter concurrently. Shutdown stops HTTP intake, disconnects AgentDuet, and disposes the database engine.

Key responsibilities:
- Settings resolution and validation.
- Database engine and session factory creation.
- Repository instantiation for dedup, mapping, cursors, and outbox.
- Token manager initialization with environment secrets.
- Admin client and forward client wiring.
- Optional business client and MCP server construction.
- Turn service assembly with dependencies.
- Telecom adapter registration and lifecycle management.

```mermaid
flowchart TD
Start(["Process Startup"]) --> LoadSettings["Load Settings"]
LoadSettings --> BuildDB["Build Engine + Sessions"]
BuildDB --> InitRepos["Initialize Repositories"]
InitRepos --> InitTokens["Initialize Token Manager"]
InitTokens --> InitClients["Initialize Admin + Forward + Business Clients"]
InitClients --> BuildTurn["Build Turn Service"]
BuildTurn --> BuildTelecom["Build Telecom Adapter"]
BuildTelecom --> MountApp["Mount FastAPI + MCP"]
MountApp --> RunServers["Run HTTP + Telecom Tasks"]
RunServers --> Signal{"SIGINT/SIGTERM?"}
Signal --> |No| RunServers
Signal --> |Yes| Shutdown["Stop HTTP + Disconnect AgentDuet + Dispose DB"]
```

**Diagram sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [config.py:8-50](file://b3-qoder-backend/src/b3_backend/config.py#L8-L50)

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)

### WhatsApp Channel Adapter
The adapter connects to AgentDuet using configured API key, connector UUID, base URL, and audio sample rate. It registers an incoming message handler that:
- Ignores non-WhatsApp traffic.
- Serializes per-conversation processing using per-key locks.
- Claims the message ID for at-least-once semantics.
- Opens a session and keeps it alive during the turn.
- Calls the turn service with the caller’s external ID, conversation key, message text, and message ID.
- Sends the collected reply back to WhatsApp with retry logic for overflow and timeout errors.

```mermaid
sequenceDiagram
participant AD as "AgentDuet"
participant TA as "TelecomAdapter"
participant DL as "Per-Conversation Lock"
participant DR as "DedupRepo"
participant SM as "SessionManager"
participant TS as "TurnService"
participant WA as "WhatsApp"
AD->>TA : on_incoming_message(msg)
TA->>DL : acquire lock(conversation)
TA->>DR : claim("wa_msg", msg.id)
alt Already handled or in flight
DR-->>TA : False
TA-->>AD : Return immediately
else New message
DR-->>TA : True
TA->>SM : open_session(subscriber_id, participant)
SM-->>TA : Session
TA->>TS : run_turn(external_id, conversation, text, message_id)
TS-->>TA : reply_text
TA->>WA : send_message(reply_text)
WA-->>TA : success or retryable error
TA->>DR : mark_done("wa_msg", msg.id)
end
```

**Diagram sources**
- [telecom_adapter.py:84-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L84-L187)
- [store_repos.py:32-107](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L107)

**Section sources**
- [telecom_adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)

### Turn Service Orchestrator
The turn service maps one inbound text to one Qoder Forward turn. It resolves the identity and active session, creates a new session if outside the silence window, submits a user message, streams agent events, collects text content, and times out after a configurable period.

Important behaviors:
- Silence window rollover preserves conversation continuity.
- Template bootstrap is lazy and locked to avoid duplicate template creation.
- Custom tools are executed only when business client and outbox are configured.
- SSE consumption uses the shared consumer with crash-safe ordering.

```mermaid
flowchart TD
Entry(["run_turn"]) --> Resolve["Resolve identity_id + session_id"]
Resolve --> Submit["Submit user.message with idempotency key"]
Submit --> StartConsumer["Start SseConsumer task"]
StartConsumer --> Collect["Collect agent.message text blocks"]
Collect --> IdleCheck{"session.status_idle/end_turn?"}
IdleCheck --> |No| Collect
IdleCheck --> |Yes| TimeoutCheck{"Within timeout?"}
TimeoutCheck --> |No| RaiseTimeout["Raise ForwardError timeout"]
TimeoutCheck --> |Yes| StopConsumer["Stop consumer gracefully"]
StopConsumer --> ReturnReply["Return collected reply text"]
```

**Diagram sources**
- [turn_service.py:85-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L85-L187)
- [forward_client.py:143-214](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L214)

**Section sources**
- [turn_service.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

### Forward Client and SSE Consumer
The forward client abstracts Qoder Forward REST and SSE interactions. It adds Authorization headers from a token provider, supports idempotency keys, retries transient errors, refreshes tokens on 401, and raises domain-specific errors.

The SSE consumer:
- Replays missed events using stored cursors.
- Parses SSE frames into typed events.
- Enforces exactly-once processing through dedup claims.
- Advances cursors with CAS to prevent rewinding.
- Reconnects with bounded backoff on transport errors.

```mermaid
classDiagram
class ForwardClient {
+create_session(identity_id, template_id, budget, file_ids, idempotency_key) str
+upload_file(identity_id, content, filename, content_type, idempotency_key) str
+submit_event(identity_id, session_id, event_type, payload, idempotency_key) list[str]
+list_events(identity_id, session_id, after_id) list[Event]
+stream(identity_id, session_id, last_event_id) AsyncIterator[EventSource]
+refresh_auth(identity_id) void
}
class SseConsumer {
-client ForwardClient
-dedup DedupRepo
-cursors CursorRepo
-retry_delays tuple
-stopped Event
+stop() void
+run(identity_id, session_id, handler) None
-_process(session_id, event, handler, cursor) str|None
}
class ForwardError {
+status_code int|None
+code str|None
}
class SessionBusyError
class IdentityDisabledError
class BudgetExceededError
SseConsumer --> ForwardClient : "uses"
ForwardClient <|-- SessionBusyError
ForwardClient <|-- IdentityDisabledError
ForwardClient <|-- BudgetExceededError
```

**Diagram sources**
- [forward_client.py:33-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L244)
- [sse_consumer.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)

**Section sources**
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse_consumer.py:1-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L129)

### Token Manager
The token manager caches Administrator SATs and per-identity SATs in memory, refreshing them before expiration with a skew margin. It persists only token metadata, not secret strings, and supports revocation with immediate cache invalidation.

```mermaid
flowchart TD
Request(["SAT Request"]) --> CheckCache{"Cached and not near expiry?"}
CheckCache --> |Yes| ReturnCached["Return cached token"]
CheckCache --> |No| GetSecret["Get SA Key from SecretsProvider"]
GetSecret --> Exchange["Exchange Administrator SAT or Issue Identity SAT"]
Exchange --> ParseExpiry["Parse expires_at"]
ParseExpiry --> CacheToken["Cache token + metadata"]
CacheToken --> PersistMeta["Persist issued token metadata"]
PersistMeta --> ReturnToken["Return token"]
```

**Diagram sources**
- [token_manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [store_models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

**Section sources**
- [token_manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)

### Data Access Repositories
Repositories encapsulate database operations:
- Dedup repository: lease-based exactly-once processing with stale reclaim and startup reset.
- Cursor repository: monotonic SSE cursor advancement with CAS.
- Mapping repository: identity and session mapping with partial unique indexes ensuring one active session per conversation.
- Outbox repository: durable tool result storage before posting callbacks.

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
IDENTITIES ||--o{ SESSIONS : "owns"
SESSIONS ||--o{ SSE_CURSORS : "has"
SESSIONS ||--o{ TOOL_OUTBOX : "produces"
IDENTITIES ||--o{ ISSUED_TOKENS : "issued_to"
```

**Diagram sources**
- [store_models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)
- [store_repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)

**Section sources**
- [store_repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [store_models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

### Admin API and Bootstrap
The admin API exposes bearer-guarded endpoints for template bootstrap, identity creation, and file upload. It delegates to the admin client and forward client, translating upstream errors into HTTP responses.

```mermaid
sequenceDiagram
participant Admin as "Admin Client"
participant Router as "Admin Router"
participant TM as "Token Manager"
participant FC as "Forward Client"
Router->>Admin : ensure_template(name, model, environment_id)
Admin->>TM : admin_sat()
TM-->>Admin : administrator token
Admin->>Admin : POST /templates with idempotency key
Admin-->>Router : template_id or 409 resolution
Router->>Admin : ensure_identity(external_id, name, metadata)
Admin->>TM : admin_sat()
Admin->>Admin : POST /identities with idempotency key
Admin-->>Router : identity_id
Router->>FC : upload_file(identity_id, content, filename)
FC-->>Router : file_id
```

**Diagram sources**
- [admin_api.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [admin_client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [forward_client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

**Section sources**
- [admin_api.py:1-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L78)
- [admin_client.py:1-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L1-L139)

### Custom Tool Execution and Business Integration
Custom tools execute business actions durably:
- Claim the tool event in the outbox.
- Execute the business action if not already completed.
- Persist the result.
- Post the result back to Qoder with an idempotency key.

Caller scoping ensures users cannot access other customers’ data, and WhatsApp outreach is restricted to the current conversation.

```mermaid
flowchart TD
Event["user.custom_tool_result event"] --> Claim["OutboxRepo.claim(tool_event_id)"]
Claim --> DoneCheck{"Already done?"}
DoneCheck --> |Yes| ReplayPost["Replay post with stored result"]
DoneCheck --> |No| Execute["Execute business action"]
Execute --> Complete["OutboxRepo.complete(result)"]
Complete --> PostResult["ForwardClient.submit_event(USER_CUSTOM_TOOL_RESULT)"]
ReplayPost --> PostResult
```

**Diagram sources**
- [tool_executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [store_repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)
- [business_client.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [tool_executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [business_client.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)

### MCP Bridge
The MCP bridge builds a Streamable HTTP server exposing business tools. Authentication is provided by bearer tokens resolved through a registry, and customer scoping is enforced based on authenticated claims.

```mermaid
sequenceDiagram
participant Caller as "MCP Caller"
participant MCP as "MCP Bridge"
participant Auth as "Auth Middleware"
participant Biz as "BusinessClient"
Caller->>MCP : Tool call with customer_id
MCP->>Auth : get_access_token()
Auth-->>MCP : Claims (identity or workspace)
MCP->>Biz : lookup_order/search_kb(caller, args)
Biz-->>MCP : Result or permission error
MCP-->>Caller : Tool response
```

**Diagram sources**
- [mcp_server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [business_client.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [mcp_server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)

## Dependency Analysis
The main dependency relationships are:
- `app.py` depends on configuration, admin client, forward client, turn service, telecom adapter, token manager, repositories, and MCP bridge.
- `turn_service.py` depends on admin client, forward client, mapping/dedup/cursor/outbox repositories, settings, and optional business client.
- `forward_client.py` depends on httpx and SSE library; it does not depend on repositories.
- `token_manager.py` depends on httpx, secrets provider, settings, and SQLAlchemy models.
- `telecom_adapter.py` depends on AgentDuet SDK, turn service, and dedup repository.
- `admin_client.py` depends on httpx, token manager, and mapping repository.
- `store_repos.py` depends on SQLAlchemy models and async sessions.
- `tools/executor.py` depends on forward client, outbox repository, and business client.
- `mcp_bridge/server.py` depends on MCP SDK, auth middleware, and business client.

```mermaid
graph LR
App["app.py"] --> Config["config.py"]
App --> AdminClient["admin/client.py"]
App --> ForwardClient["forward/client.py"]
App --> TurnService["forward/turn.py"]
App --> TelecomAdapter["telecom/adapter.py"]
App --> TokenManager["tokens/manager.py"]
App --> StoreRepos["store/repos.py"]
App --> MCP["mcp_bridge/server.py"]
TurnService --> AdminClient
TurnService --> ForwardClient
TurnService --> StoreRepos
TurnService --> BusinessClient["tools/business.py"]
TelecomAdapter --> TurnService
TelecomAdapter --> StoreRepos
AdminClient --> TokenManager
AdminClient --> StoreRepos
TokenManager --> StoreModels["store/models.py"]
ToolExecutor["tools/executor.py"] --> BusinessClient
ToolExecutor --> StoreRepos
MCP --> BusinessClient
```

**Diagram sources**
- [app.py:21-34](file://b3-qoder-backend/src/b3_backend/app.py#L21-L34)
- [turn_service.py:25-33](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L25-L33)
- [telecom_adapter.py:35-37](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L35-L37)
- [admin_client.py:14-17](file://b3-qoder-backend/src/b3_backend/admin/client.py#L14-L17)
- [token_manager.py:20-22](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L20-L22)
- [tool_executor.py:21-24](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L21-L24)
- [mcp_server.py:24-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L24-L25)

**Section sources**
- [app.py:21-34](file://b3-qoder-backend/src/b3_backend/app.py#L21-L34)
- [turn_service.py:25-33](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L25-L33)
- [telecom_adapter.py:35-37](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L35-L37)
- [admin_client.py:14-17](file://b3-qoder-backend/src/b3_backend/admin/client.py#L14-L17)
- [token_manager.py:20-22](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L20-L22)
- [tool_executor.py:21-24](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L21-L24)
- [mcp_server.py:24-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L24-L25)

## Performance Considerations
- **Concurrent conversations**: Per-conversation locks in the telecom adapter allow multiple users to be processed concurrently while keeping each user’s turns serial.
- **Async I/O**: HTTP requests, SSE streaming, and database operations use async patterns to avoid blocking the event loop.
- **Connection reuse**: A single shared `httpx.AsyncClient` reduces connection overhead.
- **Token caching**: Administrator and identity SATs are cached with skew-based refresh to reduce auth churn.
- **Retry and backoff**: Transient network and upstream errors are retried with bounded delays.
- **Crash safety**: Dedup leases, SSE cursor CAS, and outbox persistence ensure safe recovery without duplication or loss.
- **Timeout control**: Turns have a configurable timeout to prevent long-running sessions from holding resources indefinitely.

[No sources needed since this section provides general guidance]

## Security and Cross-Cutting Concerns
- **Authentication**:
  - Admin API requires a bearer token validated by FastAPI dependency.
  - Qoder Forward and OpenAPI calls use Administrator SAT and per-identity SATs managed by the token manager.
  - MCP bridge uses bearer tokens with a registry and enforces customer scoping based on authenticated claims.
- **Authorization**:
  - Business API calls enforce caller scoping; order ownership is checked locally.
  - MCP tools reject mismatched customer IDs between claims and arguments.
  - WhatsApp outreach is bound to the caller’s conversation and cannot target arbitrary recipients.
- **Secrets management**:
  - Secrets are loaded from environment variables or a secrets provider.
  - Only token metadata is persisted; SAT strings remain in process memory.
- **Monitoring**:
  - Prometheus metrics are not implemented in the analyzed files. Monitoring should be added around HTTP request latency, SSE reconnect rates, token refresh counts, dedup claim throughput, and business API error rates.
- **Error handling**:
  - Domain-specific exceptions distinguish session busy, identity disabled, budget exceeded, permission denied, and business errors.
  - Upstream HTTP errors are translated into structured exceptions and HTTP responses where appropriate.
  - SSE consumer releases dedup leases on handler failures to enable redelivery.

**Section sources**
- [admin_api.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [token_manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [mcp_server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business_client.py:33-50](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L50)
- [tool_executor.py:79-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L110)
- [sse_consumer.py:115-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L115-L129)

## Scalability and Deployment Topology
- **Horizontal scaling**:
  - Stateless HTTP endpoints can scale horizontally behind a load balancer.
  - Stateful components like session mapping, dedup, and cursors require a shared relational database.
  - Token manager caches are process-local; restarts trigger reissuance, which is acceptable given metadata persistence.
- **Database requirements**:
  - Supports SQLite for local development and PostgreSQL for production.
  - Partial unique indexes enforce one active session per conversation.
  - Dedup and cursor tables provide durability for exactly-once processing and monotonic replay.
- **Deployment topology options**:
  - Single-process deployment: One container running FastAPI, AgentDuet, and background tasks.
  - Multi-replica deployment: Multiple replicas sharing the same database; per-conversation locks are process-local but sufficient because serialization is per conversation key.
  - Isolated MCP deployment: MCP bridge can be mounted inside the main app or run standalone.
- **Configuration**:
  - Environment-driven settings include database URL, AgentDuet credentials, Qoder API URLs, token TTLs, HTTP host/port, MCP mount path, and allowed hosts for DNS rebinding protection.

**Section sources**
- [config.py:8-50](file://b3-qoder-backend/src/b3_backend/config.py#L8-L50)
- [store_models.py:38-55](file://b3-qoder-backend/src/b3_backend/store/models.py#L38-L55)
- [app.py:138-175](file://b3-qoder-backend/src/b3_backend/app.py#L138-L175)
- [mcp_server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

## Troubleshooting Guide
Common issues and diagnostics:
- **WhatsApp messages not processed**:
  - Verify AgentDuet configuration and connector UUID.
  - Check that the adapter registered handlers and is connected.
  - Confirm dedup claims are succeeding and not permanently skipping messages.
- **Turn timeouts**:
  - Inspect `forward_turn_timeout_seconds`; long agent processing may exceed the limit.
  - Review SSE consumer logs for premature EOF or reconnect loops.
- **Qoder 401 errors**:
  - Token manager should invalidate cached tokens; verify admin SAT exchange and identity SAT issuance.
  - Ensure SA key secrets are correctly loaded.
- **Session busy or identity disabled**:
  - Session busy indicates a concurrent turn; the adapter serializes per conversation.
  - Identity disabled is terminal for the turn; surface the error and avoid retries.
- **Budget exceeded**:
  - Increase session budget or adjust template configuration.
- **File upload failures**:
  - Validate file size against the 500 MiB limit.
  - Check Forward client upload endpoint availability and identity permissions.
- **MCP authentication errors**:
  - Verify bearer token registry and allowed hosts configuration.
  - Ensure customer_id matches authenticated identity claims.

**Section sources**
- [telecom_adapter.py:101-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L101-L187)
- [turn_service.py:169-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L169-L187)
- [forward_client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [token_manager.py:66-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L125)
- [admin_api.py:52-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L78)
- [mcp_server.py:96-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L96-L116)

## Conclusion
The B3 Networks Qoder Integration Backend implements a clean layered architecture with clear separation between HTTP API, telecom adapter, business logic, data access, and external integrations. It uses async/await for concurrency, repository pattern for data abstraction, and adapter pattern for external services. Crash safety, idempotency, and caller scoping are central to its reliability and security. For production, deploy behind a reverse proxy, configure Prometheus metrics, monitor token refresh and SSE reconnect behavior, and tune timeouts and retry policies according to workload characteristics.

[No sources needed since this section summarizes without analyzing specific files]
# Troubleshooting & FAQ

<cite>
**Referenced Files in This Document**
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/__main__.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [adapter.py](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [0001_initial.py](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py)
- [test_token_manager.py](file://b3-qoder-backend/tests/unit/test_token_manager.py)
- [test_forward_client.py](file://b3-qoder-backend/tests/unit/test_forward_client.py)
- [test_whatsapp_adapter.py](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py)
- [pyproject.toml](file://b3-qoder-backend/pyproject.toml)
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
10. [Appendices](#appendices)

## Introduction
This document provides comprehensive troubleshooting and FAQ guidance for the B3 Networks Qoder Integration Backend. It focuses on diagnosing and resolving common operational issues such as connection problems with the Qoder API, WhatsApp integration failures, token management errors, and database connectivity problems. It also includes diagnostic steps for performance bottlenecks, memory leaks, resource exhaustion, error code references, log analysis techniques, debugging strategies for async operations, migration and configuration pitfalls, deployment failures, known limitations, workarounds, escalation procedures, and frequently asked questions about architecture decisions, performance tuning, and operational procedures.

## Project Structure
The backend is a FastAPI application that:
- Starts an HTTP server (Uvicorn) and a telecom edge (AgentDuet) in a single process.
- Manages tokens via a TokenManager that caches Administrator and Identity Service Account Tokens (SATs).
- Communicates with Qoder Forward REST and SSE endpoints through a ForwardClient.
- Persists mapping, deduplication, cursors, outbox, usage, and token metadata using SQLAlchemy and Alembic migrations.
- Integrates WhatsApp inbound/outbound flows through AgentDuet.

```mermaid
graph TB
subgraph "Process"
A["FastAPI App<br/>HTTP Server"]
B["Telecom Adapter<br/>AgentDuet Edge"]
C["TokenManager<br/>Admin + Identity SATs"]
D["ForwardClient<br/>Qoder Forward REST/SSE"]
E["SQLAlchemy Engine<br/>DB Session Factory"]
F["Migrations<br/>Alembic Schema"]
end
A --> C
A --> D
A --> E
B --> D
B --> E
C --> E
F --> E
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

**Section sources**
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [pyproject.toml:1-60](file://b3-qoder-backend/pyproject.toml#L1-L60)

## Core Components
- Application lifecycle and HTTP server composition: lifespan, health endpoint, MCP mounting, admin router inclusion, signal handling, and shutdown orchestration.
- Configuration via pydantic-settings with environment variables and validators.
- Database engine/session factory with SQLite pragmas for WAL and busy timeout.
- Token management for Admin and Identity SATs with caching, refresh skew, metadata persistence, invalidation, and revocation.
- Forward client for Qoder REST and SSE with retries, idempotency keys, auth error handling, and specific error mappings.
- Telecom adapter for WhatsApp inbound dispatch, per-conversation concurrency control, keep-alive session management, and retryable send logic.

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [adapter.py:53-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L53-L187)

## Architecture Overview
The system composes several services within one process:
- FastAPI exposes HTTP endpoints and mounts optional MCP app.
- Admin and forward clients use a shared httpx.AsyncClient.
- TokenManager supplies short-lived SATs to ForwardClient; invalidation triggers reissue.
- ForwardClient handles retries, idempotency, and SSE streaming.
- TelecomAdapter integrates AgentDuet for WA inbound/outbound, ensuring per-conversation serialization and at-least-once delivery with dedup.

```mermaid
sequenceDiagram
participant Client as "HTTP Client"
participant App as "FastAPI App"
participant Admin as "Admin Router"
participant TM as "TokenManager"
participant FC as "ForwardClient"
participant Q as "Qoder API"
participant TA as "TelecomAdapter"
participant AD as "AgentDuet"
Client->>App : GET /healthz
App-->>Client : {"status" : "ok"}
Client->>Admin : POST /admin/* (Bearer)
Admin->>TM : admin_sat()
TM->>Q : Exchange SA Key -> Admin SAT
Q-->>TM : access_token
TM-->>Admin : Admin SAT
Admin->>FC : create_session(...)
FC->>TM : identity_sat(identity_id)
TM->>Q : Issue Identity SAT
Q-->>TM : access_token + auth_token_id
TM-->>FC : Identity SAT
FC->>Q : POST /sessions (Idempotency-Key)
Q-->>FC : session id
FC-->>Admin : session id
TA->>AD : on_incoming_message(WA)
AD-->>TA : IncomingMessage
TA->>FC : submit_event(...)
FC->>Q : POST /sessions/{id}/events
Q-->>FC : event ids
TA->>AD : send_message(reply)
```

**Diagram sources**
- [app.py:56-62](file://b3-qoder-backend/src/b3_backend/app.py#L56-L62)
- [manager.py:66-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L125)
- [client.py:143-214](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L214)
- [adapter.py:101-147](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L101-L147)

## Detailed Component Analysis

### Token Management
TokenManager caches Admin and Identity SATs, refreshes near expiry using a configured skew, persists only metadata (auth_token_id, issued_at, expires_at, revoked_at), supports invalidation, and revocation with audit trail.

```mermaid
classDiagram
class TokenManager {
-http AsyncClient
-secrets SecretsProvider
-settings Settings
-sessions async_sessionmaker|None
-admin _CachedToken|None
-identities dict
-lock asyncio.Lock
+admin_sat() str
+identity_sat(identity_id) str
+invalidate(identity_id=None) void
+revoke(auth_token_id, reason) void
-_record_metadata(identity_id, body, expires_at) void
}
class _CachedToken {
+token str
+expires_at datetime
+auth_token_id str|None
}
class IssuedToken {
+auth_token_id str
+identity_id str
+issued_at datetime
+expires_at datetime
+revoked_at datetime|None
}
TokenManager --> _CachedToken : "caches"
TokenManager --> IssuedToken : "persists metadata"
```

**Diagram sources**
- [manager.py:43-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L43-L179)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

Common issues and solutions:
- Missing or invalid SA key: Ensure QODER_SA_KEY is set and resolvable by EnvSecretsProvider; check SecretNotFoundError and TokenError messages.
- Admin SAT exchange failure: Verify openapi base URL, network reachability, and scope; inspect HTTP status codes and error responses.
- Identity SAT issuance failure: Confirm identity exists and is enabled; verify base URL and headers; handle TokenError with identity context.
- Token not refreshing: Check sat_ttl_seconds and sat_refresh_skew_seconds; ensure cache invalidation path is triggered on 401.
- Revocation not reflected: Ensure auth_token_id is present and sessions are provided; confirm DB write succeeds and cache cleared.

**Section sources**
- [manager.py:28-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L28-L179)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [test_token_manager.py:30-134](file://b3-qoder-backend/tests/unit/test_token_manager.py#L30-L134)

### Forward Client (Qoder API)
ForwardClient implements REST calls and SSE streaming with:
- Retries for 429/5xx with exponential backoff and same Idempotency-Key.
- Automatic 401 handling: invalidate identity SAT and retry once.
- Specific error mapping: SessionBusyError (409), IdentityDisabledError (409 identity_disabled), BudgetExceededError (400 budget).
- Upload limit enforcement (500 MiB).

```mermaid
flowchart TD
Start(["Request Entry"]) --> Auth["Resolve Identity SAT"]
Auth --> Call["HTTP Request"]
Call --> Status{"Status Code?"}
Status --> |401| Invalidate["Invalidate Identity SAT"]
Invalidate --> RetryOnce["Retry Once with New Token"]
Status --> |429/5xx| Backoff["Sleep + Retry up to N"]
Status --> |200/201| Success["Return Response"]
Status --> |409| MapBusy["Map to SessionBusyError"]
Status --> |409 identity_disabled| MapDisabled["Map to IdentityDisabledError"]
Status --> |400 budget| MapBudget["Map to BudgetExceededError"]
Backoff --> Call
RetryOnce --> Call
MapBusy --> End(["Exit"])
MapDisabled --> End
MapBudget --> End
Success --> End
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [client.py:143-214](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L214)

Common issues and solutions:
- Connection timeouts or DNS resolution failures: Validate qoder_api_base_url and qoder_openapi_base_url; check network/firewall rules; increase retry_delays if needed.
- Repeated 401 loops: Ensure TokenManager.invalidate is wired; verify identity SAT issuance flow; check token provider callback.
- SessionBusyError: Caller must queue per session and retry after session.status_idle; avoid concurrent submits for the same session.
- IdentityDisabledError: Terminal for turn; surface error to caller; do not retry.
- BudgetExceededError: Increase credits via session update; inform user; stop further submissions until budget refreshed.
- Upload size exceeded: Enforce MAX_UPLOAD_BYTES; split files or compress before upload.

**Section sources**
- [client.py:33-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L244)
- [test_forward_client.py:44-160](file://b3-qoder-backend/tests/unit/test_forward_client.py#L44-L160)

### WhatsApp Integration (Telecom Adapter)
TelecomAdapter integrates AgentDuet for WA inbound/outbound:
- Per-conversation locks ensure serial turns per conversation while allowing concurrency across conversations.
- At-least-once delivery with dedup by message id; redelivery handled gracefully.
- Keep-alive session ensures long-running turns stay alive.
- Retryable sends for overflow/timeout and back-pressure codes; terminal failures release lease.

```mermaid
sequenceDiagram
participant WA as "WhatsApp Webhook"
participant AD as "AgentDuet SDK"
participant TA as "TelecomAdapter"
participant TS as "TurnService"
participant FC as "ForwardClient"
participant Q as "Qoder API"
WA->>AD : IncomingMessage
AD->>TA : on_incoming_message(msg)
TA->>TA : Dedup claim("wa_msg", msg.id)
alt Claimed
TA->>TS : run_turn(external_id, conversation, text, message_id, outreach)
TS->>FC : submit_event(...)
FC->>Q : POST /sessions/{id}/events
Q-->>FC : event ids
TS-->>TA : reply
TA->>AD : send_message(reply)
AD-->>WA : Reply delivered
else Not Claimed
TA-->>AD : Ignore (redelivery)
end
```

**Diagram sources**
- [adapter.py:95-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L95-L187)
- [client.py:194-214](file://b3-qoder-backend/src/b3_backend/forward/client.py#L194-L214)

Common issues and solutions:
- Messages not processed: Check non-WA network filtering and payload type; ensure text body present; verify dedup claim success.
- Head-of-line blocking: Ensure handler returns immediately and tasks are dispatched into TaskGroup; per-conversation lock prevents cross-conversation stalls.
- Send failures: Handle OutboundOverflowError, RequestTimeoutError, and OUTBOUND_MSG_OVERFLOW result; retry with same client_msg_id; terminal errors release lease.
- Redeliveries causing duplicates: Rely on dedup; ensure mark_done is reached; exceptions release lease for safe retry.

**Section sources**
- [adapter.py:1-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L1-L187)
- [test_whatsapp_adapter.py:132-286](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L132-L286)

### Database Connectivity and Migrations
Database layer uses SQLAlchemy async engine with SQLite pragmas for WAL and busy_timeout; migrations define schema for identities, sessions, dedup, sse_cursors, tool_outbox, usage_ledger, session_usage, and issued_tokens.

```mermaid
flowchart TD
Init["Build Engine"] --> Dialect{"SQLite?"}
Dialect --> |Yes| Pragmas["Set journal_mode=WAL<br/>busy_timeout=5000"]
Dialect --> |No| Skip["Skip SQLite-specific pragmas"]
Pragmas --> Sessions["Create SessionFactory"]
Skip --> Sessions
Sessions --> Migrate["Run Alembic Migrations"]
Migrate --> Ready["Ready for Queries"]
```

**Diagram sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

Common issues and solutions:
- SQLite busy errors: WAL mode and busy_timeout mitigate contention; ensure proper connection pooling and avoid long transactions.
- Migration failures: Verify alembic.ini and env setup; ensure schema matches models; run upgrade before starting app.
- Session leak or stale connections: Use expire_on_commit=False; dispose engine on shutdown; monitor pool metrics.

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)

## Dependency Analysis
Key runtime dependencies include FastAPI, Uvicorn, httpx, httpx-sse, websockets, agentduet, sqlalchemy[asyncio], asyncpg, aiosqlite, alembic, pydantic-settings, structlog, prometheus-client, soxr.

```mermaid
graph TB
P["pyproject.toml Dependencies"]
FA["fastapi"]
UV["uvicorn"]
HX["httpx"]
SSE["httpx-sse"]
WS["websockets"]
AD["agentduet"]
SA["sqlalchemy[asyncio]"]
APG["asyncpg"]
ASQL["aiosqlite"]
AL["alembic"]
PS["pydantic-settings"]
SL["structlog"]
PM["prometheus-client"]
SR["soxr"]
P --> FA
P --> UV
P --> HX
P --> SSE
P --> WS
P --> AD
P --> SA
P --> APG
P --> ASQL
P --> AL
P --> PS
P --> SL
P --> PM
P --> SR
```

**Diagram sources**
- [pyproject.toml:6-22](file://b3-qoder-backend/pyproject.toml#L6-L22)

Operational implications:
- Version pinning reduces drift; ensure Python 3.12 compatibility.
- Prometheus client available for metrics; structlog recommended for structured logs.
- WebSocket and SSE libraries required for real-time flows.

**Section sources**
- [pyproject.toml:1-60](file://b3-qoder-backend/pyproject.toml#L1-L60)

## Performance Considerations
- Concurrency model: Single-process with asyncio; per-conversation locks prevent head-of-line blocking while maintaining serial turns per conversation.
- Retries and backoff: ForwardClient and TelecomAdapter implement bounded retries; tune retry_delays and send_retry_delays based on upstream latency.
- Database tuning: SQLite WAL and busy_timeout improve read/write throughput under contention; consider PostgreSQL for high concurrency.
- Memory usage: Avoid large payloads; enforce upload limits; reuse httpx.AsyncClient; minimize object creation in hot paths.
- Metrics and logging: Enable structlog and prometheus-client; expose health endpoint; monitor request latencies and error rates.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Error Codes and Exceptions Reference
- ForwardError: Base exception for ForwardClient failures; carries status_code and code.
- SessionBusyError: 409 conflict; session processing; queue and retry after idle.
- IdentityDisabledError: 409 identity_disabled; terminal; do not retry.
- BudgetExceededError: 400 budget exceeded; increase credits; stop submissions.
- TokenError: Token issuance failed; bad SA key, upstream error, malformed response.

Diagnostic tips:
- Inspect HTTP status codes and error bodies; map to specific exceptions.
- Log context including identity_id, session_id, and idempotency_key.
- For 401, ensure invalidation path is invoked and token provider refreshed.

**Section sources**
- [client.py:33-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L141)
- [manager.py:28-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L28-L179)

### Connection Problems with Qoder API
Symptoms:
- Timeouts, DNS failures, or repeated 429/5xx.
- 401 loops despite valid credentials.

Steps:
- Validate qoder_api_base_url and qoder_openapi_base_url.
- Check network reachability and firewall rules.
- Confirm SA key validity and scopes.
- Tune retry_delays; ensure Idempotency-Key consistency.
- Verify TokenManager.invalidate wiring and token provider callback.

**Section sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [manager.py:66-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L125)

### WhatsApp Integration Failures
Symptoms:
- Inbound messages ignored or not processed.
- Outbound replies not delivered or duplicated.
- Head-of-line blocking across conversations.

Steps:
- Ensure incoming messages are WA network and contain text body.
- Verify dedup claim/mark_done flow; exceptions release lease.
- Check per-conversation locks; ensure handlers return quickly.
- Handle retryable send errors; use same client_msg_id for resend.
- Monitor keep_alive usage during long turns.

**Section sources**
- [adapter.py:95-187](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L95-L187)
- [test_whatsapp_adapter.py:132-286](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L132-L286)

### Token Management Issues
Symptoms:
- TokenError on admin or identity SAT requests.
- Stale tokens causing 401.
- Revocation not taking effect.

Steps:
- Confirm QODER_SA_KEY resolvable by EnvSecretsProvider.
- Check sat_ttl_seconds and sat_refresh_skew_seconds settings.
- Ensure invalidate called on 401; verify token provider callback.
- Verify auth_token_id presence and DB write for metadata.
- Test revoke path and cache clearing.

**Section sources**
- [manager.py:66-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L179)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [test_token_manager.py:30-134](file://b3-qoder-backend/tests/unit/test_token_manager.py#L30-L134)

### Database Connectivity Problems
Symptoms:
- SQLite busy errors or lock contention.
- Migration failures preventing startup.
- Session leaks or stale connections.

Steps:
- Ensure WAL mode and busy_timeout applied for SQLite.
- Run Alembic migrations before starting app.
- Use expire_on_commit=False; dispose engine on shutdown.
- Monitor connection pool metrics; adjust pool sizes if needed.

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

### Diagnostic Steps for Performance Bottlenecks, Memory Leaks, Resource Exhaustion
- Enable structured logging with structlog; capture request/response contexts.
- Expose Prometheus metrics; track latency percentiles, error rates, and queue lengths.
- Profile async tasks; identify long-running turns and blocked locks.
- Monitor memory growth; avoid retaining large payloads; enforce upload limits.
- Tune retry delays and backoff; reduce unnecessary retries.

[No sources needed since this section provides general guidance]

### Debugging Strategies for Async Operations
- Use asyncio.TaskGroup for coordinated lifecycle; ensure tasks complete before shutdown.
- Add per-conversation locks to serialize turns; verify no cross-conversation blocking.
- Instrument retry loops; log attempt counts and delays.
- Validate keep_alive usage for long-running sessions.

**Section sources**
- [app.py:166-175](file://b3-qoder-backend/src/b3_backend/app.py#L166-L175)
- [adapter.py:80-147](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L80-L147)

### Migration Issues
- Schema mismatch between models and DB: Run Alembic upgrade; verify revision chain.
- Missing indexes or constraints: Check initial migration definitions; add missing indices.
- Data integrity: Validate unique constraints on conversations and identity mappings.

**Section sources**
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)

### Configuration Problems
- Required fields missing or invalid: Ensure AGENTDUET_CONNECTOR_UUID non-empty; ADMIN_API_TOKEN >= 16 chars; SAT TTL within range.
- Environment variable sourcing: Verify .env file encoding and overrides for secrets.
- MCP host allowlist: Configure mcp_allowed_hosts when behind public domain.

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

### Deployment Failures
- Signal handling conflicts: Ensure app.run owns SIGINT/SIGTERM; uvicorn should not install handlers.
- Shutdown ordering: Stop HTTP intake, disconnect AgentDuet, let in-flight handlers finish, dispose engine.
- Health checks: Use /healthz for readiness/liveness probes.

**Section sources**
- [app.py:65-175](file://b3-qoder-backend/src/b3_backend/app.py#L65-L175)
- [__main__.py:8-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L16)

### Known Limitations and Workarounds
- SQLite concurrency limits: Prefer PostgreSQL for high load; tune WAL and busy_timeout for SQLite.
- Upload size cap: Enforce 500 MiB limit; split large files or compress.
- WA send back-pressure: Retry with same client_msg_id; monitor queue depth.
- Token cache lifetime: Adjust sat_ttl_seconds and sat_refresh_skew_seconds; invalidate on auth errors.

[No sources needed since this section provides general guidance]

### Escalation Procedures
- Collect logs with context: identity_id, session_id, message_id, idempotency_key.
- Reproduce with minimal payload; isolate component (TokenManager, ForwardClient, TelecomAdapter).
- Validate configuration and environment variables; test against staging endpoints.
- Engage support with error traces, HTTP status codes, and retry behavior.

[No sources needed since this section provides general guidance]

## Conclusion
This guide consolidates troubleshooting strategies, error references, and operational best practices for the B3 Networks Qoder Integration Backend. By following the diagnostic steps and leveraging the provided diagrams and source references, operators can resolve common issues efficiently, optimize performance, and maintain reliable integrations with Qoder and WhatsApp.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Frequently Asked Questions

- Why does my WA message get ignored?
  - Non-WA network or missing text body; check adapter filtering and payload structure.

- How do I prevent duplicate replies?
  - Use same client_msg_id for resend; rely on dedup and server-side dedup.

- What causes SessionBusyError?
  - Concurrent submits to the same session; queue and retry after idle.

- How do I handle budget exceeded?
  - Increase credits via session update; stop submissions until refreshed.

- Why am I seeing repeated 401 errors?
  - Ensure TokenManager.invalidate is wired; verify token provider callback and SA key validity.

- How do I tune retries?
  - Adjust retry_delays and send_retry_delays; monitor upstream latency and error rates.

- What database settings help with SQLite contention?
  - WAL mode and busy_timeout; consider PostgreSQL for higher concurrency.

- How do I validate configuration?
  - Check field validators for connector UUID, admin token length, and SAT TTL range.

- How do I ensure clean shutdown?
  - Own signal handlers; stop HTTP intake; disconnect AgentDuet; dispose engine.

[No sources needed since this section provides general guidance]
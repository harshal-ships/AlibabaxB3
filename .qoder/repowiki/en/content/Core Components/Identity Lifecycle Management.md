# Identity Lifecycle Management

<cite>
**Referenced Files in This Document**
- [lifecycle.py](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/admin/client.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [0002_identity_lifecycle.py](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [test_admin_lifecycle.py](file://b3-qoder-backend/tests/unit/test_admin_lifecycle.py)
- [test_token_manager.py](file://b3-qoder-backend/tests/unit/test_token_manager.py)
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
This document explains the Identity Lifecycle Management subsystem that synchronizes identity state with a remote Forward service, manages short-lived Service Account Tokens (SATs), and persists mapping metadata for identities and sessions. It covers enable/disable, clear, delete, config overrides, token issuance and revocation, and how local state is kept consistent with remote outcomes.

## Project Structure
The lifecycle feature spans several modules:
- HTTP API layer exposes admin endpoints for lifecycle operations.
- Admin client calls the remote Forward API using an Administrator SAT.
- Token manager issues and caches Administrator and per-Identity SATs, records metadata, and supports revocation.
- Mapping repository persists identity mappings, session archives, and soft-deletion tombstones.
- Database models define identities, sessions, and issued token metadata.
- Migration adds soft-delete support and adjusts referential integrity.

```mermaid
graph TB
subgraph "HTTP Layer"
A["http_api/admin.py"]
end
subgraph "Lifecycle Orchestration"
B["admin/lifecycle.py"]
end
subgraph "Remote Client"
C["admin/client.py"]
end
subgraph "Token Management"
D["tokens/manager.py"]
end
subgraph "Persistence"
E["store/repos.py"]
F["store/models.py"]
end
subgraph "Migration"
G["migrations/versions/0002_identity_lifecycle.py"]
end
A --> B
B --> C
B --> E
B --> D
C --> D
E --> F
G --> F
```

**Diagram sources**
- [admin.py:1-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L162)
- [lifecycle.py:1-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L1-L74)
- [client.py:1-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L1-L266)
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [models.py:1-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L139)
- [0002_identity_lifecycle.py:1-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L1-L47)

**Section sources**
- [admin.py:1-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L162)
- [lifecycle.py:1-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L1-L74)
- [client.py:1-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L1-L266)
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [models.py:1-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L139)
- [0002_identity_lifecycle.py:1-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L1-L47)

## Core Components
- IdentityLifecycle orchestrates remote-first operations and mirrors results locally.
- AdminClient handles retries, idempotency keys where applicable, and 401 refresh flows.
- TokenManager caches Administrator and per-Identity SATs, persists metadata only, and supports revocation.
- MappingRepo provides safe persistence for identity mappings, session archival, and soft deletion.
- Models define identities, sessions, and issued token metadata; migration ensures soft delete compatibility.

Key behaviors:
- Remote failure never mutates local state; local changes occur only after successful remote calls.
- Disable/enable mirror enabled flags; clear archives sessions; delete tombstones mapping while retaining history.
- SAT caching uses skew-based refresh to avoid expiry races; invalidation forces re-issue.

**Section sources**
- [lifecycle.py:1-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L1-L74)
- [client.py:1-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L1-L266)
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)
- [repos.py:165-304](file://b3-qoder-backend/src/b3_backend/store/repos.py#L165-L304)
- [models.py:25-67](file://b3-qoder-backend/src/b3_backend/store/models.py#L25-L67)
- [0002_identity_lifecycle.py:1-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L1-L47)

## Architecture Overview
The lifecycle flow is remote-first: every operation calls the Forward Admin API before touching local state. After success, local mappings and token caches are updated.

```mermaid
sequenceDiagram
participant Client as "Admin API Caller"
participant Router as "http_api/admin.py"
participant Lifecycle as "admin/lifecycle.py"
participant Admin as "admin/client.py"
participant Tokens as "tokens/manager.py"
participant Repo as "store/repos.py"
participant DB as "store/models.py"
Client->>Router : POST /admin/identities/{id}/disable
Router->>Lifecycle : disable(identity_id)
Lifecycle->>Admin : disable_identity(identity_id)
Admin->>Tokens : admin_sat()
Tokens-->>Admin : Administrator SAT
Admin->>Admin : retry/401 refresh loop
Admin-->>Lifecycle : {id, enabled : false}
Lifecycle->>Repo : set_identity_enabled(False)
Lifecycle->>Tokens : invalidate(identity_id)
Repo->>DB : update identities.enabled
Lifecycle-->>Router : result
Router-->>Client : 200 OK
```

**Diagram sources**
- [admin.py:102-108](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L102-L108)
- [lifecycle.py:33-38](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L33-L38)
- [client.py:151-158](file://b3-qoder-backend/src/b3_backend/admin/client.py#L151-L158)
- [manager.py:66-90](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L90)
- [repos.py:216-222](file://b3-qoder-backend/src/b3_backend/store/repos.py#L216-L222)
- [models.py:25-38](file://b3-qoder-backend/src/b3_backend/store/models.py#L25-L38)

## Detailed Component Analysis

### IdentityLifecycle Orchestration
IdentityLifecycle coordinates remote operations and local synchronization:
- disable: calls remote disable, sets local enabled=False, invalidates cached SAT.
- enable: calls remote enable, sets local enabled=True, invalidates cached SAT.
- clear: calls remote clear, archives sessions locally, invalidates cached SAT.
- delete: calls remote delete, soft-deletes mapping and archives sessions in one transaction, invalidates cached SAT.
- upsert_config: forwards config overrides without local mirror; no fixed idempotency key.

```mermaid
flowchart TD
Start([Operation Entry]) --> RemoteCall["Call Forward Admin API"]
RemoteCall --> Success{"Remote Success?"}
Success --> |No| ReturnError["Return Error (no local mutation)"]
Success --> |Yes| LocalSync["Mirror State Locally"]
LocalSync --> Invalidate["Invalidate Cached SAT(s)"]
Invalidate --> Log["Log Outcome"]
Log --> End([Operation Exit])
```

**Diagram sources**
- [lifecycle.py:33-59](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L33-L59)

**Section sources**
- [lifecycle.py:1-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L1-L74)

### AdminClient Remote Operations
AdminClient encapsulates:
- Template bootstrap and identity ensure with idempotency keys and conflict resolution.
- Identity lifecycle endpoints: disable, enable, clear, delete, and config upsert.
- Retry policy for 429/5xx and automatic 401 refresh by invalidating admin SAT.

```mermaid
classDiagram
class AdminClient {
+ensure_template(name, model, environment_id) str
+ensure_identity(external_id, name, metadata) str
+disable_identity(identity_id) dict
+enable_identity(identity_id) dict
+clear_identity(identity_id, reason) dict
+delete_identity(identity_id) dict
+upsert_identity_config(identity_id, template_id, identity_config, name, metadata) dict
-_request(method, path, json, params, idempotency_key) Response
}
```

**Diagram sources**
- [client.py:34-202](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L202)

**Section sources**
- [client.py:1-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L1-L266)

### TokenManager SAT Issuance and Revocation
TokenManager manages:
- Administrator SAT exchange with scope and TTL.
- Per-Identity SAT issuance using SA Key, not Administrator SAT.
- In-memory caching with skew-based refresh; metadata persisted to database.
- Invalidations and revocation with audit trail via revoked_at.

```mermaid
classDiagram
class TokenManager {
+admin_sat() str
+identity_sat(identity_id) str
+invalidate(identity_id) void
+revoke(auth_token_id, reason) void
-_record_metadata(identity_id, body, expires_at) void
}
class _CachedToken {
+token str
+expires_at datetime
+auth_token_id str
}
TokenManager --> _CachedToken : "caches"
```

**Diagram sources**
- [manager.py:43-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L43-L179)

**Section sources**
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)

### Mapping Repository and Soft Delete Semantics
MappingRepo provides:
- Identity mapping save with stale correction and revival on re-creation.
- Enabled flag updates.
- Session archival on clear and delete.
- Soft delete tombstone for identities while preserving historical sessions.

Database models and migration:
- Identity includes deleted_at for soft delete.
- Sessions have no FK to identities to preserve historical links after delete/re-create.
- Migration drops FK and adds index for performance.

```mermaid
erDiagram
IDENTITIES {
string external_id PK
string identity_id UK
boolean enabled
datetime deleted_at
datetime created_at
datetime updated_at
}
SESSIONS {
string session_id PK
string identity_id
string conversation
boolean archived
datetime last_turn_at
datetime created_at
}
ISSUED_TOKENS {
string auth_token_id PK
string identity_id
datetime issued_at
datetime expires_at
datetime revoked_at
}
IDENTITIES ||--o{ SESSIONS : "historical link (no FK)"
IDENTITIES ||--o{ ISSUED_TOKENS : "metadata only"
```

**Diagram sources**
- [models.py:25-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L25-L139)
- [0002_identity_lifecycle.py:17-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L47)

**Section sources**
- [repos.py:165-304](file://b3-qoder-backend/src/b3_backend/store/repos.py#L165-L304)
- [models.py:25-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L25-L139)
- [0002_identity_lifecycle.py:1-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L1-L47)

### HTTP API Endpoints
Admin router exposes:
- Template bootstrap and identity ensure.
- File upload under identity SAT.
- Lifecycle endpoints: disable, enable, clear, delete, config upsert.
- Usage report and stats endpoints.

```mermaid
sequenceDiagram
participant Client as "Admin API Caller"
participant Router as "http_api/admin.py"
participant Lifecycle as "admin/lifecycle.py"
participant Admin as "admin/client.py"
participant Tokens as "tokens/manager.py"
participant Repo as "store/repos.py"
Client->>Router : DELETE /admin/identities/{id}
Router->>Lifecycle : delete(identity_id)
Lifecycle->>Admin : delete_identity(identity_id)
Admin->>Tokens : admin_sat()
Admin-->>Lifecycle : {id, deleted : true}
Lifecycle->>Repo : soft_delete_identity(identity_id)
Repo->>Repo : archive sessions + tombstone mapping
Lifecycle->>Tokens : invalidate(identity_id)
Lifecycle-->>Router : result
Router-->>Client : 200 OK
```

**Diagram sources**
- [admin.py:125-130](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L125-L130)
- [lifecycle.py:54-59](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L54-L59)
- [client.py:172-178](file://b3-qoder-backend/src/b3_backend/admin/client.py#L172-L178)
- [repos.py:233-246](file://b3-qoder-backend/src/b3_backend/store/repos.py#L233-L246)
- [manager.py:144-150](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L144-L150)

**Section sources**
- [admin.py:1-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L162)

## Dependency Analysis
Key dependencies:
- HTTP API depends on AdminClient, IdentityLifecycle, Settings, and optional ForwardClient.
- IdentityLifecycle depends on AdminClient, MappingRepo, and TokenManager.
- AdminClient depends on TokenManager and MappingRepo.
- TokenManager depends on SecretsProvider, Settings, and optionally async sessionmaker.
- MappingRepo depends on SQLAlchemy models and sessionmaker.

```mermaid
graph LR
AdminAPI["http_api/admin.py"] --> Lifecycle["admin/lifecycle.py"]
Lifecycle --> AdminClient["admin/client.py"]
Lifecycle --> MappingRepo["store/repos.py"]
Lifecycle --> TokenManager["tokens/manager.py"]
AdminClient --> TokenManager
AdminClient --> MappingRepo
TokenManager --> Settings["config.py"]
MappingRepo --> Models["store/models.py"]
```

**Diagram sources**
- [admin.py:1-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L162)
- [lifecycle.py:1-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L1-L74)
- [client.py:1-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L1-L266)
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [models.py:1-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L139)
- [config.py:1-90](file://b3-qoder-backend/src/b3_backend/config.py#L1-L90)

**Section sources**
- [admin.py:1-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L162)
- [lifecycle.py:1-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L1-L74)
- [client.py:1-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L1-L266)
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [models.py:1-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L139)
- [config.py:1-90](file://b3-qoder-backend/src/b3_backend/config.py#L1-L90)

## Performance Considerations
- SAT caching reduces upstream calls; skew-based refresh avoids expiry races.
- MappingRepo uses partial unique indexes to enforce at most one active session per conversation.
- Migration adds index on sessions.identity_id to optimize lookups after dropping FK.
- AdminClient retry delays mitigate transient 429/5xx errors; bounded retries prevent unbounded waits.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Remote 409 during disable: local state remains unchanged; verify upstream read-only status and retry later.
- 401 responses: AdminClient automatically invalidates admin SAT and retries once; ensure secrets provider returns valid SA Key.
- Token issuance failures: check SA Key validity and response payload; TokenError indicates bad response or upstream error.
- Clear vs Delete semantics: clear archives sessions but keeps identity; delete tombstones mapping and archives sessions while retaining history.
- Config upsert behavior: omitted fields keep values; null restores inheritance; no fixed idempotency key.

Validation references:
- Tests confirm remote-first sync, cache invalidation, and correct HTTP semantics.
- Token tests validate issuer identity (SA Key), metadata persistence, and invalidation behavior.

**Section sources**
- [test_admin_lifecycle.py:66-179](file://b3-qoder-backend/tests/unit/test_admin_lifecycle.py#L66-L179)
- [test_token_manager.py:30-134](file://b3-qoder-backend/tests/unit/test_token_manager.py#L30-L134)

## Conclusion
The Identity Lifecycle Management system enforces a robust remote-first synchronization strategy, ensuring local state consistency through careful sequencing, transactional updates, and token cache invalidation. It supports full lifecycle operations (enable/disable/clear/delete), configuration overrides, and secure SAT management with auditability. The design balances resilience (retries, 401 refresh), correctness (soft delete, archival), and performance (indexes, caching).

[No sources needed since this section summarizes without analyzing specific files]
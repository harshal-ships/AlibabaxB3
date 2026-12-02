# Data Layer & Repository Pattern

<cite>
**Referenced Files in This Document**
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [alembic.ini](file://b3-qoder-backend/alembic.ini)
- [env.py](file://b3-qoder-backend/src/b3_backend/migrations/env.py)
- [0001_initial.py](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py)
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
This document explains the data layer architecture built around the repository pattern. It covers database engine setup, SQLAlchemy ORM configuration, async session management, repository implementations for sessions, mappings, cursors, and outbox messages, migration strategy with Alembic, schema design principles, query construction patterns, transaction management, and performance optimization techniques including connection pooling, indexing strategies, and consistency patterns for distributed operations.

The system uses an asynchronous SQLAlchemy stack with SQLite by default and is designed to work on PostgreSQL as well. The repository layer encapsulates persistence logic behind domain-oriented interfaces, while migrations define the evolving schema.

## Project Structure
The data layer lives under `src/b3_backend/store` and is supported by configuration and migration files:

- Configuration: `config.py` defines runtime settings, including the database URL.
- Database engine and session factory: `store/db.py`.
- ORM models: `store/models.py`.
- Repositories: `store/repos.py`.
- Migrations: `migrations/env.py`, `migrations/versions/0001_initial.py`, and `alembic.ini`.

```mermaid
graph TB
Config["Settings<br/>database_url"] --> Engine["AsyncEngine"]
Engine --> SessionMaker["async_sessionmaker"]
RepoDedup["DedupRepo"] --> SessionMaker
RepoCursor["CursorRepo"] --> SessionMaker
RepoMapping["MappingRepo"] --> SessionMaker
RepoOutbox["OutboxRepo"] --> SessionMaker
RepoLedger["LedgerRepo"] --> SessionMaker
Models["ORM Models<br/>Base + Tables"] --> RepoDedup
Models --> RepoCursor
Models --> RepoMapping
Models --> RepoOutbox
Models --> RepoLedger
```

**Diagram sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)

**Section sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:16-19](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L19)

## Core Components
- Settings and database URL: The application loads a `database_url` from environment or `.env`, defaulting to an in-process SQLite database.
- Async engine: An `AsyncEngine` is created with `pool_pre_ping=True` for connection health checks. For SQLite, WAL mode and a busy timeout are configured via a connect event listener.
- Session factory: An `async_sessionmaker` is created with `expire_on_commit=False` to avoid unnecessary refreshes after commits.
- ORM models: Declarative base plus tables for identities, sessions, deduplication, SSE cursors, tool outbox, usage ledger, session usage snapshots, and issued token metadata.
- Repositories: Domain-focused classes that encapsulate persistence logic using async sessions and transactions.

Key responsibilities:
- `build_engine`: Creates and configures the async engine.
- `build_sessionmaker`: Provides reusable async sessions.
- Models: Define table schemas, constraints, indexes, and timestamps.
- Repositories: Provide atomic, idempotent, and consistent operations for business use cases.

**Section sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [repos.py:11-30](file://b3-qoder-backend/src/b3_backend/store/repos.py#L11-L30)

## Architecture Overview
The data access architecture follows these layers:

- Configuration layer: Supplies database URL and other runtime parameters.
- Persistence infrastructure: SQLAlchemy async engine and session factory.
- Domain models: Declarative ORM entities representing business concepts.
- Repository layer: Encapsulates queries, transactions, and consistency guarantees.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Repo as "Repository"
participant SM as "async_sessionmaker"
participant Sess as "AsyncSession"
participant DB as "Database"
Caller->>Repo : call method(...)
Repo->>SM : __call__()
SM-->>Repo : AsyncSession
Repo->>Sess : begin()
Repo->>DB : execute(query)
DB-->>Repo : result
Repo->>Sess : commit()
Repo-->>Caller : return value
```

**Diagram sources**
- [db.py:25-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L25-L26)
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)

## Detailed Component Analysis

### Database Engine and Session Management
- Engine creation: Uses `create_async_engine` with the configured `database_url` and enables `pool_pre_ping` to validate connections before use.
- SQLite-specific tuning: When the dialect is SQLite, it sets journal mode to WAL and a busy timeout to reduce lock contention.
- Session factory: Returns an `async_sessionmaker` configured with `expire_on_commit=False` to improve read performance within a transactional scope.

```mermaid
flowchart TD
Start(["Start"]) --> CreateEngine["Create AsyncEngine(database_url,<br/>pool_pre_ping=True)"]
CreateEngine --> DialectCheck{"Is SQLite?"}
DialectCheck --> |Yes| SetPragmas["Set PRAGMA journal_mode=WAL<br/>PRAGMA busy_timeout=5000"]
DialectCheck --> |No| SkipPragmas["Skip SQLite pragmas"]
SetPragmas --> ReturnEngine["Return AsyncEngine"]
SkipPragmas --> ReturnEngine
ReturnEngine --> BuildSM["Build async_sessionmaker(expire_on_commit=False)"]
BuildSM --> End(["Ready"])
```

**Diagram sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

### ORM Models and Schema Design
The models define the core entities and their relationships:

- Identity: Maps external identifiers to internal identity IDs; includes enabled flag and timestamps.
- Session: Represents user sessions per conversation; includes lookup index and a partial unique constraint ensuring only one active session per conversation.
- Dedup: Implements exactly-once processing with status transitions and a check constraint.
- SseCursor: Tracks per-session last event ID for monotonic streaming.
- ToolOutbox: Outbox pattern for durable, retry-safe delivery of tool results.
- UsageLedger and SessionUsage: Append-only usage accounting and snapshot aggregation.
- IssuedToken: Metadata for issued tokens without storing secret values.

Indexes and constraints:
- `ix_sessions_lookup`: Composite index for efficient session lookups.
- `uq_sessions_active_conversation`: Partial unique index enforcing at most one active session per conversation.
- Check constraint on `dedup.status` to enforce allowed states.
- Indexes on `usage_ledger.identity_id` and `usage_ledger.session_id` for aggregation queries.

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
USAGE_LEDGER {
string event_id PK
string identity_id
string session_id
decimal credits
datetime recorded_at
datetime created_at
}
SESSION_USAGE {
string session_id PK
decimal total_credits
datetime snapshot_at
datetime updated_at
}
ISSUED_TOKENS {
string auth_token_id PK
string identity_id
datetime issued_at
datetime expires_at
datetime revoked_at
}
IDENTITIES ||--o{ SESSIONS : "identity_id"
```

**Diagram sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)

**Section sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)

### Repository Implementations

#### DedupRepo: Exactly-Once Processing with Leases
Responsibilities:
- Claim processing leases with staleness detection.
- Mark items done after successful handling.
- Release leases on failure to allow immediate redelivery.
- Reset processing leases during startup crash recovery.

Key behaviors:
- Uses `INSERT ... ON CONFLICT DO NOTHING` for idempotent claims.
- Compares `updated_at` to detect stale leases and reclaims them via conditional update.
- Wraps all mutations in explicit async transactions.

```mermaid
flowchart TD
Start(["claim(kind,key)"]) --> InsertIgnore["INSERT IGNORE with status='processing'"]
InsertIgnore --> RowInserted{"Row inserted?"}
RowInserted --> |Yes| ReturnTrue["Return True"]
RowInserted --> |No| FetchRow["Fetch existing row"]
FetchRow --> DoneStatus{"status == 'done'?"}
DoneStatus --> |Yes| ReturnFalse1["Return False (permanent skip)"]
DoneStatus --> |No| StaleCheck{"updated_at < now - stale?"}
StaleCheck --> |No| ReturnFalse2["Return False (in-flight)"]
StaleCheck --> |Yes| CASUpdate["Conditional UPDATE updated_at=now"]
CASUpdate --> Reclaimed{"rowcount == 1?"}
Reclaimed --> |Yes| ReturnTrue
Reclaimed --> |No| ReturnFalse2
```

**Diagram sources**
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)

**Section sources**
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)

#### CursorRepo: Monotonic SSE Cursor Advancement
Responsibilities:
- Read current cursor per session.
- Advance cursor with compare-and-swap semantics to prevent rewinds.

Key behaviors:
- First-time insert uses `INSERT IGNORE`.
- Subsequent advances use conditional update based on expected value.
- Ensures monotonicity even under concurrent or replayed consumers.

```mermaid
flowchart TD
Start(["advance(session_id,event_id,expected)"]) --> ExpectedNull{"expected is None?"}
ExpectedNull --> |Yes| InsertCursor["INSERT IGNORE cursor"]
InsertCursor --> InsertResult{"rowcount == 1?"}
InsertResult --> |Yes| ReturnTrue1["Return True"]
InsertResult --> |No| ReturnFalse1["Return False"]
ExpectedNull --> |No| CASUpdate["UPDATE where last_event_id == expected"]
CASUpdate --> UpdateResult{"rowcount == 1?"}
UpdateResult --> |Yes| ReturnTrue2["Return True"]
UpdateResult --> |No| ReturnFalse2["Return False (stale expected)"]
```

**Diagram sources**
- [repos.py:109-149](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L149)

**Section sources**
- [repos.py:109-149](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L149)

#### MappingRepo: Identities and Sessions
Responsibilities:
- Map external identifiers to internal identity IDs.
- Manage session lifecycle: create, touch, and rollover.
- Enforce at-most-one-active-session-per-conversation via partial unique index.

Key behaviors:
- Upsert identity mapping with correction of stale mappings.
- Rollover archives old session and inserts new session atomically.
- Touch updates last activity timestamp.

```mermaid
flowchart TD
Start(["rollover(old,new,identity,conversation)"]) --> BeginTxn["BEGIN TRANSACTION"]
BeginTxn --> ArchiveOld["UPDATE old session set archived=true"]
ArchiveOld --> InsertNew["INSERT new session"]
InsertNew --> CommitTxn["COMMIT TRANSACTION"]
CommitTxn --> End(["Done"])
```

**Diagram sources**
- [repos.py:151-240](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L240)

**Section sources**
- [repos.py:151-240](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L240)

#### OutboxRepo: Retry-Safe Tool Result Delivery
Responsibilities:
- Claim tool events idempotently.
- Complete tool events with durable results.

Key behaviors:
- Uses `INSERT IGNORE` to ensure idempotency.
- Updates status to done and stores result atomically.
- Supports safe retries between action execution and posting.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Repo as "OutboxRepo"
participant Sess as "AsyncSession"
participant DB as "Database"
Client->>Repo : claim(tool_event_id, session_id, tool_name)
Repo->>Sess : BEGIN
Repo->>DB : INSERT IGNORE tool_outbox
Repo->>DB : SELECT tool_outbox by tool_event_id
DB-->>Repo : ToolOutbox row
Repo-->>Client : ToolOutbox
Client->>Repo : complete(tool_event_id, result)
Repo->>Sess : BEGIN
Repo->>DB : UPDATE tool_outbox set status=done,result
Repo->>Sess : COMMIT
```

**Diagram sources**
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

**Section sources**
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

#### LedgerRepo: Usage Accounting and Snapshots
Responsibilities:
- Append usage events with primary-key deduplication.
- Maintain session-level usage snapshots.
- Support windowed reconciliation by time buckets.

Notes:
- The class constructor is present; detailed methods are not included in the analyzed snippet.
- Schema provides indexed fields for identity and session aggregation.

**Section sources**
- [repos.py:286-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L286-L291)
- [models.py:106-125](file://b3-qoder-backend/src/b3_backend/store/models.py#L106-L125)

### Migration Strategy with Alembic
Alembic manages schema evolution:

- Configuration: `alembic.ini` points to the migrations directory and sets a fallback SQLAlchemy URL.
- Environment script: `migrations/env.py` reads `DATABASE_URL` from environment variables, binds the Base metadata, and runs migrations both offline and online using async engine utilities.
- Initial migration: `0001_initial.py` creates all tables, indexes, and constraints defined by the models.

```mermaid
flowchart TD
CLI["alembic command"] --> EnvPy["migrations/env.py"]
EnvPy --> LoadConfig["Load alembic.ini / DATABASE_URL"]
LoadConfig --> TargetMeta["target_metadata = Base.metadata"]
TargetMeta --> RunMode{"Offline or Online?"}
RunMode --> |Offline| OfflineMig["run_migrations_offline()"]
RunMode --> |Online| OnlineMig["run_migrations_online() -> run_async_migrations()"]
OfflineMig --> Apply["context.run_migrations()"]
OnlineMig --> Apply
```

**Diagram sources**
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:16-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L62)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

**Section sources**
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:16-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L62)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

## Dependency Analysis
The repository layer depends on the session factory and models. The engine and session factory depend on configuration.

```mermaid
graph LR
Config["config.Settings.database_url"] --> DB["store.db.build_engine"]
DB --> SM["store.db.build_sessionmaker"]
Models["store.models.Base + Entities"] --> Repos["store.repos.*"]
SM --> Repos
```

**Diagram sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)

**Section sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)

## Performance Considerations
- Connection pooling and health checks:
  - `pool_pre_ping=True` validates connections before use, reducing failures due to stale connections.
  - For production databases, tune pool size and max overflow according to concurrency needs.
- SQLite optimizations:
  - WAL mode allows readers to proceed concurrently with a single writer.
  - Busy timeout reduces lock contention errors under short contention spikes.
- Query efficiency:
  - Use composite indexes like `ix_sessions_lookup` for frequent filters.
  - Partial unique index `uq_sessions_active_conversation` enforces business rules efficiently.
  - Indexed foreign keys (`usage_ledger.identity_id`, `usage_ledger.session_id`) speed up aggregation queries.
- Transaction boundaries:
  - Keep transactions short and focused on a single logical operation.
  - Use explicit `session.begin()` blocks in repositories to guarantee atomicity.
- Avoiding unnecessary refreshes:
  - `expire_on_commit=False` prevents automatic object refresh after commit, improving read performance within a transaction.
- Idempotency and retries:
  - `INSERT IGNORE` patterns make operations safe under retries.
  - Compare-and-swap updates prevent race conditions and rewinds.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:

- SQLite locking or busy errors:
  - Ensure WAL mode and busy timeout are applied via the connect event listener.
  - Verify that the dialect is detected as SQLite so pragmas are applied.
- Stale or lost leases:
  - On startup, call reset processing to clear orphaned leases left by dead processes.
  - If handlers fail, release the lease to allow immediate redelivery.
- Cursor regression:
  - Always pass the expected cursor value when advancing; if None, perform an insert ignore.
  - If advance returns False, treat it as a stale expected value and do not rewind.
- Session rollover conflicts:
  - Perform archive and insert in a single transaction to respect the partial unique index.
- Timezone handling:
  - Normalize naive datetimes returned by SQLite to UTC before comparisons.

**Section sources**
- [db.py:11-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L11-L22)
- [repos.py:11-18](file://b3-qoder-backend/src/b3_backend/store/repos.py#L11-L18)
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)
- [repos.py:128-149](file://b3-qoder-backend/src/b3_backend/store/repos.py#L128-L149)
- [repos.py:220-240](file://b3-qoder-backend/src/b3_backend/store/repos.py#L220-L240)

## Conclusion
The data layer implements a clean separation of concerns: configuration drives engine setup, SQLAlchemy ORM models define the schema, and repositories encapsulate domain logic with strong consistency guarantees. The design emphasizes idempotency, atomic transactions, and robustness under retries and crashes. With Alembic managing migrations, the schema evolves safely alongside the codebase. For production deployments, consider tuning connection pools, leveraging appropriate indexes, and monitoring lock contention and query performance.

[No sources needed since this section summarizes without analyzing specific files]
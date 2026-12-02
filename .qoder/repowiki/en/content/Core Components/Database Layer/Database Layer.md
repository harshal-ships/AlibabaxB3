# Database Layer

<cite>
**Referenced Files in This Document**
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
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
10. [Appendices](#appendices)

## Introduction
This document describes the database layer that implements a repository pattern over SQLAlchemy ORM with async I/O. It covers:
- ORM models and schema design
- Database connection management and dialect-specific tuning
- Repository implementations for identity/session mapping, deduplication, SSE cursors, tool outbox, usage ledger, and token metadata
- Alembic migration configuration and initial schema
- Data validation rules, business constraints, transaction boundaries, query optimization strategies, and operational guidance such as indexing and backup/recovery considerations

The goal is to provide both a high-level architectural view and a code-level understanding of how data access is abstracted, validated, and optimized.

## Project Structure
The database layer lives under `src/b3_backend/store` and is supported by configuration and migrations:
- Models: `store/models.py`
- Engine/session factory: `store/db.py`
- Repositories: `store/repos.py`
- Application settings (including `database_url`): `config.py`
- Alembic configuration: `alembic.ini`
- Migration environment: `migrations/env.py`
- Initial migration script: `migrations/versions/0001_initial.py`

```mermaid
graph TB
subgraph "Application"
CFG["Settings<br/>config.py"]
end
subgraph "Database Layer"
DBM["Engine & Session Factory<br/>store/db.py"]
MODELS["ORM Models<br/>store/models.py"]
REPOS["Repositories<br/>store/repos.py"]
end
subgraph "Migrations"
ALEMBIC_CFG["Alembic Config<br/>alembic.ini"]
ENV["Migration Env<br/>migrations/env.py"]
MIG001["Initial Migration<br/>migrations/versions/0001_initial.py"]
end
CFG --> DBM
DBM --> MODELS
REPOS --> MODELS
ENV --> MODELS
ENV --> MIG001
ALEMBIC_CFG --> ENV
```

**Diagram sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

**Section sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)

## Core Components
- ORM models define tables, primary keys, indexes, foreign keys, check constraints, and timestamps.
- Connection management builds an async engine and sessionmaker, with SQLite-specific pragmas for WAL mode and busy timeout.
- Repositories encapsulate domain operations using SQLAlchemy statements within explicit transactions.
- Migrations are configured via Alembic with async execution support and batch rendering for cross-dialect compatibility.

Key responsibilities:
- Models: schema contract and validation at the database level.
- db.py: lifecycle of connections and sessions.
- repos.py: business logic for idempotency, cursor monotonicity, session rollover, outbox semantics, and usage accounting.
- Alembic: versioned schema evolution.

**Section sources**
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)

## Architecture Overview
The database layer follows a layered approach:
- Settings supply the database URL and runtime parameters.
- The engine and session factory are created once and reused.
- Repositories depend on a session factory and perform all persistence work inside transactions.
- Models describe the schema; Alembic maintains it across environments.

```mermaid
sequenceDiagram
participant App as "Application Code"
participant Repo as "Repository"
participant Sess as "AsyncSession"
participant Eng as "AsyncEngine"
participant DB as "Database"
App->>Repo : call method(...)
Repo->>Sess : create session + begin()
Repo->>Eng : execute(INSERT/UPDATE/SELECT)
Eng-->>DB : send SQL
DB-->>Eng : return rows/rowcount
Eng-->>Repo : result
Repo-->>App : domain result
Repo->>Sess : commit/close
```

**Diagram sources**
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

## Detailed Component Analysis

### ORM Models and Schema Design
The models define seven core entities plus a base class:
- Identity: maps external identifiers to internal identity IDs, with enabled flag and timestamps.
- Session: represents user conversations with archived state, last activity, and creation time. Includes a composite lookup index and a partial unique index ensuring only one active session per conversation.
- Dedup: exactly-once processing guard with status constrained to allowed values.
- SseCursor: monotonic event cursor per session.
- ToolOutbox: durable outbox for tool events with JSON result payload.
- UsageLedger: append-only usage records with indexed identity and session.
- SessionUsage: aggregated snapshot per session.
- IssuedToken: token metadata without storing secret tokens.

Indexes and constraints:
- Composite index on sessions for efficient lookups.
- Partial unique index enforcing one active session per conversation.
- Check constraint on dedup status.
- Indexes on usage_ledger and issued_tokens for common queries.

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
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)

### Database Connection Management
- Engine creation uses `create_async_engine` with `pool_pre_ping=True`.
- For SQLite, WAL mode and a busy timeout are applied via a connect event listener to improve concurrency and reduce lock contention.
- Session factory is created with `expire_on_commit=False` to avoid unnecessary reloads after commits.

Operational implications:
- In-memory SQLite used in tests ignores WAL but still benefits from busy_timeout behavior.
- Production should use a robust backend (e.g., PostgreSQL) where WAL and timeouts are handled by the server.

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [config.py:14-15](file://b3-qoder-backend/src/b3_backend/config.py#L14-L15)

### Repository Pattern Implementation

#### DedupRepo: Exactly-Once Processing with Leases
Responsibilities:
- Claim a processing lease for a given kind/key.
- Mark a claim as done after successful handling.
- Release a lease when handling fails.
- Reset stale leases on startup for crash recovery.

Algorithm highlights:
- Uses dialect-aware upsert (`ON CONFLICT DO NOTHING`) to insert or skip.
- If already present, checks if status is done (skip), or if processing is stale (reclaim via CAS).
- Staleness threshold is configurable via constructor parameter.

```mermaid
flowchart TD
Start([Claim Entry]) --> InsertUpsert["Insert IGNORE ON CONFLICT"]
InsertUpsert --> RowInserted{"Row inserted?"}
RowInserted --> |Yes| ReturnTrue["Return True (leased)"]
RowInserted --> |No| ReadExisting["Read existing row"]
ReadExisting --> DoneCheck{"status == 'done'?"}
DoneCheck --> |Yes| ReturnFalse["Return False (permanent skip)"]
DoneCheck --> |No| StaleCheck{"updated_at < now - stale_seconds?"}
StaleCheck --> |No| ReturnFalse["Return False (in-flight)"]
StaleCheck --> |Yes| Reclaim["CAS update updated_at"]
Reclaim --> Reclaimed{"Reclaimed?"}
Reclaimed --> |Yes| ReturnTrue["Return True"]
Reclaimed --> |No| ReturnFalse["Return False"]
```

**Diagram sources**
- [repos.py:20-83](file://b3-qoder-backend/src/b3_backend/store/repos.py#L20-L83)

**Section sources**
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)

#### CursorRepo: Monotonic SSE Cursor
Responsibilities:
- Get current cursor value per session.
- Advance cursor with conditional write based on expected value (CAS).

Behavior:
- If no previous cursor exists, inserts a new row.
- Otherwise updates only if stored cursor equals expected, preventing rewinds.

```mermaid
flowchart TD
Start([Advance Entry]) --> ExpectedCheck{"expected is None?"}
ExpectedCheck --> |Yes| InsertIgnore["Insert IGNORE ON CONFLICT"]
ExpectedCheck --> |No| UpdateCAS["Update WHERE last_event_id = expected"]
InsertIgnore --> SuccessA{"rowcount == 1?"}
UpdateCAS --> SuccessB{"rowcount == 1?"}
SuccessA --> |Yes| ReturnTrue["Return True"]
SuccessA --> |No| ReturnFalse["Return False"]
SuccessB --> |Yes| ReturnTrue["Return True"]
SuccessB --> |No| ReturnFalse["Return False"]
```

**Diagram sources**
- [repos.py:121-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L121-L148)

**Section sources**
- [repos.py:109-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L148)

#### MappingRepo: Identity and Session Management
Responsibilities:
- Map external identifiers to internal identity IDs.
- Create and retrieve active sessions.
- Touch last activity timestamp.
- Rollover sessions atomically: archive old and insert new within a single transaction.

Constraints:
- Partial unique index ensures at most one active session per conversation.
- Upsert mapping for identity with correction of stale mappings.

```mermaid
flowchart TD
Start([Rollover Entry]) --> ArchiveOld["Set archived=true for old session"]
ArchiveOld --> InsertNew["Insert new session"]
InsertNew --> Commit["Commit transaction"]
Commit --> End([Done])
```

**Diagram sources**
- [repos.py:220-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L220-L239)
- [models.py:38-65](file://b3-qoder-backend/src/b3_backend/store/models.py#L38-L65)

**Section sources**
- [repos.py:151-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L239)
- [models.py:38-65](file://b3-qoder-backend/src/b3_backend/store/models.py#L38-L65)

#### OutboxRepo: Tool Event Outbox
Responsibilities:
- Claim a tool event by inserting a pending record if not present.
- Complete the event by writing the result and marking done.

Semantics:
- Idempotent claim; redelivery replays the post operation safely.
- Result durability before posting ensures safe retries.

**Section sources**
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)
- [models.py:92-103](file://b3-qoder-backend/src/b3_backend/store/models.py#L92-L103)

#### LedgerRepo: Usage Accounting
Responsibilities:
- Append usage records to usage_ledger with event_id primary key deduplication.
- Maintain session_usage snapshots.
- Windowed reconciliation buckets recorded_at in Asia/Shanghai at query time.

Notes:
- The repository class is defined; methods are intended to be implemented around these models.
- Indexes on identity_id and session_id optimize aggregation queries.

**Section sources**
- [repos.py:286-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L286-L291)
- [models.py:106-125](file://b3-qoder-backend/src/b3_backend/store/models.py#L106-L125)
- [0001_initial.py:82-99](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L82-L99)

### Transaction Management
All repository methods wrap their work in explicit transactions using `session.begin()`:
- Ensures atomicity for multi-step operations like rollover and outbox completion.
- Prevents partial state changes on failure.
- Uses short-lived sessions per operation to minimize lock duration.

Best practices observed:
- Use upsert patterns to make operations idempotent.
- Apply CAS conditions to enforce monotonicity and prevent races.
- Keep transactions small and focused.

**Section sources**
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)
- [repos.py:128-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L128-L148)
- [repos.py:197-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L197-L239)
- [repos.py:254-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L254-L283)

### Data Validation Rules and Business Constraints
- Dedup status constrained to allowed values via check constraint.
- Sessions have partial unique index to ensure one active session per conversation.
- Timestamps are timezone-aware UTC throughout.
- Numeric fields for credits use fixed precision decimals.
- Token metadata does not store secrets.

These constraints protect data integrity at the database level and complement application-level validations.

**Section sources**
- [models.py:67-79](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L79)
- [models.py:38-65](file://b3-qoder-backend/src/b3_backend/store/models.py#L38-L65)
- [models.py:106-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L106-L137)
- [0001_initial.py:53-63](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L53-L63)
- [0001_initial.py:40-52](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L40-L52)

## Dependency Analysis
The following diagram shows how components depend on each other:

```mermaid
graph LR
CFG["config.Settings"] --> DBM["db.build_engine / build_sessionmaker"]
DBM --> MODELS["Base.metadata"]
REPOS["DedupRepo/CursorRepo/MappingRepo/OutboxRepo/LedgerRepo"] --> MODELS
ENV["migrations/env.run_*"] --> MODELS
ENV --> MIG001["migrations/versions/0001_initial.py"]
```

**Diagram sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

Coupling and cohesion:
- Repositories are cohesive around specific domains (dedup, cursor, mapping, outbox, ledger).
- Low coupling to ORM through models; repositories operate via SQLAlchemy constructs.
- Alembic env depends on Base.metadata for schema generation.

Potential circular dependencies:
- None detected between modules; imports are unidirectional from repos to models and env to models.

External integration points:
- Database dialect detection for SQLite-specific optimizations.
- Alembic supports both offline and online modes with async execution.

**Section sources**
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)

## Performance Considerations
- Use composite indexes for frequent query patterns (sessions lookup).
- Prefer partial unique indexes to enforce business rules efficiently (active session uniqueness).
- Keep transactions short; leverage upserts to avoid extra reads.
- For SQLite, WAL mode improves read concurrency; busy_timeout reduces contention.
- Avoid loading large result sets eagerly; use scalar_one_or_none and selective columns.
- For usage aggregation, rely on precomputed indexes and consider windowed queries aligned with recorded_at buckets.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- SQLite locking errors: Ensure WAL mode is enabled and busy_timeout is set; verify that long-running transactions are minimized.
- Duplicate processing: Verify dedup status transitions and staleness thresholds; reset processing leases on startup if necessary.
- Cursor regression: Confirm that advance calls pass the correct expected value; late consumers cannot rewind the cursor.
- Session rollover failures: Ensure archival and insertion occur in the same transaction; check partial unique index constraints.
- Migration failures: Validate DATABASE_URL and Alembic config; run migrations in offline mode to inspect generated SQL.

Operational tips:
- Monitor rowcounts for upserts to detect conflicts.
- Log stale lease reclaims and cursor CAS misses for diagnostics.
- Periodically reconcile usage_ledger with session_usage snapshots.

**Section sources**
- [db.py:11-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L11-L22)
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)
- [repos.py:128-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L128-L148)
- [repos.py:220-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L220-L239)
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)

## Conclusion
The database layer provides a robust, async-first abstraction over SQLAlchemy with clear separation of concerns:
- Models encode schema and constraints.
- Connection management optimizes for the target dialect.
- Repositories implement domain operations with strong guarantees for idempotency, monotonicity, and atomicity.
- Alembic manages schema evolution with cross-dialect support.

Adhering to the documented patterns ensures correctness, performance, and maintainability across development, staging, and production environments.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Practical Examples of Data Operations
- Exactly-once processing: claim, mark_done, release, reset_processing.
- Monotonic cursor advancement with expected-value checks.
- Identity mapping save/get and session rollover within a transaction.
- Tool outbox claim/complete for durable event processing.
- Usage ledger append and session usage snapshot maintenance.

For concrete method signatures and behaviors, refer to the repository classes.

**Section sources**
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)
- [repos.py:109-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L148)
- [repos.py:151-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L239)
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)
- [repos.py:286-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L286-L291)

### Migration Procedures
- Configure DATABASE_URL via environment or alembic.ini fallback.
- Run migrations in online mode for async execution against the configured database.
- Use offline mode to generate and review SQL without connecting to a live database.
- Always include downgrades for reversible migrations.

**Section sources**
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:16-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L56)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

### Indexing Strategies
- Composite index on sessions for identity/conversation/archived/activity queries.
- Partial unique index on sessions to enforce one active session per conversation.
- Indexes on usage_ledger and issued_tokens for identity/session lookups.

**Section sources**
- [models.py:38-65](file://b3-qoder-backend/src/b3_backend/store/models.py#L38-L65)
- [0001_initial.py:40-52](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L40-L52)
- [0001_initial.py:91-92](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L91-L92)
- [0001_initial.py:108-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L108-L108)

### Backup and Recovery Procedures
- Back up the underlying database file or logical dump depending on the dialect.
- For SQLite, ensure consistent backups while WAL is active; consider checkpointing.
- Preserve Alembic history table to maintain migration lineage.
- Test restore procedures regularly and validate schema versions post-restore.

[No sources needed since this section provides general guidance]
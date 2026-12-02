Now I have a complete understanding of the changes. Let me update the documentation to reflect the soft delete implementation and Session model changes:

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
- [0002_identity_lifecycle.py](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py)
</cite>

## Update Summary
**Changes Made**
- Updated Identity model section to document soft delete functionality with `deleted_at` column
- Modified Session model documentation to reflect change from foreign key to string field for historical integrity
- Added new migration section covering identity lifecycle management
- Updated repository pattern implementation to include soft delete operations
- Enhanced data validation rules section with soft delete constraints
- Added troubleshooting guidance for soft delete scenarios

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
- ORM models and schema design with soft delete support
- Database connection management and dialect-specific tuning
- Repository implementations for identity/session mapping, deduplication, SSE cursors, tool outbox, usage ledger, and token metadata
- Alembic migration configuration including identity lifecycle management
- Data validation rules, business constraints, transaction boundaries, query optimization strategies, and operational guidance such as indexing and backup/recovery considerations

The goal is to provide both a high-level architectural view and a code-level understanding of how data access is abstracted, validated, and optimized, with special attention to soft delete patterns and historical data integrity.

## Project Structure
The database layer lives under `src/b3_backend/store` and is supported by configuration and migrations:
- Models: `store/models.py`
- Engine/session factory: `store/db.py`
- Repositories: `store/repos.py`
- Application settings (including `database_url`): `config.py`
- Alembic configuration: `alembic.ini`
- Migration environment: `migrations/env.py`
- Initial migration script: `migrations/versions/0001_initial.py`
- Identity lifecycle migration: `migrations/versions/0002_identity_lifecycle.py`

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
MIG002["Identity Lifecycle<br/>migrations/versions/0002_identity_lifecycle.py"]
end
CFG --> DBM
DBM --> MODELS
REPOS --> MODELS
ENV --> MODELS
ENV --> MIG001
ENV --> MIG002
ALEMBIC_CFG --> ENV
```

**Diagram sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [models.py:22-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L139)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)
- [0002_identity_lifecycle.py:17-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L47)

**Section sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)

## Core Components
- ORM models define tables, primary keys, indexes, check constraints, timestamps, and soft delete support.
- Connection management builds an async engine and sessionmaker, with SQLite-specific pragmas for WAL mode and busy timeout.
- Repositories encapsulate domain operations using SQLAlchemy statements within explicit transactions, including soft delete operations.
- Migrations are configured via Alembic with async execution support and batch rendering for cross-dialect compatibility, including identity lifecycle management.

Key responsibilities:
- Models: schema contract and validation at the database level with soft delete capabilities.
- db.py: lifecycle of connections and sessions.
- repos.py: business logic for idempotency, cursor monotonicity, session rollover, outbox semantics, usage accounting, and identity lifecycle management.
- Alembic: versioned schema evolution including soft delete and foreign key removal.

**Section sources**
- [models.py:22-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L139)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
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
The models define seven core entities plus a base class with enhanced soft delete support:
- **Identity**: maps external identifiers to internal identity IDs, with enabled flag, soft delete timestamp (`deleted_at`), and regular timestamps. Soft deletes preserve historical data while preventing resolution.
- **Session**: represents user conversations with archived state, last activity, and creation time. Changed from foreign key to string field for historical integrity when identities are soft-deleted and re-created.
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
- Index on sessions.identity_id for performance after FK removal.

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
IDENTITIES ||--o{ SESSIONS : "identity_id (no FK)"
```

**Updated** The Identity model now includes soft delete support through the `deleted_at` column, and the Session model's `identity_id` field is no longer a foreign key but a plain string field to maintain historical integrity when identities are soft-deleted and re-created.

**Diagram sources**
- [models.py:26-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L139)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)
- [0002_identity_lifecycle.py:17-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L47)

**Section sources**
- [models.py:22-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L139)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)
- [0002_identity_lifecycle.py:17-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L47)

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

#### MappingRepo: Identity and Session Management with Soft Delete Support
Responsibilities:
- Map external identifiers to internal identity IDs with soft delete awareness.
- Create and retrieve active sessions.
- Touch last activity timestamp.
- Rollover sessions atomically: archive old and insert new within a single transaction.
- Manage identity lifecycle including soft deletion and revival.

Soft Delete Operations:
- `get_identity_id`: Only returns identity IDs for non-deleted identities.
- `save_identity`: Revives soft-deleted identities when re-mapped.
- `all_identity_ids`: Filters out soft-deleted identities.
- `soft_delete_identity`: Archives all active sessions and sets tombstone on identity.

Constraints:
- Partial unique index ensures at most one active session per conversation.
- Upsert mapping for identity with correction of stale mappings.
- Soft delete filtering throughout all identity queries.

```mermaid
flowchart TD
Start([Soft Delete Entry]) --> ArchiveSessions["Archive all active sessions"]
ArchiveSessions --> SetTombstone["Set deleted_at timestamp on identity"]
SetTombstone --> Commit["Commit transaction"]
Commit --> End([Done])
```

**Diagram sources**
- [repos.py:233-246](file://b3-qoder-backend/src/b3_backend/store/repos.py#L233-L246)
- [models.py:25-37](file://b3-qoder-backend/src/b3_backend/store/models.py#L25-L37)

**Section sources**
- [repos.py:165-304](file://b3-qoder-backend/src/b3_backend/store/repos.py#L165-L304)
- [models.py:25-67](file://b3-qoder-backend/src/b3_backend/store/models.py#L25-L67)

#### OutboxRepo: Tool Event Outbox
Responsibilities:
- Claim a tool event by inserting a pending record if not present.
- Complete the event by writing the result and marking done.

Semantics:
- Idempotent claim; redelivery replays the post operation safely.
- Result durability before posting ensures safe retries.

**Section sources**
- [repos.py:306-347](file://b3-qoder-backend/src/b3_backend/store/repos.py#L306-L347)
- [models.py:94-105](file://b3-qoder-backend/src/b3_backend/store/models.py#L94-L105)

#### LedgerRepo: Usage Accounting
Responsibilities:
- Append usage records to usage_ledger with event_id primary key deduplication.
- Maintain session_usage snapshots.
- Windowed reconciliation buckets recorded_at in Asia/Shanghai at query time.

Notes:
- The repository class provides comprehensive usage accounting methods.
- Indexes on identity_id and session_id optimize aggregation queries.

**Section sources**
- [repos.py:350-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L350-L437)
- [models.py:108-127](file://b3-qoder-backend/src/b3_backend/store/models.py#L108-L127)
- [0001_initial.py:82-99](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L82-L99)

### Transaction Management
All repository methods wrap their work in explicit transactions using `session.begin()`:
- Ensures atomicity for multi-step operations like rollover and outbox completion.
- Prevents partial state changes on failure.
- Uses short-lived sessions per operation to minimize lock duration.
- Soft delete operations ensure atomic archival of sessions and tombstoning of identities.

Best practices observed:
- Use upsert patterns to make operations idempotent.
- Apply CAS conditions to enforce monotonicity and prevent races.
- Keep transactions small and focused.
- Handle soft delete scenarios with proper filtering and archival.

**Section sources**
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)
- [repos.py:128-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L128-L148)
- [repos.py:197-304](file://b3-qoder-backend/src/b3_backend/store/repos.py#L197-L304)
- [repos.py:318-347](file://b3-qoder-backend/src/b3_backend/store/repos.py#L318-L347)

### Data Validation Rules and Business Constraints
- Dedup status constrained to allowed values via check constraint.
- Sessions have partial unique index to ensure one active session per conversation.
- Timestamps are timezone-aware UTC throughout.
- Numeric fields for credits use fixed precision decimals.
- Token metadata does not store secrets.
- **Soft delete constraints**: Identity rows can be soft-deleted via `deleted_at` timestamp, with all queries filtering out deleted identities.
- **Historical integrity**: Session.model's `identity_id` is a string field (not foreign key) to preserve historical references even when identities are soft-deleted and re-created.

These constraints protect data integrity at the database level and complement application-level validations.

**Section sources**
- [models.py:69-81](file://b3-qoder-backend/src/b3_backend/store/models.py#L69-L81)
- [models.py:40-67](file://b3-qoder-backend/src/b3_backend/store/models.py#L40-L67)
- [models.py:108-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L108-L139)
- [0001_initial.py:53-63](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L53-L63)
- [0001_initial.py:40-52](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L40-L52)
- [0002_identity_lifecycle.py:17-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L47)

### Migration System Updates

#### Identity Lifecycle Migration (0002)
The second migration introduces identity soft delete functionality and removes the foreign key constraint between sessions and identities:

Key changes:
- Adds `deleted_at` column to identities table for soft delete support.
- Removes foreign key constraint from sessions.identity_id to allow historical integrity.
- Creates index on sessions.identity_id for performance after FK removal.
- Handles both PostgreSQL and SQLite dialects with appropriate syntax.

```mermaid
flowchart TD
Start([Migration 0002]) --> AddDeletedAt["Add deleted_at column to identities"]
AddDeletedAt --> RemoveFK["Remove sessions->identities FK constraint"]
RemoveFK --> CreateIndex["Create index on sessions.identity_id"]
CreateIndex --> End([Migration Complete])
```

**Diagram sources**
- [0002_identity_lifecycle.py:17-35](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L35)

**Section sources**
- [0002_identity_lifecycle.py:1-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L1-L47)

## Dependency Analysis
The following diagram shows how components depend on each other:

```mermaid
graph LR
CFG["config.Settings"] --> DBM["db.build_engine / build_sessionmaker"]
DBM --> MODELS["Base.metadata"]
REPOS["DedupRepo/CursorRepo/MappingRepo/OutboxRepo/LedgerRepo"] --> MODELS
ENV["migrations/env.run_*"] --> MODELS
ENV --> MIG001["migrations/versions/0001_initial.py"]
ENV --> MIG002["migrations/versions/0002_identity_lifecycle.py"]
```

**Diagram sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [models.py:22-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L139)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)
- [0002_identity_lifecycle.py:17-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L47)

Coupling and cohesion:
- Repositories are cohesive around specific domains (dedup, cursor, mapping, outbox, ledger).
- Low coupling to ORM through models; repositories operate via SQLAlchemy constructs.
- Alembic env depends on Base.metadata for schema generation.
- Soft delete functionality is integrated throughout the mapping repository.

Potential circular dependencies:
- None detected between modules; imports are unidirectional from repos to models and env to models.

External integration points:
- Database dialect detection for SQLite-specific optimizations.
- Alembic supports both offline and online modes with async execution.
- Soft delete filtering is consistently applied across identity queries.

**Section sources**
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)

## Performance Considerations
- Use composite indexes for frequent query patterns (sessions lookup).
- Prefer partial unique indexes to enforce business rules efficiently (active session uniqueness).
- Keep transactions short; leverage upserts to avoid extra reads.
- For SQLite, WAL mode improves read concurrency; busy_timeout reduces contention.
- Avoid loading large result sets eagerly; use scalar_one_or_none and selective columns.
- For usage aggregation, rely on precomputed indexes and consider windowed queries aligned with recorded_at buckets.
- **Soft delete performance**: All identity queries filter by `deleted_at IS NULL`, ensuring efficient exclusion of soft-deleted records.
- **Historical integrity**: String-based identity_id in sessions eliminates FK enforcement overhead while maintaining referential integrity through application logic.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- SQLite locking errors: Ensure WAL mode is enabled and busy_timeout is set; verify that long-running transactions are minimized.
- Duplicate processing: Verify dedup status transitions and staleness thresholds; reset processing leases on startup if necessary.
- Cursor regression: Confirm that advance calls pass the correct expected value; late consumers cannot rewind the cursor.
- Session rollover failures: Ensure archival and insertion occur in the same transaction; check partial unique index constraints.
- Migration failures: Validate DATABASE_URL and Alembic config; run migrations in offline mode to inspect generated SQL.
- **Soft delete issues**: 
  - Verify that identity queries properly filter by `deleted_at IS NULL`.
  - Check that soft-deleted identities are properly revived when re-mapped.
  - Ensure session archival occurs before identity tombstoning in soft delete operations.
- **Foreign key removal issues**: 
  - Historical session references to soft-deleted identities are preserved due to string-based identity_id.
  - New identity assignments create new identity_id values, maintaining historical integrity.

Operational tips:
- Monitor rowcounts for upserts to detect conflicts.
- Log stale lease reclaims and cursor CAS misses for diagnostics.
- Periodically reconcile usage_ledger with session_usage snapshots.
- Track soft delete operations and their impact on session archival.
- Monitor identity revival patterns to understand re-creation workflows.

**Section sources**
- [db.py:11-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L11-L22)
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)
- [repos.py:128-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L128-L148)
- [repos.py:233-246](file://b3-qoder-backend/src/b3_backend/store/repos.py#L233-L246)
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)
- [0002_identity_lifecycle.py:17-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L47)

## Conclusion
The database layer provides a robust, async-first abstraction over SQLAlchemy with clear separation of concerns:
- Models encode schema and constraints with comprehensive soft delete support.
- Connection management optimizes for the target dialect.
- Repositories implement domain operations with strong guarantees for idempotency, monotonicity, and atomicity, including identity lifecycle management.
- Alembic manages schema evolution with cross-dialect support, including identity soft delete and historical integrity preservation.

The soft delete pattern ensures data retention for audit purposes while preventing soft-deleted identities from being resolved, and the removal of foreign key constraints maintains historical session integrity even when identities are soft-deleted and re-created.

Adhering to the documented patterns ensures correctness, performance, and maintainability across development, staging, and production environments.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Practical Examples of Data Operations
- Exactly-once processing: claim, mark_done, release, reset_processing.
- Monotonic cursor advancement with expected-value checks.
- Identity mapping save/get with soft delete awareness and session rollover within a transaction.
- Tool outbox claim/complete for durable event processing.
- Usage ledger append and session usage snapshot maintenance.
- **Soft delete operations**: soft_delete_identity, get_active_session with filtering, identity revival on re-mapping.

For concrete method signatures and behaviors, refer to the repository classes.

**Section sources**
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)
- [repos.py:109-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L148)
- [repos.py:165-304](file://b3-qoder-backend/src/b3_backend/store/repos.py#L165-L304)
- [repos.py:306-347](file://b3-qoder-backend/src/b3_backend/store/repos.py#L306-L347)
- [repos.py:350-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L350-L437)

### Migration Procedures
- Configure DATABASE_URL via environment or alembic.ini fallback.
- Run migrations in online mode for async execution against the configured database.
- Use offline mode to generate and review SQL without connecting to a live database.
- Always include downgrades for reversible migrations.
- **Identity lifecycle migration**: Includes soft delete column addition and foreign key removal with proper indexing.

**Section sources**
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:16-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L56)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)
- [0002_identity_lifecycle.py:17-47](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L17-L47)

### Indexing Strategies
- Composite index on sessions for identity/conversation/archived/activity queries.
- Partial unique index on sessions to enforce one active session per conversation.
- Indexes on usage_ledger and issued_tokens for identity/session lookups.
- **New index**: ix_sessions_identity_id for performance after foreign key removal.

**Section sources**
- [models.py:40-67](file://b3-qoder-backend/src/b3_backend/store/models.py#L40-L67)
- [0001_initial.py:40-52](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L40-L52)
- [0001_initial.py:91-92](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L91-L92)
- [0001_initial.py:108-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L108-L108)
- [0002_identity_lifecycle.py:23-34](file://b3-qoder-backend/src/b3_backend/migrations/versions/0002_identity_lifecycle.py#L23-L34)

### Backup and Recovery Procedures
- Back up the underlying database file or logical dump depending on the dialect.
- For SQLite, ensure consistent backups while WAL is active; consider checkpointing.
- Preserve Alembic history table to maintain migration lineage.
- Test restore procedures regularly and validate schema versions post-restore.
- **Soft delete considerations**: Soft-deleted identities remain in the database for audit purposes; ensure backup procedures capture these records.

[No sources needed since this section provides general guidance]
# Repository Pattern Implementation

<cite>
**Referenced Files in This Document**
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [test_cursor_repo.py](file://b3-qoder-backend/tests/unit/test_cursor_repo.py)
- [test_dedup_repo.py](file://b3-qoder-backend/tests/unit/test_dedup_repo.py)
- [test_mapping_sessions.py](file://b3-qoder-backend/tests/unit/test_mapping_sessions.py)
- [test_outbox_repo.py](file://b3-qoder-backend/tests/unit/test_outbox_repo.py)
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
This document explains the repository pattern implementation that abstracts data access for the application. It focuses on how repositories encapsulate database operations, enforce transaction boundaries, and provide safe concurrency guarantees such as exactly-once processing, monotonic cursors, and idempotent outbox semantics. The documentation also clarifies separation of concerns between business logic and data access, provides practical usage examples, and outlines error handling, rollback behavior, performance optimization, caching strategies, and query profiling approaches.

## Project Structure
The repository layer lives under the store package:
- Data models are defined with SQLAlchemy declarative classes.
- A small database configuration module builds an async engine and session factory.
- Repository classes implement domain-specific persistence operations using SQLAlchemy Core and ORM constructs.
- Application components consume repositories through dependency injection.

```mermaid
graph TB
subgraph "Store Layer"
Models["Models<br/>SQLAlchemy entities"]
Repos["Repositories<br/>CRUD + complex queries"]
DBConfig["DB Config<br/>Engine + SessionFactory"]
end
subgraph "Application"
App["App Bootstrap"]
Turn["Turn Service"]
end
App --> Turn
Turn --> Repos
Repos --> Models
Repos --> DBConfig
```

**Diagram sources**
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [models.py:1-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L137)
- [db.py:1-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L1-L26)
- [app.py:130-177](file://b3-qoder-backend/src/b3_backend/app.py#L130-L177)
- [turn.py:65-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L65-L187)

**Section sources**
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [models.py:1-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L137)
- [db.py:1-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L1-L26)
- [app.py:130-177](file://b3-qoder-backend/src/b3_backend/app.py#L130-L177)
- [turn.py:65-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L65-L187)

## Core Components
The repository layer defines five main repository classes plus shared helpers:
- DedupRepo: Exactly-once processing guard with lease recovery.
- CursorRepo: Monotonic per-session SSE cursor with compare-and-swap advance.
- MappingRepo: Identity-to-session mapping with atomic rollover.
- OutboxRepo: Idempotent tool result outbox for retry-safe posting.
- LedgerRepo: Usage ledger and session snapshots (constructor present; methods not shown in this file).

Shared utilities:
- _utcnow: UTC-aware timestamp helper.
- _as_utc: Normalizes naive datetimes to UTC for SQLite compatibility.
- _insert_ignore: Portable upsert helper using dialect-specific insert implementations.

Key design principles:
- Each repository receives an async_sessionmaker and manages its own AsyncSession and transaction boundaries.
- Write paths use explicit session.begin() blocks to ensure atomicity.
- Read-only reads open a session without an explicit transaction boundary where appropriate.
- Concurrency is handled via database constraints, conditional updates, and idempotent inserts.

**Section sources**
- [repos.py:10-30](file://b3-qoder-backend/src/b3_backend/store/repos.py#L10-L30)
- [repos.py:32-107](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L107)
- [repos.py:109-149](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L149)
- [repos.py:151-240](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L240)
- [repos.py:242-284](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L284)
- [repos.py:286-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L286-L291)

## Architecture Overview
The application composes repositories during bootstrap and injects them into higher-level services. The turn service orchestrates identity resolution, session management, event submission, and SSE consumption while delegating persistence to repositories.

```mermaid
sequenceDiagram
participant App as "App Bootstrap"
participant Turn as "Turn Service"
participant Repo as "Repositories"
participant DB as "Database"
App->>Repo : Instantiate DedupRepo/CursorRepo/MappingRepo/OutboxRepo
App->>Turn : Inject repositories
Turn->>Repo : get_active_session / save_session / touch_session
Turn->>Repo : claim / mark_done / release
Turn->>Repo : advance / get
Turn->>Repo : claim / complete
Repo->>DB : Execute SQL within transactions
DB-->>Repo : Results
Repo-->>Turn : Domain results
```

**Diagram sources**
- [app.py:130-177](file://b3-qoder-backend/src/b3_backend/app.py#L130-L177)
- [turn.py:65-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L65-L187)
- [repos.py:32-284](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L284)

## Detailed Component Analysis

### DedupRepo: Exactly-Once Processing Guard
Responsibilities:
- Claim a processing lease for a given kind/key pair.
- Mark a key as done after durable handling.
- Release a lease when a handler fails to allow immediate retry.
- Reset all processing leases at startup for crash recovery.

Concurrency model:
- Uses INSERT ... ON CONFLICT DO NOTHING to create a processing record if absent.
- If already processing, checks staleness by comparing updated_at against a threshold; stale leases are reclaimed via a conditional update.
- Done keys permanently skip reprocessing.

Transaction boundaries:
- All mutating operations wrap their work in session.begin().
- Reads may occur outside explicit transactions where appropriate.

Complexity:
- O(1) expected per operation assuming indexed lookups on primary keys or unique constraints.

Error handling:
- Returns boolean from claim to signal success/failure.
- Provides reset_processing for startup cleanup.

```mermaid
flowchart TD
Start(["claim(kind,key)"]) --> Insert["INSERT IGNORE status=processing"]
Insert --> RowCount{"rowcount == 1?"}
RowCount --> |Yes| ReturnTrue["Return True"]
RowCount --> |No| LoadRow["Load existing row"]
LoadRow --> StatusCheck{"status == 'done'?"}
StatusCheck --> |Yes| ReturnFalseDone["Return False"]
StatusCheck --> |No| StaleCheck{"updated_at < now - stale?"}
StaleCheck --> |No| ReturnFalseInflight["Return False"]
StaleCheck --> |Yes| CASUpdate["Conditional UPDATE updated_at=now"]
CASUpdate --> CASResult{"rowcount == 1?"}
CASResult --> |Yes| ReturnTrueReclaimed["Return True"]
CASResult --> |No| ReturnFalseLostRace["Return False"]
```

**Diagram sources**
- [repos.py:54-83](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L83)

Practical usage example:
- Callers invoke claim before processing; on failure they call release; on success they call mark_done.
- On app startup, reset_processing clears any leftover leases.

**Section sources**
- [repos.py:32-107](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L107)
- [test_dedup_repo.py:1-65](file://b3-qoder-backend/tests/unit/test_dedup_repo.py#L1-L65)

### CursorRepo: Monotonic Per-Session SSE Cursor
Responsibilities:
- Retrieve the last event ID for a session.
- Advance the cursor only if the stored value matches the caller’s expected value (compare-and-swap).

Concurrency model:
- When expected is None, performs an idempotent insert-ignore keyed by session_id.
- When expected is provided, performs a conditional update ensuring no rewind under races.

Transaction boundaries:
- Advance uses session.begin() to guarantee atomicity.

Complexity:
- O(1) per operation with primary-key indexing.

Error handling:
- Returns boolean indicating whether the advance succeeded.

```mermaid
flowchart TD
Start(["advance(session_id,event_id,expected)"]) --> CheckExpected{"expected is None?"}
CheckExpected --> |Yes| InsertIgnore["INSERT IGNORE last_event_id"]
InsertIgnore --> InsResult{"rowcount == 1?"}
InsResult --> |Yes| ReturnTrueNew["Return True"]
InsResult --> |No| ReturnFalseExists["Return False"]
CheckExpected --> |No| CASUpdate["UPDATE WHERE last_event_id == expected"]
CASUpdate --> UpdResult{"rowcount == 1?"}
UpdResult --> |Yes| ReturnTrueCAS["Return True"]
UpdResult --> |No| ReturnFalseStale["Return False"]
```

**Diagram sources**
- [repos.py:128-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L128-L148)

Practical usage example:
- Consumers read current cursor, process events, then call advance with the previously observed value.
- Tests verify monotonic progression and that stale expectations do not rewind.

**Section sources**
- [repos.py:109-149](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L149)
- [test_cursor_repo.py:1-47](file://b3-qoder-backend/tests/unit/test_cursor_repo.py#L1-L47)

### MappingRepo: Identity and Session Mapping
Responsibilities:
- Map external identifiers to internal identity IDs.
- Manage active sessions per conversation with support for archival and rollover.
- Touch sessions to update activity timestamps.

Key behaviors:
- save_identity uses insert-ignore and corrects stale mappings atomically.
- get_active_session returns the non-archived session for a conversation.
- rollover_session archives the old session and inserts a new one within a single transaction, relying on partial unique indexes to prevent multiple active sessions per conversation.

Transaction boundaries:
- Mutating operations use session.begin().

Complexity:
- O(1) expected per operation with proper indexing.

Error handling:
- Integrity constraints enforced by the schema protect consistency.

```mermaid
classDiagram
class MappingRepo {
+get_identity_id(external_id) str?
+save_identity(external_id, identity_id) void
+get_active_session(conversation) Session?
+save_session(session_id, identity_id, conversation) void
+touch_session(session_id) void
+rollover_session(old_session_id, new_session_id, identity_id, conversation) void
}
class Identity {
+string external_id PK
+string identity_id UK
+bool enabled
+datetime created_at
+datetime updated_at
}
class Session {
+string session_id PK
+string identity_id FK
+string conversation
+bool archived
+datetime last_turn_at
+datetime created_at
}
MappingRepo --> Identity : "reads/writes"
MappingRepo --> Session : "reads/writes"
```

**Diagram sources**
- [repos.py:151-240](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L240)
- [models.py:26-65](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L65)

Practical usage example:
- Resolve identity and active session; if inactive or missing, create a new session and optionally roll over the previous one.
- Touch session on activity to maintain recency.

**Section sources**
- [repos.py:151-240](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L240)
- [models.py:26-65](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L65)
- [test_mapping_sessions.py:1-31](file://b3-qoder-backend/tests/unit/test_mapping_sessions.py#L1-L31)

### OutboxRepo: Retry-Safe Tool Result Outbox
Responsibilities:
- Claim a pending outbox entry for a tool event.
- Complete the entry with a result once the action is durable.

Concurrency model:
- claim uses insert-ignore keyed by tool_event_id to ensure idempotency.
- complete transitions status to done and stores the result; subsequent claims return the done row so redelivery replays the POST rather than the business action.

Transaction boundaries:
- Both claim and complete use session.begin().

Complexity:
- O(1) per operation with primary-key indexing.

Error handling:
- Guarantees replay safety by persisting results before posting user-facing outcomes.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Repo as "OutboxRepo"
participant DB as "Database"
Caller->>Repo : claim(tool_event_id, session_id, tool_name)
Repo->>DB : INSERT IGNORE status=pending
DB-->>Repo : Row inserted or exists
Repo->>DB : SELECT by tool_event_id
DB-->>Repo : Pending row
Repo-->>Caller : Pending row
Note over Caller,DB : Business action executes...
Caller->>Repo : complete(tool_event_id, result)
Repo->>DB : UPDATE status=done,result
DB-->>Repo : Success
Caller->>Repo : claim(tool_event_id, ...)
Repo->>DB : SELECT by tool_event_id
DB-->>Repo : Done row with result
Repo-->>Caller : Done row (replay-safe)
```

**Diagram sources**
- [repos.py:254-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L254-L283)

Practical usage example:
- Before invoking a side-effecting tool, claim an outbox entry.
- After successful execution, complete with the result.
- On retries, observe the done state and replay the post instead of re-executing the action.

**Section sources**
- [repos.py:242-284](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L284)
- [test_outbox_repo.py:1-32](file://b3-qoder-backend/tests/unit/test_outbox_repo.py#L1-L32)

### LedgerRepo: Usage Ledger and Snapshots
Responsibilities:
- Append usage records with event_id deduplication.
- Maintain session_usage snapshots for reconciliation.
- Support windowed reconciliation based on recorded_at time buckets.

Current state:
- Constructor is present; method definitions are not included in the analyzed file.

Design notes:
- Event_id primary key ensures idempotent append.
- Indexes on identity_id and session_id facilitate aggregation and lookup.

**Section sources**
- [repos.py:286-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L286-L291)
- [models.py:106-125](file://b3-qoder-backend/src/b3_backend/store/models.py#L106-L125)

## Dependency Analysis
Repository dependencies and relationships:
- All repositories depend on async_sessionmaker for session lifecycle management.
- Repositories operate on SQLAlchemy models defined in models.py.
- Higher-level services like TurnService depend on repositories for persistence.

```mermaid
graph LR
DBConfig["async_sessionmaker"] --> DedupRepo["DedupRepo"]
DBConfig --> CursorRepo["CursorRepo"]
DBConfig --> MappingRepo["MappingRepo"]
DBConfig --> OutboxRepo["OutboxRepo"]
DBConfig --> LedgerRepo["LedgerRepo"]
Models["Models"] --> DedupRepo
Models --> CursorRepo
Models --> MappingRepo
Models --> OutboxRepo
Models --> LedgerRepo
TurnService["TurnService"] --> DedupRepo
TurnService --> CursorRepo
TurnService --> MappingRepo
TurnService --> OutboxRepo
```

**Diagram sources**
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [models.py:1-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L137)
- [turn.py:65-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L65-L187)

**Section sources**
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [models.py:1-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L137)
- [turn.py:65-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L65-L187)

## Performance Considerations
Optimization techniques used in the repository layer:
- Dialect-specific upserts: _insert_ignore selects PostgreSQL or SQLite insert dialects to leverage native conflict handling.
- WAL mode and busy timeout for SQLite: Improves concurrency by allowing readers to proceed while a writer holds locks and reduces lock contention failures.
- Primary keys and indexes: Models define primary keys and additional indexes (e.g., sessions lookup index, usage_ledger identity/session indexes) to optimize common queries.
- Minimal transactions: Only write paths explicitly begin transactions; read paths avoid unnecessary transaction overhead.
- Idempotent operations: Insert-ignore patterns reduce duplicate writes and simplify retry logic.

Caching strategies:
- In-memory caches can be layered above repositories for frequently accessed mappings (e.g., identity mappings) to reduce database load.
- Cache invalidation should align with repository mutations to maintain consistency.

Query profiling approaches:
- Enable SQLAlchemy echo logging in development to inspect generated SQL.
- Use database-specific EXPLAIN plans to analyze query performance.
- Monitor connection pool metrics and slow query logs.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Stale leases preventing reprocessing:
  - Verify stale_seconds configuration and ensure reset_processing is called at startup.
  - Confirm that handlers call release on failure to allow immediate retry.
- Cursor rewinding:
  - Ensure callers pass the previously observed expected value to advance.
  - Validate tests for monotonic behavior when diagnosing regressions.
- Duplicate processing:
  - Confirm that claim is invoked before side effects and mark_done is called after durability.
  - For tool outboxes, ensure complete is called with the final result to enable replay-safe posting.
- SQLite contention:
  - Verify WAL mode and busy_timeout are applied for SQLite engines.
  - Reduce concurrent writers or batch operations where possible.

**Section sources**
- [test_dedup_repo.py:1-65](file://b3-qoder-backend/tests/unit/test_dedup_repo.py#L1-L65)
- [test_cursor_repo.py:1-47](file://b3-qoder-backend/tests/unit/test_cursor_repo.py#L1-L47)
- [test_outbox_repo.py:1-32](file://b3-qoder-backend/tests/unit/test_outbox_repo.py#L1-L32)
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)

## Conclusion
The repository pattern implementation cleanly separates business logic from data access by encapsulating persistence operations in focused repository classes. It enforces strong consistency guarantees through transactional boundaries, idempotent operations, and compare-and-swap semantics. The design supports robust concurrency control, crash recovery, and retry-safe workflows. With careful attention to indexing, dialect-specific optimizations, and structured error handling, the system achieves reliable and performant data access suitable for real-time messaging and tool orchestration scenarios.
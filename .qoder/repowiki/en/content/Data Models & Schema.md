# Data Models & Schema

<cite>
**Referenced Files in This Document**
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [0001_initial.py](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py)
- [alembic.ini](file://b3-qoder-backend/alembic.ini)
- [test_token_revoke.py](file://b3-qoder-backend/tests/unit/test_token_revoke.py)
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
8. [Data Lifecycle, Retention, and Archival](#data-lifecycle-retention-and-archival)
9. [Database Migration Procedures](#database-migration-procedures)
10. [Security, Access Control, and Privacy](#security-access-control-and-privacy)
11. [Common Queries and Examples](#common-queries-and-examples)
12. [Troubleshooting Guide](#troubleshooting-guide)
13. [Conclusion](#conclusion)

## Introduction
This document describes the B3 Networks Qoder Integration Backend data model and schema. It focuses on the core entities Identity, Session, Dedup, UsageLedger, and IssuedToken, along with related tables such as SseCursor, ToolOutbox, and SessionUsage that support operational guarantees like exactly-once processing, monotonic event cursors, durable outbox delivery, usage accounting, and token metadata auditing.

The documentation explains:
- Entity relationships, field definitions, constraints, and validation rules
- Primary and foreign key relationships and indexes
- Repository pattern implementation for data access abstraction
- Database lifecycle management, retention strategies, and archival approaches
- Alembic migration procedures, versioning, and rollback strategies
- Security considerations, access control mechanisms, and privacy requirements
- Common queries, performance optimization techniques, and troubleshooting guidance

## Project Structure
The database schema is defined through SQLAlchemy models and Alembic migrations. The repository layer abstracts persistence operations behind typed async classes.

```mermaid
graph TB
subgraph "Persistence Layer"
M["SQLAlchemy Models<br/>Identity, Session, Dedup,<br/>SseCursor, ToolOutbox,<br/>UsageLedger, SessionUsage,<br/>IssuedToken"]
A["Alembic Migrations<br/>0001_initial.py"]
end
subgraph "Repository Layer"
R1["DedupRepo"]
R2["CursorRepo"]
R3["MappingRepo"]
R4["OutboxRepo"]
R5["LedgerRepo"]
end
subgraph "Configuration"
C["alembic.ini"]
end
C --> A
A --> M
M --> R1
M --> R2
M --> R3
M --> R4
M --> R5
```

**Diagram sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)

**Section sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)

## Core Components
This section summarizes the primary entities and their responsibilities.

- Identity: Maps external identifiers to internal identity IDs; supports enablement and timestamps.
- Session: Represents a conversation session per identity; supports archiving and active-conversation uniqueness.
- Dedup: Exactly-once processing guard with lease semantics (processing/done).
- SseCursor: Monotonic per-session server-sent events cursor.
- ToolOutbox: Durable outbox for tool execution results with pending/done states.
- UsageLedger: Append-only usage accounting by credits, identity, and session.
- SessionUsage: Aggregated credit totals per session snapshot.
- IssuedToken: Metadata for issued tokens; never stores the actual secret string.

**Section sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

## Architecture Overview
The system uses an ORM-backed schema with explicit Alembic migrations and a repository pattern for data access. Repositories encapsulate transactional workflows, idempotent operations, and consistency guarantees.

```mermaid
classDiagram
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
class Dedup {
+string kind PK
+string key PK
+string status
+datetime seen_at
+datetime updated_at
}
class SseCursor {
+string session_id PK
+string last_event_id
+datetime updated_at
}
class ToolOutbox {
+string tool_event_id PK
+string session_id
+string tool_name
+string status
+JSON result
+datetime created_at
+datetime updated_at
}
class UsageLedger {
+string event_id PK
+string identity_id
+string session_id
+decimal credits
+datetime recorded_at
+datetime created_at
}
class SessionUsage {
+string session_id PK
+decimal total_credits
+datetime snapshot_at
+datetime updated_at
}
class IssuedToken {
+string auth_token_id PK
+string identity_id
+datetime issued_at
+datetime expires_at
+datetime revoked_at
}
Session --> Identity : "FK identity_id"
```

**Diagram sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

## Detailed Component Analysis

### Identity Model
- Purpose: External-to-internal identity mapping with enablement control.
- Fields:
  - external_id: String(255), primary key.
  - identity_id: String(64), unique, not null.
  - enabled: Boolean, not null, default true.
  - created_at: DateTime(timezone=True), auto-set on creation.
  - updated_at: DateTime(timezone=True), auto-updated on modification.
- Constraints:
  - Primary key on external_id.
  - Unique constraint on identity_id.
- Indexes: None beyond primary key and unique constraint.

**Section sources**
- [models.py:26-35](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L35)
- [0001_initial.py:18-25](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L18-L25)

### Session Model
- Purpose: Tracks conversation sessions per identity, supports archiving and active-conversation uniqueness.
- Fields:
  - session_id: String(64), primary key.
  - identity_id: String(64), foreign key to identities.identity_id, not null.
  - conversation: String(255), not null.
  - archived: Boolean, not null, default false.
  - last_turn_at: DateTime(timezone=True), auto-set on creation/update via repository.
  - created_at: DateTime(timezone=True), auto-set on creation.
- Constraints:
  - Primary key on session_id.
  - Foreign key to identities(identity_id).
  - Partial unique index on conversation where archived is false (ensures at most one active session per conversation).
- Indexes:
  - ix_sessions_lookup: composite index on identity_id, conversation, archived, last_turn_at.
  - uq_sessions_active_conversation: partial unique index on conversation where archived=false.

```mermaid
flowchart TD
Start(["Save or Rollover Session"]) --> CheckActive["Check Active Session for Conversation"]
CheckActive --> HasActive{"Active Session Exists?"}
HasActive --> |Yes| ArchiveOld["Archive Old Session"]
HasActive --> |No| InsertNew["Insert New Session"]
ArchiveOld --> InsertNew
InsertNew --> UpdateTimestamps["Set last_turn_at and created_at"]
UpdateTimestamps --> End(["Commit Transaction"])
```

**Diagram sources**
- [repos.py:184-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L184-L239)

**Section sources**
- [models.py:38-65](file://b3-qoder-backend/src/b3_backend/store/models.py#L38-L65)
- [0001_initial.py:26-52](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L26-L52)
- [repos.py:184-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L184-L239)

### Dedup Model
- Purpose: Exactly-once processing guard with lease semantics.
- Fields:
  - kind: String(32), part of composite primary key.
  - key: String(255), part of composite primary key.
  - status: String(16), not null, default "processing".
  - seen_at: DateTime(timezone=True), auto-set on creation.
  - updated_at: DateTime(timezone=True), auto-updated on modification.
- Constraints:
  - Composite primary key on (kind, key).
  - CheckConstraint ensuring status is either "processing" or "done".
- Behavior:
  - claim(): Inserts if new; returns True only for first-time claims. If existing row is "done", skip. If "processing" and stale beyond threshold, reclaim lease via CAS on updated_at.
  - mark_done(): Sets status to "done".
  - release(): Deletes in-flight lease on failure.
  - reset_processing(): Clears all leases left by dead processes at startup.

```mermaid
sequenceDiagram
participant App as "Application"
participant Repo as "DedupRepo"
participant DB as "Database"
App->>Repo : claim(kind, key)
Repo->>DB : INSERT ... ON CONFLICT DO NOTHING
DB-->>Repo : rowcount
alt New row inserted
Repo-->>App : True
else Existing row
Repo->>DB : SELECT by (kind, key)
DB-->>Repo : row
alt status == "done"
Repo-->>App : False
else status == "processing" and stale
Repo->>DB : UPDATE SET updated_at WHERE updated_at = old
DB-->>Repo : rowcount
Repo-->>App : reclaimed?
else status == "processing" and fresh
Repo-->>App : False
end
end
```

**Diagram sources**
- [repos.py:54-83](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L83)

**Section sources**
- [models.py:67-79](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L79)
- [0001_initial.py:53-63](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L53-L63)
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)

### SseCursor Model
- Purpose: Per-session monotonic event cursor for SSE consumers.
- Fields:
  - session_id: String(64), primary key.
  - last_event_id: String(255), not null.
  - updated_at: DateTime(timezone=True), auto-updated on modification.
- Behavior:
  - get(): Retrieves current cursor value.
  - advance(): Idempotent CAS update; ensures monotonic progression under races.

```mermaid
flowchart TD
Start(["Advance Cursor"]) --> Expected{"Expected Value Provided?"}
Expected --> |No| InsertIgnore["INSERT IGNORE by session_id"]
Expected --> |Yes| CASUpdate["UPDATE WHERE last_event_id = expected"]
InsertIgnore --> Done(["Return success if inserted"])
CASUpdate --> Done
```

**Diagram sources**
- [repos.py:121-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L121-L148)

**Section sources**
- [models.py:82-89](file://b3-qoder-backend/src/b3_backend/store/models.py#L82-L89)
- [0001_initial.py:64-69](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L64-L69)
- [repos.py:109-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L148)

### ToolOutbox Model
- Purpose: Durable outbox for tool execution results; ensures retry-safe posting.
- Fields:
  - tool_event_id: String(255), primary key.
  - session_id: String(64), not null.
  - tool_name: String(128), not null.
  - status: String(16), not null, default "pending".
  - result: JSON, nullable.
  - created_at: DateTime(timezone=True), auto-set on creation.
  - updated_at: DateTime(timezone=True), auto-updated on modification.
- Behavior:
  - claim(): Inserts "pending" row if new; returns stored row.
  - complete(): Marks "done" and persists result.

**Section sources**
- [models.py:92-103](file://b3-qoder-backend/src/b3_backend/store/models.py#L92-L103)
- [0001_initial.py:70-81](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L70-L81)
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

### UsageLedger Model
- Purpose: Append-only ledger of usage credits per identity/session.
- Fields:
  - event_id: String(255), primary key.
  - identity_id: String(64), not null, indexed.
  - session_id: String(64), not null, indexed.
  - credits: Numeric(12,2), not null.
  - recorded_at: DateTime(timezone=True), not null.
  - created_at: DateTime(timezone=True), auto-set on creation.
- Indexes:
  - ix_usage_ledger_identity_id: index on identity_id.
  - ix_usage_ledger_session_id: index on session_id.

**Section sources**
- [models.py:106-114](file://b3-qoder-backend/src/b3_backend/store/models.py#L106-L114)
- [0001_initial.py:82-92](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L82-L92)

### SessionUsage Model
- Purpose: Aggregated credit totals per session snapshot.
- Fields:
  - session_id: String(64), primary key.
  - total_credits: Numeric(12,2), not null.
  - snapshot_at: DateTime(timezone=True), not null.
  - updated_at: DateTime(timezone=True), auto-updated on modification.

**Section sources**
- [models.py:117-125](file://b3-qoder-backend/src/b3_backend/store/models.py#L117-L125)
- [0001_initial.py:93-99](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L93-L99)

### IssuedToken Model
- Purpose: Metadata for issued tokens; never stores the actual secret string.
- Fields:
  - auth_token_id: String(255), primary key.
  - identity_id: String(64), not null, indexed.
  - issued_at: DateTime(timezone=True), not null.
  - expires_at: DateTime(timezone=True), not null.
  - revoked_at: DateTime(timezone=True), nullable.
- Indexes:
  - ix_issued_tokens_identity_id: index on identity_id.
- Behavior:
  - Tests verify revocation marks metadata and evicts cache; invalidation forces reissue.

**Section sources**
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [0001_initial.py:100-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L100-L108)
- [test_token_revoke.py:21-49](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L21-L49)
- [test_token_manager.py:73-102](file://b3-qoder-backend/tests/unit/test_token_manager.py#L73-L102)

## Dependency Analysis
The repository layer depends on SQLAlchemy models and provides transactional abstractions. Key dependencies include:
- DedupRepo depends on Dedup model.
- CursorRepo depends on SseCursor model.
- MappingRepo depends on Identity and Session models.
- OutboxRepo depends on ToolOutbox model.
- LedgerRepo depends on UsageLedger and SessionUsage models.

```mermaid
graph LR
DedupRepo --> Dedup
CursorRepo --> SseCursor
MappingRepo --> Identity
MappingRepo --> Session
OutboxRepo --> ToolOutbox
LedgerRepo --> UsageLedger
LedgerRepo --> SessionUsage
```

**Diagram sources**
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

**Section sources**
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

## Performance Considerations
- Use composite indexes for frequent query patterns:
  - Sessions: ix_sessions_lookup optimizes lookups by identity, conversation, archive state, and recency.
  - UsageLedger: Separate indexes on identity_id and session_id support aggregation and reconciliation.
  - IssuedTokens: Index on identity_id supports lookup by identity.
- Prefer partial unique indexes to enforce business rules efficiently:
  - uq_sessions_active_conversation ensures at most one active session per conversation.
- Avoid storing large payloads in frequently accessed tables; use JSON fields sparingly and consider partitioning for high-volume tables like usage_ledger.
- Keep transactions short and focused to reduce lock contention, especially in dedup and outbox workflows.

[No sources needed since this section provides general guidance]

## Data Lifecycle, Retention, and Archival
- Identity lifecycle:
  - Created once per external identifier; can be enabled/disabled.
  - Updated when identity mappings are corrected.
- Session lifecycle:
  - Created per conversation; archived during rollover to maintain active-conversation uniqueness.
  - last_turn_at updated on activity; created_at set on creation.
- Dedup lifecycle:
  - Starts as "processing"; transitions to "done" after successful handling.
  - Leases reclaimed if stale; reset at startup to clear dead process leases.
- SseCursor lifecycle:
  - Monotonically advanced per session; never rewound.
- ToolOutbox lifecycle:
  - Pending until completed; result persisted before posting to ensure idempotency.
- UsageLedger lifecycle:
  - Append-only; reconciled periodically into SessionUsage snapshots.
- IssuedToken lifecycle:
  - Metadata recorded on issue; revoked_at set upon revocation; cache eviction triggers reissue.

Retention and archival strategies:
- Sessions: Archive old sessions during rollover; consider periodic cleanup of archived sessions based on policy.
- Dedup: Prune "done" entries after a retention window to prevent unbounded growth.
- ToolOutbox: Remove completed rows after successful delivery and retention period.
- UsageLedger: Partition by time or move historical data to cold storage; reconcile into SessionUsage for fast reads.
- IssuedToken: Purge expired and revoked tokens after retention policy.

[No sources needed since this section provides general guidance]

## Database Migration Procedures
Alembic manages schema evolution:
- Configuration:
  - Script location: src/b3_backend/migrations
  - Fallback URL: sqlite+aiosqlite:///./b3_backend.db
- Initial migration:
  - Creates all tables, indexes, and constraints.
  - Includes downgrade script to drop objects in reverse order.

Recommended workflow:
- Generate migration: alembic revision --autogenerate -m "description"
- Review generated migration for correctness
- Apply migration: alembic upgrade head
- Rollback: alembic downgrade -1 (or specific revision)
- Validate: Ensure tests pass and schema matches models

**Section sources**
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [0001_initial.py:17-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L124)

## Security, Access Control, and Privacy
- Token security:
  - IssuedToken stores metadata only; never persists the actual SAT string.
  - Revocation marks metadata and evicts caches to prevent reuse.
- Identity and session data:
  - External identifiers mapped to internal IDs; enablement flag controls access.
- Data integrity:
  - CheckConstraints enforce valid statuses (e.g., Dedup status values).
  - Partial unique indexes enforce business rules (active session uniqueness).
- Access control:
  - Application-level authorization should gate access to sensitive endpoints.
  - Database credentials should be managed securely via environment variables or secret managers.

Privacy requirements:
- Minimize PII in logs and audit trails.
- Ensure retention policies align with privacy regulations.
- Encrypt sensitive data at rest and in transit where applicable.

**Section sources**
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [test_token_revoke.py:21-49](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L21-L49)
- [test_token_manager.py:73-102](file://b3-qoder-backend/tests/unit/test_token_manager.py#L73-L102)

## Common Queries and Examples
- Find active session by conversation:
  - Query sessions where conversation equals target and archived is false.
- Reclaim stale dedup lease:
  - Update Dedup.updated_at where status is "processing" and updated_at is older than threshold.
- Mark dedup as done:
  - Update Dedup.status to "done" and updated_at to now.
- Advance SSE cursor monotonically:
  - Update SseCursor.last_event_id where session_id matches and last_event_id equals expected.
- Complete tool outbox:
  - Update ToolOutbox.status to "done" and persist result.
- Record usage:
  - Insert UsageLedger row with event_id, identity_id, session_id, credits, recorded_at.
- Issue token metadata:
  - Insert IssuedToken row with auth_token_id, identity_id, issued_at, expires_at.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Duplicate active sessions:
  - Verify partial unique index uq_sessions_active_conversation is enforced.
  - Ensure rollover_session archives old session before inserting new one.
- Stuck dedup leases:
  - Use reset_processing() at startup to clear leases from dead processes.
  - Check staleness threshold and ensure updated_at is refreshed on progress.
- Non-monotonic SSE cursor:
  - Ensure advance() uses expected value for CAS; avoid overwriting without expected.
- Inconsistent tool outbox:
  - Confirm claim() inserts "pending" and complete() sets "done" with result.
  - Retry-safe posting relies on durable result persistence.
- Usage reconciliation mismatches:
  - Verify append-only nature of UsageLedger and periodic snapshotting into SessionUsage.
  - Check indexing on identity_id and session_id for efficient aggregation.
- Token revocation issues:
  - Ensure revocation marks revoked_at and evicts cache; validate metadata audit.

**Section sources**
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)
- [repos.py:121-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L121-L148)
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)
- [test_token_revoke.py:21-49](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L21-L49)

## Conclusion
The B3 Networks Qoder Integration Backend employs a robust data model with clear entity relationships, strong constraints, and performance-oriented indexes. The repository pattern provides transactional abstractions for exactly-once processing, monotonic cursors, durable outbox delivery, usage accounting, and token metadata auditing. Alembic migrations ensure controlled schema evolution, while security and privacy measures protect sensitive data. Proper retention and archival strategies maintain system health and compliance.

[No sources needed since this section summarizes without analyzing specific files]
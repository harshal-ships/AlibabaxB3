# Data Models

<cite>
**Referenced Files in This Document**
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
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
This document describes the SQLAlchemy ORM data models used by the application: Identity, Session, Dedup, SseCursor, ToolOutbox, UsageLedger, SessionUsage, and IssuedToken. It explains field definitions, types, constraints, relationships, indexes, business rules, timestamp handling with UTC timezone support, and provides examples of model instantiation and common query patterns. The documentation is derived from the ORM model definitions, repository usage patterns, and Alembic migration schema.

## Project Structure
The data models live under the store package:
- Model definitions are in a single file that declares all entities and shared helpers.
- Repository classes implement persistence logic using async SQLAlchemy sessions.
- Alembic migrations define the database schema and indexes.

```mermaid
graph TB
subgraph "Persistence Layer"
M["store/models.py"]
R["store/repos.py"]
A["migrations/versions/0001_initial.py"]
end
subgraph "Database Tables"
T1["identities"]
T2["sessions"]
T3["dedup"]
T4["sse_cursors"]
T5["tool_outbox"]
T6["usage_ledger"]
T7["session_usage"]
T8["issued_tokens"]
end
M --> T1
M --> T2
M --> T3
M --> T4
M --> T5
M --> T6
M --> T7
M --> T8
R --> M
A --> T1
A --> T2
A --> T3
A --> T4
A --> T5
A --> T6
A --> T7
A --> T8
```

**Diagram sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)

**Section sources**
- [models.py:1-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L137)
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [0001_initial.py:1-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L1-L124)

## Core Components
The following sections detail each entity’s fields, constraints, indexes, relationships, and business rules.

### Identity
Purpose: Maps an external identifier to an internal identity identifier and tracks enablement and timestamps.

- Table: identities
- Primary key: external_id (String(255))
- Unique constraint: identity_id (String(64), unique=True)
- Fields:
  - external_id: String(255), primary key
  - identity_id: String(64), unique, not null
  - enabled: Boolean, default True
  - created_at: DateTime(timezone=True), default current UTC time
  - updated_at: DateTime(timezone=True), default current UTC time, auto-updated on change
- Relationships:
  - Referenced by Session.identity_id via foreign key
- Business rules:
  - One-to-many relationship with sessions through identity_id
  - Enabled flag controls whether the identity is active
- Indexes:
  - Unique index on identity_id
- Timestamps:
  - All timestamps are timezone-aware UTC; defaults use a UTC helper

Example instantiation pattern:
- Create an Identity with external_id, identity_id, and optional enabled flag; created_at and updated_at are set automatically.

Common queries:
- Lookup identity_id by external_id
- Update enabled status or identity_id mapping for an external_id

**Section sources**
- [models.py:26-35](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L35)
- [0001_initial.py:18-25](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L18-L25)
- [repos.py:158-182](file://b3-qoder-backend/src/b3_backend/store/repos.py#L158-L182)

### Session
Purpose: Represents a conversation session bound to an identity, supporting archival and active-conversation uniqueness.

- Table: sessions
- Primary key: session_id (String(64))
- Foreign keys:
  - identity_id references identities.identity_id
- Fields:
  - session_id: String(64), primary key
  - identity_id: String(64), not null, FK to identities.identity_id
  - conversation: String(255), not null
  - archived: Boolean, default False
  - last_turn_at: DateTime(timezone=True), default current UTC time
  - created_at: DateTime(timezone=True), default current UTC time
- Constraints and indexes:
  - Composite lookup index on (identity_id, conversation, archived, last_turn_at)
  - Partial unique index on conversation where archived is false (PostgreSQL) or archived = 0 (SQLite)
- Business rules:
  - At most one active (non-archived) session per conversation
  - Archival is used during session rollover to maintain uniqueness
- Timestamps:
  - last_turn_at is updated when a session is touched
  - created_at is set at creation

Example instantiation pattern:
- Create a Session with session_id, identity_id, conversation; created_at and last_turn_at are set automatically.

Common queries:
- Get active session by conversation
- Touch last_turn_at for activity tracking
- Archive old session and insert new session atomically during rollover

**Section sources**
- [models.py:38-65](file://b3-qoder-backend/src/b3_backend/store/models.py#L38-L65)
- [0001_initial.py:26-52](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L26-L52)
- [repos.py:184-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L184-L239)

### Dedup
Purpose: Provides exactly-once processing semantics with leases and state transitions.

- Table: dedup
- Composite primary key: (kind, key)
- Fields:
  - kind: String(32), part of PK
  - key: String(255), part of PK
  - status: String(16), default "processing", constrained to 'processing' or 'done'
  - seen_at: DateTime(timezone=True), default current UTC time
  - updated_at: DateTime(timezone=True), default current UTC time, auto-updated on change
- Constraints:
  - CheckConstraint ensuring status is either 'processing' or 'done'
- Business rules:
  - claim(kind, key):
    - New entry -> insert as 'processing', return success
    - Existing 'done' -> skip (already completed)
    - Existing 'processing' fresh -> skip (in-flight elsewhere)
    - Existing 'processing' stale -> reclaim lease (CAS on updated_at)
  - mark_done(kind, key): Transition to 'done' after durable handling
  - release(kind, key): Drop in-flight lease on failure
  - reset_processing(): Clear all 'processing' entries on startup for crash recovery
- Timestamps:
  - seen_at records first observation; updated_at tracks lease changes

Example instantiation pattern:
- Insert a Dedup row with kind and key; status defaults to 'processing'.

Common queries:
- Upsert with conflict ignore for idempotent claims
- Update status to 'done' after successful processing
- Delete in-flight leases on error
- Reset all processing leases on startup

**Section sources**
- [models.py:67-79](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L79)
- [0001_initial.py:53-63](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L53-L63)
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)

### SseCursor
Purpose: Tracks per-session Server-Sent Events cursor position to ensure monotonic advancement.

- Table: sse_cursors
- Primary key: session_id (String(64))
- Fields:
  - session_id: String(64), primary key
  - last_event_id: String(255), not null
  - updated_at: DateTime(timezone=True), default current UTC time, auto-updated on change
- Business rules:
  - advance(session_id, event_id, expected=None|str):
    - If no existing cursor, insert with last_event_id
    - Otherwise, update only if last_event_id equals expected (CAS)
    - Idempotent re-advances to same value succeed
- Timestamps:
  - updated_at reflects latest cursor advancement

Example instantiation pattern:
- Insert a SseCursor row with session_id and last_event_id; updated_at is set automatically.

Common queries:
- Get current cursor for a session
- Advance cursor with optimistic concurrency control

**Section sources**
- [models.py:82-89](file://b3-qoder-backend/src/b3_backend/store/models.py#L82-L89)
- [0001_initial.py:64-69](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L64-L69)
- [repos.py:109-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L148)

### ToolOutbox
Purpose: Outbox pattern for tool events, enabling reliable delivery and retry-safe posting.

- Table: tool_outbox
- Primary key: tool_event_id (String(255))
- Fields:
  - tool_event_id: String(255), primary key
  - session_id: String(64), not null
  - tool_name: String(128), not null
  - status: String(16), default "pending"
  - result: JSON, nullable
  - created_at: DateTime(timezone=True), default current UTC time
  - updated_at: DateTime(timezone=True), default current UTC time, auto-updated on change
- Business rules:
  - claim(tool_event_id, session_id, tool_name):
    - Insert 'pending' if new; return stored row
    - If already 'done', returns durable result for safe replay
  - complete(tool_event_id, result):
    - Mark as 'done' and persist result
- Timestamps:
  - created_at and updated_at track lifecycle

Example instantiation pattern:
- Insert a ToolOutbox row with tool_event_id, session_id, tool_name; status defaults to 'pending'.

Common queries:
- Upsert with conflict ignore for idempotent claiming
- Update status to 'done' and store result after processing

**Section sources**
- [models.py:92-103](file://b3-qoder-backend/src/b3_backend/store/models.py#L92-L103)
- [0001_initial.py:70-81](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L70-L81)
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

### UsageLedger
Purpose: Append-only ledger recording credit usage per event, identity, and session.

- Table: usage_ledger
- Primary key: event_id (String(255))
- Fields:
  - event_id: String(255), primary key
  - identity_id: String(64), not null, indexed
  - session_id: String(64), not null, indexed
  - credits: Numeric(12,2), not null
  - recorded_at: DateTime(timezone=True), not null
  - created_at: DateTime(timezone=True), default current UTC time
- Indexes:
  - ix_usage_ledger_identity_id on identity_id
  - ix_usage_ledger_session_id on session_id
- Business rules:
  - Append-only; reconciliation uses windowed buckets based on recorded_at
- Timestamps:
  - recorded_at captures event time; created_at captures ingestion time

Example instantiation pattern:
- Insert a UsageLedger row with event_id, identity_id, session_id, credits, recorded_at; created_at is set automatically.

Common queries:
- Query usage by identity_id or session_id within time windows
- Reconcile totals against session_usage snapshots

**Section sources**
- [models.py:106-114](file://b3-qoder-backend/src/b3_backend/store/models.py#L106-L114)
- [0001_initial.py:82-92](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L82-L92)
- [repos.py:286-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L286-L291)

### SessionUsage
Purpose: Snapshot table summarizing total credits consumed per session at a point in time.

- Table: session_usage
- Primary key: session_id (String(64))
- Fields:
  - session_id: String(64), primary key
  - total_credits: Numeric(12,2), not null
  - snapshot_at: DateTime(timezone=True), not null
  - updated_at: DateTime(timezone=True), default current UTC time, auto-updated on change
- Business rules:
  - Maintains a running total snapshot aligned with usage_ledger windows
- Timestamps:
  - snapshot_at indicates the bucket/timepoint; updated_at reflects latest snapshot refresh

Example instantiation pattern:
- Insert or update a SessionUsage row with session_id, total_credits, snapshot_at; updated_at is set automatically.

Common queries:
- Retrieve latest snapshot per session
- Compare with usage_ledger aggregates for reconciliation

**Section sources**
- [models.py:117-125](file://b3-qoder-backend/src/b3_backend/store/models.py#L117-L125)
- [0001_initial.py:93-99](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L93-L99)

### IssuedToken
Purpose: Stores token metadata without storing the actual token string.

- Table: issued_tokens
- Primary key: auth_token_id (String(255))
- Fields:
  - auth_token_id: String(255), primary key
  - identity_id: String(64), not null, indexed
  - issued_at: DateTime(timezone=True), not null
  - expires_at: DateTime(timezone=True), not null
  - revoked_at: DateTime(timezone=True), nullable
- Indexes:
  - ix_issued_tokens_identity_id on identity_id
- Business rules:
  - Metadata-only storage; never store the SAT string
  - Revocation tracked via revoked_at timestamp
- Timestamps:
  - issued_at and expires_at define validity window; revoked_at marks deactivation

Example instantiation pattern:
- Insert an IssuedToken row with auth_token_id, identity_id, issued_at, expires_at; revoked_at is set upon revocation.

Common queries:
- Lookup tokens by identity_id
- Filter expired or revoked tokens

**Section sources**
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [0001_initial.py:100-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L100-L108)

## Architecture Overview
The data models form a cohesive persistence layer supporting identity mapping, session management, exactly-once processing, SSE cursoring, outbox delivery, usage accounting, and token metadata. Repositories encapsulate transactional workflows and leverage upserts, partial unique indexes, and optimistic concurrency control.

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
SESSIONS ||--o{ SSE_CURSORS : "session_id"
SESSIONS ||--o{ TOOL_OUTBOX : "session_id"
SESSIONS ||--o{ USAGE_LEDGER : "session_id"
SESSIONS ||--o{ SESSION_USAGE : "session_id"
IDENTITIES ||--o{ USAGE_LEDGER : "identity_id"
IDENTITIES ||--o{ ISSUED_TOKENS : "identity_id"
```

**Diagram sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)

## Detailed Component Analysis

### Identity Lifecycle and Mapping
- Creation:
  - Map external_id to identity_id using upsert semantics to avoid duplicates
  - Correct stale mappings if identity_id differs
- Queries:
  - Retrieve identity_id by external_id
- Constraints:
  - external_id is primary key; identity_id is unique

```mermaid
sequenceDiagram
participant App as "Application"
participant Repo as "MappingRepo"
participant DB as "Database"
App->>Repo : save_identity(external_id, identity_id)
Repo->>DB : INSERT ... ON CONFLICT DO NOTHING (external_id)
DB-->>Repo : rowcount
Repo->>DB : UPDATE Identity WHERE external_id AND identity_id != new
DB-->>Repo : done
```

**Diagram sources**
- [repos.py:165-182](file://b3-qoder-backend/src/b3_backend/store/repos.py#L165-L182)

**Section sources**
- [repos.py:158-182](file://b3-qoder-backend/src/b3_backend/store/repos.py#L158-L182)

### Session Management and Rollover
- Active session uniqueness:
  - Partial unique index ensures only one non-archived session per conversation
- Rollover:
  - Archive old session and insert new session atomically
- Activity tracking:
  - Touch last_turn_at on interactions

```mermaid
flowchart TD
Start(["Start Rollover"]) --> Archive["Archive Old Session<br/>SET archived = true"]
Archive --> InsertNew["Insert New Session<br/>session_id, identity_id, conversation,<br/>last_turn_at, created_at"]
InsertNew --> End(["End"])
```

**Diagram sources**
- [repos.py:220-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L220-L239)

**Section sources**
- [repos.py:184-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L184-L239)

### Exactly-Once Processing with Dedup
- Claim workflow:
  - Upsert with status 'processing'
  - If exists and 'done', skip
  - If exists and 'processing' fresh, skip
  - If exists and 'processing' stale, reclaim lease via CAS
- Completion:
  - Mark as 'done' after durable handling
- Failure handling:
  - Release lease to allow immediate retry
- Startup recovery:
  - Reset all 'processing' entries

```mermaid
flowchart TD
Start(["Claim(kind,key)"]) --> Upsert["INSERT ... ON CONFLICT DO NOTHING<br/>status='processing'"]
Upsert --> RowCount{"rowcount == 1?"}
RowCount --> |Yes| Success["Return True"]
RowCount --> |No| Fetch["SELECT row by kind,key"]
Fetch --> StatusCheck{"status == 'done'?"}
StatusCheck --> |Yes| Skip["Return False (skip)"]
StatusCheck --> |No| StaleCheck{"updated_at < now - stale_seconds?"}
StaleCheck --> |No| InFlight["Return False (in flight)"]
StaleCheck --> |Yes| Reclaim["UPDATE SET updated_at=now<br/>WHERE status='processing'<br/>AND updated_at=row.updated_at"]
Reclaim --> Reclaimed{"rowcount == 1?"}
Reclaimed --> |Yes| Success
Reclaimed --> |No| InFlight
```

**Diagram sources**
- [repos.py:54-83](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L83)

**Section sources**
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)

### SSE Cursor Monotonic Advancement
- Get cursor:
  - Return last_event_id for session_id
- Advance cursor:
  - If no cursor, insert
  - Else, update only if last_event_id matches expected (optimistic concurrency)
- Idempotence:
  - Re-advancing to same value succeeds

```mermaid
sequenceDiagram
participant Client as "Client"
participant Repo as "CursorRepo"
participant DB as "Database"
Client->>Repo : get(session_id)
Repo->>DB : SELECT last_event_id WHERE session_id
DB-->>Repo : last_event_id?
Repo-->>Client : last_event_id
Client->>Repo : advance(session_id, event_id, expected)
alt expected is None
Repo->>DB : INSERT ... ON CONFLICT DO NOTHING
else expected provided
Repo->>DB : UPDATE WHERE session_id AND last_event_id=expected
end
DB-->>Repo : rowcount
Repo-->>Client : success=bool(rowcount==1)
```

**Diagram sources**
- [repos.py:121-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L121-L148)

**Section sources**
- [repos.py:109-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L109-L148)

### Tool Outbox Reliable Delivery
- Claim:
  - Insert 'pending' if new; return stored row
  - If already 'done', return durable result for safe replay
- Complete:
  - Set status 'done' and persist result

```mermaid
sequenceDiagram
participant Handler as "Tool Handler"
participant Repo as "OutboxRepo"
participant DB as "Database"
Handler->>Repo : claim(tool_event_id, session_id, tool_name)
Repo->>DB : INSERT ... ON CONFLICT DO NOTHING
DB-->>Repo : rowcount
Repo->>DB : SELECT row by tool_event_id
DB-->>Repo : ToolOutbox row
Repo-->>Handler : ToolOutbox
Handler->>Repo : complete(tool_event_id, result)
Repo->>DB : UPDATE SET status='done', result=result
DB-->>Repo : done
```

**Diagram sources**
- [repos.py:254-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L254-L283)

**Section sources**
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

### Usage Accounting and Reconciliation
- Ledger:
  - Append-only records with event_id PK
  - Indexed by identity_id and session_id for efficient queries
- Session usage:
  - Snapshot total_credits per session at a specific timepoint
- Reconciliation:
  - Windowed aggregation over recorded_at aligns ledger with snapshots

```mermaid
flowchart TD
Start(["Record Usage"]) --> InsertLedger["INSERT UsageLedger(event_id, identity_id, session_id, credits, recorded_at)"]
InsertLedger --> ComputeSnapshot["Compute session_usage.total_credits<br/>for window(bucket)"]
ComputeSnapshot --> UpsertSnapshot["UPSERT SessionUsage(session_id, total_credits, snapshot_at)"]
UpsertSnapshot --> End(["Done"])
```

**Diagram sources**
- [models.py:106-125](file://b3-qoder-backend/src/b3_backend/store/models.py#L106-L125)
- [0001_initial.py:82-99](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L82-L99)

**Section sources**
- [models.py:106-125](file://b3-qoder-backend/src/b3_backend/store/models.py#L106-L125)
- [0001_initial.py:82-99](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L82-L99)

### Token Metadata Management
- Storage:
  - Only metadata; never store the actual token string
- Lifecycle:
  - issued_at and expires_at define validity
  - revoked_at marks deactivation
- Queries:
  - Lookup by identity_id; filter by expiration and revocation

**Section sources**
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [0001_initial.py:100-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L100-L108)

## Dependency Analysis
Relationships between models:
- Identity is referenced by Session and UsageLedger and IssuedToken
- Session is referenced by SseCursor, ToolOutbox, UsageLedger, and SessionUsage
- Dedup is independent but used by processing workflows
- SseCursor depends on Session for event ordering
- ToolOutbox depends on Session for routing tool results
- UsageLedger and SessionUsage are linked by session_id and identity_id for reconciliation
- IssuedToken depends on Identity for token ownership

```mermaid
graph LR
I["Identity"] --> S["Session"]
I --> U["UsageLedger"]
I --> T["IssuedToken"]
S --> C["SseCursor"]
S --> O["ToolOutbox"]
S --> UL["UsageLedger"]
S --> SU["SessionUsage"]
```

**Diagram sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

**Section sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

## Performance Considerations
- Indexes:
  - sessions: composite lookup index and partial unique index for active conversations
  - usage_ledger: indexes on identity_id and session_id
  - issued_tokens: index on identity_id
- Upserts:
  - _insert_ignore uses dialect-specific upserts for Postgres and SQLite to ensure idempotency
- Optimistic concurrency:
  - SseCursor.advance uses expected last_event_id to prevent rewinding
- Timezone handling:
  - All timestamps are UTC; helper functions normalize naive datetimes from SQLite

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Duplicate session per conversation:
  - Ensure rollover archives the old session before inserting the new one
- Stale processing leases:
  - Use reset_processing() on startup to clear 'processing' entries left by dead processes
- Cursor regression:
  - Always pass expected last_event_id to advance() to enforce monotonicity
- Token revocation:
  - Set revoked_at when invalidating tokens; query filtered by revoked_at and expires_at

**Section sources**
- [repos.py:102-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L102-L106)
- [repos.py:128-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L128-L148)

## Conclusion
The data models provide a robust foundation for identity mapping, session management, exactly-once processing, event streaming cursors, reliable tool outbox delivery, usage accounting, and token metadata. Constraints, indexes, and repository workflows enforce business rules such as active-conversation uniqueness, monotonic cursor advancement, and idempotent operations. Timestamps are consistently handled in UTC, and the schema supports both PostgreSQL and SQLite through dialect-aware upserts and partial indexes.

[No sources needed since this section summarizes without analyzing specific files]
# Usage Accounting & Reconciliation

<cite>
**Referenced Files in This Document**
- [reconcile.py](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py)
- [recorder.py](file://b3-qoder-backend/src/b3_backend/usage/recorder.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [metrics.py](file://b3-qoder-backend/src/b3_backend/obs/metrics.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/admin/client.py)
- [test_usage_reconcile.py](file://b3-qoder-backend/tests/unit/test_usage_reconcile.py)
- [test_usage_recorder.py](file://b3-qoder-backend/tests/unit/test_usage_recorder.py)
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
This document explains the Usage Accounting and Reconciliation subsystem that records model usage, maintains a local ledger, and reconciles it against the Forward usage API on an hourly basis. It covers how credits are recorded, how sessions are snapshot, how reconciliation windows are computed in Asia/Shanghai time, and how mismatches are detected and reported. The goal is to make the design accessible to both engineers and operators while providing precise references to the implementation.

## Project Structure
The usage accounting and reconciliation logic spans several modules:
- Recording: consumes events from the SSE pipeline and writes to the local ledger.
- Storage: SQLAlchemy models and repository layer for deduplication, mapping, cursors, outbox, and usage tables.
- Reconciliation: scheduled worker that compares the local ledger with the usage API per hour, with crash-safe leases and catch-up.
- Configuration and metrics: settings for reconciliation behavior and Prometheus counters/histograms.
- Admin API: exposes the latest reconciliation report and account stats.

```mermaid
graph TB
subgraph "Usage Recording"
R["UsageRecorder<br/>observe()"]
end
subgraph "Storage Layer"
M["Models<br/>UsageLedger, SessionUsage"]
L["LedgerRepo"]
D["DedupRepo"]
MAP["MappingRepo"]
end
subgraph "Reconciliation"
U["UsageReconciler<br/>reconcile_hour(), run()"]
end
subgraph "Admin Integration"
A["AdminClient<br/>list_identity_usage(), list_template_usage()"]
end
subgraph "Observability"
MET["Metrics<br/>RECONCILE_RUNS, RECONCILE_MISMATCHES"]
end
R --> L
L --> M
U --> L
U --> MAP
U --> D
U --> A
U --> MET
```

**Diagram sources**
- [recorder.py:37-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L37-L59)
- [repos.py:350-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L350-L437)
- [models.py:108-127](file://b3-qoder-backend/src/b3_backend/store/models.py#L108-L127)
- [reconcile.py:51-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L51-L171)
- [client.py:234-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L234-L266)
- [metrics.py:40-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L40-L50)

**Section sources**
- [recorder.py:1-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L1-L59)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [models.py:1-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L139)
- [reconcile.py:1-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L1-L171)
- [metrics.py:1-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L1-L50)
- [config.py:54-84](file://b3-qoder-backend/src/b3_backend/config.py#L54-L84)
- [admin.py:145-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L145-L162)
- [client.py:234-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L234-L266)

## Core Components
- UsageRecorder: Observes SSE events and persists usage increments and cumulative session snapshots into the local ledger.
- LedgerRepo: Provides append-only increment recording with event_id deduplication, cumulative session snapshots, window totals, and identity-level aggregation.
- DedupRepo: Exactly-once processing guard with lease semantics for crash safety.
- MappingRepo: Identity and session mapping used by reconciliation to enumerate identities and aggregate by identity.
- UsageReconciler: Hourly scheduler that computes safe Shanghai-aligned windows, calls the usage API, compares with the local ledger, and emits reports and metrics.
- AdminClient: HTTP client methods for usage endpoints (/usage/identities, /usage/templates, /identities/stats).
- Metrics: Prometheus counters for reconciliation runs and mismatches.

Key behaviors:
- Credits are rounded half-up to two decimals before storage; reconciliation allows a 1-cent tolerance.
- Reconciliation runs at minute 10 (Shanghai), safely after the prior hour’s aggregation starts at minute 05.
- Crash safety uses a per-hour lease; failed hours release the lease and retry on next tick; catch-up supports up to configured hours.

**Section sources**
- [recorder.py:24-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L24-L59)
- [repos.py:46-121](file://b3-qoder-backend/src/b3_backend/store/repos.py#L46-L121)
- [repos.py:350-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L350-L437)
- [reconcile.py:38-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L38-L171)
- [client.py:234-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L234-L266)
- [metrics.py:40-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L40-L50)

## Architecture Overview
The system records usage as events flow through the SSE pipeline, aggregates them locally, and periodically reconciles against the provider’s usage API. Reports are exposed via the admin API.

```mermaid
sequenceDiagram
participant SSE as "SSE Pipeline"
participant Rec as "UsageRecorder"
participant L as "LedgerRepo"
participant DB as "Database"
participant Sch as "UsageReconciler.run()"
participant Adm as "AdminClient"
participant API as "Forward Usage API"
participant Met as "Prometheus Metrics"
SSE->>Rec : observe(event, identity_id)
Rec->>L : record_increment(...) or snapshot_session(...)
L->>DB : INSERT/UPDATE (dedup + snapshots)
loop Every hour (minute 10 Shanghai)
Sch->>Sch : hour_window(now)
Sch->>Adm : list_identity_usage(start_at, end_at, identity_ids)
Adm->>API : GET /usage/identities
API-->>Adm : rows {identity_id, credits}
Sch->>L : window_totals(start, end)
L->>DB : SUM(credits) GROUP BY identity_id
Sch->>Met : RECONCILE_RUNS.inc("ok"/"error")
Sch->>Met : RECONCILE_MISMATCHES.inc() on mismatch
Sch-->>Sch : last_report = report
end
Note over Sch,API : Catch-up replays missed hours after downtime
```

**Diagram sources**
- [recorder.py:37-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L37-L59)
- [repos.py:350-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L350-L437)
- [reconcile.py:38-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L38-L171)
- [client.py:234-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L234-L266)
- [metrics.py:40-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L40-L50)

## Detailed Component Analysis

### UsageRecorder
Purpose:
- Translates incoming SSE events into ledger operations.
- Handles span.model_request_end increments and session.usage cumulative snapshots.
- Rounds credits to two decimals using ROUND_HALF_UP.

Key behaviors:
- For span.model_request_end, extracts credits under model_usage.credits and records an increment keyed by event.id.
- For session.usage, extracts total_credits under usage.total_credits and updates the latest cumulative snapshot per session.
- Ignores malformed or unrelated events gracefully.

```mermaid
flowchart TD
Start(["observe(event, identity_id)"]) --> Type{"event.type"}
Type --> |span.model_request_end| Inc["Extract credits from model_usage.credits"]
Inc --> Round["Round to 2 decimals (ROUND_HALF_UP)"]
Round --> Record["record_increment(event_id, identity_id, session_id, credits, processed_at)"]
Type --> |session.usage| Snap["Extract total_credits from usage.total_credits"]
Snap --> Snapshot["snapshot_session(session_id, total_credits, processed_at)"]
Type --> |other| Ignore["Ignore event"]
Record --> End(["Done"])
Snapshot --> End
Ignore --> End
```

**Diagram sources**
- [recorder.py:24-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L24-L59)

**Section sources**
- [recorder.py:1-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L1-L59)
- [test_usage_recorder.py:33-68](file://b3-qoder-backend/tests/unit/test_usage_recorder.py#L33-L68)

### LedgerRepo
Purpose:
- Append-only usage ledger with event_id primary key deduplication.
- Cumulative session usage snapshots where later timestamps win.
- Windowed aggregation by identity and latest cumulative totals across identities.

Key operations:
- record_increment: idempotent insert by event_id; returns whether inserted.
- snapshot_session: inserts or updates the latest snapshot per session_id.
- window_totals: sum credits per identity within [start, end) UTC.
- session_totals_by_identity: join sessions to latest snapshots and sum per identity.

```mermaid
classDiagram
class LedgerRepo {
+record_increment(event_id, identity_id, session_id, credits, recorded_at) bool
+snapshot_session(session_id, total_credits, snapshot_at) void
+window_totals(start, end) dict~str, Decimal~
+session_totals_by_identity() dict~str, Decimal~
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
LedgerRepo --> UsageLedger : "writes"
LedgerRepo --> SessionUsage : "writes"
```

**Diagram sources**
- [repos.py:350-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L350-L437)
- [models.py:108-127](file://b3-qoder-backend/src/b3_backend/store/models.py#L108-L127)

**Section sources**
- [repos.py:350-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L350-L437)
- [models.py:108-127](file://b3-qoder-backend/src/b3_backend/store/models.py#L108-L127)

### DedupRepo
Purpose:
- Exactly-once processing guard with lease semantics for crash safety.
- Supports claim, mark_done, release, and startup reset_processing.

Lease semantics:
- claim(kind, key): inserts 'processing' if new; returns False if done or still in flight; reclaims stale leases.
- mark_done(kind, key): marks completed.
- release(kind, key): drops in-flight lease on failure so retries can proceed.
- reset_processing(): clears all processing leases on startup.

```mermaid
stateDiagram-v2
[*] --> Processing : "claim(kind,key)"
Processing --> Done : "mark_done(kind,key)"
Processing --> Processing : "release(kind,key) then retry"
Processing --> Processing : "stale_seconds expired -> reclaim"
Done --> [*]
```

**Diagram sources**
- [repos.py:46-121](file://b3-qoder-backend/src/b3_backend/store/repos.py#L46-L121)

**Section sources**
- [repos.py:46-121](file://b3-qoder-backend/src/b3_backend/store/repos.py#L46-L121)

### UsageReconciler
Purpose:
- Computes safe hourly windows aligned to Asia/Shanghai.
- Calls the usage API for identities and optionally templates.
- Compares server-reported credits with local ledger totals per identity.
- Emits metrics and logs mismatches; stores last_report for admin API.

Key behaviors:
- hour_window(now): returns [start, end) in UTC based on Shanghai time; ensures prior hour is fully aggregated.
- reconcile_hour(start, end): claims a lease, compares, marks done, and caches last_report.
- _compare(start, end): fetches identity usage, sums local ledger, computes deltas, includes template usage when configured, and aggregates session totals.
- run(stop): ticks at minute 10 (Shanghai), catches up missed hours, handles errors, and schedules next tick.

```mermaid
flowchart TD
Start(["run(stop)"]) --> Now["now = clock()"]
Now --> Window["hour_window(now) -> [start, end)"]
Window --> Loop{"for offset in catchup_hours..1"}
Loop --> |Yes| Try["reconcile_hour(start+offset*H, start+(offset+1)*H)"]
Try --> Ok{"Success?"}
Ok --> |No| Err["RECONCILE_RUNS.inc('error')<br/>log warning"]
Ok --> |Yes| Next["continue"]
Loop --> |No| Sleep["sleep until next minute 10 (Shanghai)"]
Sleep --> Stop{"stop.is_set()?"}
Stop --> |Yes| End(["Exit"])
Stop --> |No| Now
```

**Diagram sources**
- [reconcile.py:38-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L38-L171)

**Section sources**
- [reconcile.py:1-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L1-L171)
- [test_usage_reconcile.py:27-203](file://b3-qoder-backend/tests/unit/test_usage_reconcile.py#L27-L203)

### AdminClient Usage Endpoints
Purpose:
- Provides paginated access to usage data for identities and templates, plus account-level stats.

Key methods:
- list_identity_usage(start_at, end_at, identity_ids?, template_ids?): GET /usage/identities.
- list_template_usage(start_at, end_at, identity_ids?, template_ids?): GET /usage/templates.
- identity_stats(): GET /identities/stats.

These are called by UsageReconciler during comparison and by the admin API for stats.

**Section sources**
- [client.py:234-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L234-L266)

### Admin API Exposure
Purpose:
- Exposes the latest reconciliation report and current account stats.

Endpoints:
- GET /admin/usage/report: returns last_report; 404 until first successful run; 503 if not configured.
- GET /admin/usage/stats: proxies identity stats from the usage API.

**Section sources**
- [admin.py:145-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L145-L162)

## Dependency Analysis
High-level dependencies:
- UsageRecorder depends on forward events and LedgerRepo.
- UsageReconciler depends on AdminClient, LedgerRepo, MappingRepo, DedupRepo, Settings, and metrics.
- LedgerRepo depends on SQLAlchemy models and async session factory.
- DedupRepo provides crash-safe leasing for reconciliation and other exactly-once workflows.
- AdminClient abstracts HTTP calls to the Forward usage API.

```mermaid
graph LR
Recorder["UsageRecorder"] --> Ledger["LedgerRepo"]
Reconciler["UsageReconciler"] --> Admin["AdminClient"]
Reconciler --> Ledger
Reconciler --> Mapping["MappingRepo"]
Reconciler --> Dedup["DedupRepo"]
Reconciler --> Metrics["Metrics"]
Ledger --> Models["SQLAlchemy Models"]
Admin --> API["Forward Usage API"]
```

**Diagram sources**
- [recorder.py:37-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L37-L59)
- [repos.py:350-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L350-L437)
- [reconcile.py:51-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L51-L171)
- [client.py:234-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L234-L266)
- [metrics.py:40-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L40-L50)

**Section sources**
- [recorder.py:1-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L1-L59)
- [repos.py:1-437](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L437)
- [reconcile.py:1-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L1-L171)
- [client.py:234-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L234-L266)
- [metrics.py:1-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L1-L50)

## Performance Considerations
- Event deduplication via event_id primary key avoids double-counting on SSE redelivery.
- Windowed aggregation uses SQL GROUP BY and SUM for efficient per-identity totals.
- Reconciliation batches identity IDs and pages through the usage API to avoid large payloads.
- Tolerance of 1 cent accommodates rounding differences between server floor and ledger rounding.
- Catch-up loop replays missed hours after downtime; configure catchup_hours to balance recovery speed vs. API load.
- Metrics provide visibility into reconciliation success/failure and mismatch counts.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- No reconciliation report available:
  - Cause: First run has not completed yet.
  - Resolution: Wait for the first successful run; endpoint returns 404 until then.
- Frequent mismatches:
  - Check rounding rules and ensure credits are numeric; verify that server floors and ledger rounding align within 1 cent.
  - Inspect logs for mismatch details and compare identity totals.
- Reconciliation fails repeatedly:
  - Ensure the admin SAT token is valid and the usage API is reachable.
  - Verify catchup_hours configuration and that the process restarts clear stale leases.
- Unexpected zero totals:
  - Confirm that span.model_request_end events carry model_usage.credits and session.usage carries usage.total_credits.
  - Validate that processed_at timestamps are ISO strings; invalid values fall back to now.

Operational checks:
- Use /admin/usage/stats to confirm account-level values from the usage API.
- Monitor Prometheus counters b3_usage_reconcile_runs_total and b3_usage_reconcile_mismatches_total.

**Section sources**
- [admin.py:145-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L145-L162)
- [metrics.py:40-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L40-L50)
- [test_usage_reconcile.py:140-160](file://b3-qoder-backend/tests/unit/test_usage_reconcile.py#L140-L160)
- [test_usage_recorder.py:58-68](file://b3-qoder-backend/tests/unit/test_usage_recorder.py#L58-L68)

## Conclusion
The Usage Accounting & Reconciliation subsystem provides robust, crash-safe recording of model usage and reliable hourly reconciliation against the provider’s usage API. It leverages event deduplication, cumulative session snapshots, Shanghai-aligned windows, and a 1-cent tolerance to ensure accurate accounting. Operators can monitor health via metrics and expose the latest reconciliation report through the admin API. Proper configuration of catchup hours and SAT credentials ensures resilient operation even after downtime.

[No sources needed since this section summarizes without analyzing specific files]
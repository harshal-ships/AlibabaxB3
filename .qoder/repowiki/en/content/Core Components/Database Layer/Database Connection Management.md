# Database Connection Management

<cite>
**Referenced Files in This Document**
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [test_db_pragmas.py](file://b3-qoder-backend/tests/unit/test_db_pragmas.py)
- [migrations/env.py](file://b3-qoder-backend/src/b3_backend/migrations/env.py)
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
This document explains how the application manages database connections and sessions using async SQLAlchemy. It covers engine configuration, connection pooling behavior, session lifecycle, environment-specific settings, error handling, timeouts, retries, graceful shutdown, performance tuning, and monitoring approaches. The goal is to help you understand, operate, and optimize the database layer safely and efficiently.

## Project Structure
The database layer is implemented under the store package and wired into the application lifecycle:
- Engine and session factory are created from Settings.
- Repositories use async sessions for all persistence operations.
- Application startup builds the engine, creates a sessionmaker, and disposes the engine on shutdown.
- Migrations use an async engine with a null pool for one-shot execution.

```mermaid
graph TB
A["Settings<br/>database_url, env"] --> B["build_engine()<br/>AsyncEngine"]
B --> C["build_sessionmaker()<br/>async_sessionmaker"]
C --> D["Repositories<br/>DedupRepo, CursorRepo,<br/>MappingRepo, OutboxRepo"]
E["App run()"] --> B
E --> C
E --> F["Graceful shutdown<br/>engine.dispose()"]
G["Migrations env.py"] --> H["async_engine_from_config()<br/>NullPool"]
```

**Diagram sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [app.py:73-79](file://b3-qoder-backend/src/b3_backend/app.py#L73-L79)
- [app.py:174-177](file://b3-qoder-backend/src/b3_backend/app.py#L174-L177)
- [migrations/env.py:44-52](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L44-L52)

**Section sources**
- [db.py:1-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L1-L26)
- [config.py:1-78](file://b3-qoder-backend/src/b3_backend/config.py#L1-L78)
- [app.py:73-177](file://b3-qoder-backend/src/b3_backend/app.py#L73-L177)
- [migrations/env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)

## Core Components
- Async engine builder: Creates an async SQLAlchemy engine from Settings.database_url and enables pre-ping for connection health checks. For SQLite, it sets WAL mode and busy timeout via connect event listeners.
- Session factory: Builds an async_sessionmaker bound to the engine with expire_on_commit disabled to avoid unnecessary refreshes after commits.
- Repositories: Use async_sessionmaker to open short-lived AsyncSession instances per operation or transaction, ensuring proper resource management.
- Application lifecycle: On startup, the app builds the engine and sessionmaker; on shutdown, it disposes the engine to release pooled connections.

Key responsibilities:
- Configuration: database_url and environment flags come from Settings.
- Pooling: Default async pool parameters apply unless overridden in database_url.
- Health checks: pool_pre_ping validates connections before use.
- SQLite tuning: WAL journal mode and busy_timeout improve concurrency and reduce lock contention.

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [repos.py:50-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L50-L106)
- [app.py:73-79](file://b3-qoder-backend/src/b3_backend/app.py#L73-L79)
- [app.py:174-177](file://b3-qoder-backend/src/b3_backend/app.py#L174-L177)

## Architecture Overview
The database layer integrates with FastAPI through repositories that receive an async_sessionmaker. The application composes services and repositories at runtime, ensuring a single engine and session factory per process.

```mermaid
sequenceDiagram
participant App as "Application"
participant DB as "AsyncEngine"
participant SM as "async_sessionmaker"
participant Repo as "Repositories"
participant SQL as "Database"
App->>DB : build_engine(Settings)
App->>SM : build_sessionmaker(DB)
App->>Repo : pass SM to repos
Note over Repo : Each repo opens AsyncSession per op/txn
Repo->>SM : sessions()
SM->>DB : acquire connection
DB-->>SM : connection
Repo->>SQL : execute queries
SQL-->>Repo : results
Repo->>SM : commit/close
SM->>DB : release connection
App->>DB : dispose() on shutdown
```

**Diagram sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [repos.py:50-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L50-L106)
- [app.py:73-79](file://b3-qoder-backend/src/b3_backend/app.py#L73-L79)
- [app.py:174-177](file://b3-qoder-backend/src/b3_backend/app.py#L174-L177)

## Detailed Component Analysis

### Async Engine Configuration
- Source of truth: Settings.database_url provides the full connection string.
- Pre-ping: Enabled to validate connections before handing them out from the pool.
- SQLite specifics: When the dialect is SQLite, the code attaches a connect listener that sets WAL journal mode and a busy timeout to handle short lock contention gracefully.

Practical guidance:
- Use database_url to configure host, port, credentials, and driver (e.g., postgresql+asyncpg).
- Keep pool_pre_ping enabled to detect stale connections early.
- For SQLite, ensure file-backed databases to benefit from WAL and busy_timeout.

**Section sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)
- [test_db_pragmas.py:6-18](file://b3-qoder-backend/tests/unit/test_db_pragmas.py#L6-L18)

### Connection Pooling and Timeouts
- Pooling: Uses SQLAlchemy’s default async pool implementation. Tune by appending query parameters to database_url (for example, pool size, max overflow, pool recycle, and pool timeout).
- Health checks: pool_pre_ping ensures each borrowed connection is alive.
- SQLite busy_timeout: Configured via PRAGMA to wait briefly on lock contention instead of failing immediately.

Recommendations:
- Set explicit pool sizes based on expected concurrency and database capacity.
- Configure pool_recycle to avoid long-lived connections hitting server-side limits.
- Adjust pool_timeout to fail fast when no connections are available rather than hanging.

**Section sources**
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)

### Session Lifecycle Management
- Factory: async_sessionmaker is configured with expire_on_commit=False to prevent automatic refreshes after commit.
- Usage pattern: Repositories open sessions per operation or transaction using async with self._sessions() as session, then use session.begin() where needed.
- Transaction boundaries: Most repository methods wrap writes in session.begin() to ensure atomicity.

Best practices:
- Always use context managers to open sessions so they close promptly.
- Wrap related writes in explicit transactions to maintain consistency.
- Avoid holding sessions across long-running tasks; keep them short-lived.

**Section sources**
- [db.py:25-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L25-L26)
- [repos.py:50-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L50-L106)
- [repos.py:118-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L118-L148)
- [repos.py:197-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L197-L239)

### Environment-Specific Settings
- Settings model reads from .env and environment variables.
- database_url defaults to an in-memory/file-backed SQLite URL but can be overridden for production databases.
- secrets_backend selection allows switching between local env and other providers.

Configuration tips:
- Override database_url per environment (local, staging, prod).
- Validate required fields and enforce constraints via pydantic validators.
- Use separate .env files or environment variables for each deployment target.

**Section sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [config.py:53-72](file://b3-qoder-backend/src/b3_backend/config.py#L53-L72)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

### Establishing Connections and Managing Sessions
- Startup: The application builds the engine and sessionmaker once per process.
- Repositories: Receive the sessionmaker and open sessions per operation or transaction.
- Shutdown: The application disposes the engine to release all pooled connections.

Operational flow:
- Build engine from Settings.
- Create sessionmaker bound to the engine.
- Pass sessionmaker to repositories.
- Dispose engine during shutdown.

**Section sources**
- [app.py:73-79](file://b3-qoder-backend/src/b3_backend/app.py#L73-L79)
- [app.py:174-177](file://b3-qoder-backend/src/b3_backend/app.py#L174-L177)
- [repos.py:50-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L50-L106)

### Handling Connection Errors and Retries
- Health checks: pool_pre_ping detects dead connections before use.
- SQLite contention: busy_timeout reduces immediate failures under short lock contention.
- Business-level retries: Some components implement retry logic around external calls; database access itself relies on pool_pre_ping and explicit transactions.

Guidance:
- Treat transient connection errors as retryable at the application layer if appropriate.
- Ensure idempotency for retries (repositories use unique keys and status transitions to support this).
- Monitor pool exhaustion and pre-ping failures to catch issues early.

**Section sources**
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)
- [repos.py:32-48](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L48)

### Graceful Shutdown Procedures
- Signal handling: The application registers handlers for SIGINT/SIGTERM.
- Shutdown sequence: Stop HTTP intake, disconnect external links, allow in-flight work to finish, then dispose the engine.
- Result: All pooled connections are released cleanly.

Operational notes:
- Ensure long-running tasks complete before disposal.
- Log shutdown progress for observability.
- Verify that no background tasks hold sessions beyond shutdown.

**Section sources**
- [app.py:81-85](file://b3-qoder-backend/src/b3_backend/app.py#L81-L85)
- [app.py:161-167](file://b3-qoder-backend/src/b3_backend/app.py#L161-L167)
- [app.py:174-177](file://b3-qoder-backend/src/b3_backend/app.py#L174-L177)

### Migration Integration
- Migrations use async_engine_from_config with NullPool for one-shot execution.
- DATABASE_URL can override the configured URL at migration time.

Usage:
- Run migrations offline or online depending on context.
- Ensure migrations do not rely on the application’s pooled engine.

**Section sources**
- [migrations/env.py:16-18](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L18)
- [migrations/env.py:44-52](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L44-L52)

## Dependency Analysis
The database layer depends on configuration and is consumed by repositories and the application lifecycle.

```mermaid
graph LR
CFG["Settings<br/>database_url"] --> ENG["AsyncEngine"]
ENG --> SM["async_sessionmaker"]
SM --> REPOS["Repositories"]
APP["App run()"] --> ENG
APP --> SM
MIG["Migrations env.py"] --> ENG
```

**Diagram sources**
- [config.py:8-15](file://b3-qoder-backend/src/b3_backend/config.py#L8-L15)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [app.py:73-79](file://b3-qoder-backend/src/b3_backend/app.py#L73-L79)
- [migrations/env.py:44-52](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L44-L52)

**Section sources**
- [config.py:1-78](file://b3-qoder-backend/src/b3_backend/config.py#L1-L78)
- [db.py:1-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L1-L26)
- [app.py:73-177](file://b3-qoder-backend/src/b3_backend/app.py#L73-L177)
- [migrations/env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)

## Performance Considerations
- Enable pool_pre_ping to detect stale connections quickly.
- Tune pool parameters via database_url query options:
  - pool_size: number of persistent connections.
  - max_overflow: additional connections allowed under load.
  - pool_recycle: force reconnection after N seconds to avoid server-side limits.
  - pool_timeout: seconds to wait for a connection before raising an error.
- For SQLite:
  - Use WAL mode to allow concurrent readers.
  - Use busy_timeout to tolerate brief lock contention.
- Keep sessions short-lived and scope transactions tightly to minimize lock duration.
- Monitor pool utilization and pre-ping failures; alert on pool exhaustion or repeated connection errors.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Connection refused or invalid credentials:
  - Verify database_url format and credentials.
  - Confirm network reachability and firewall rules.
- Stale connections after restarts:
  - Ensure pool_pre_ping is enabled.
  - Check pool_recycle settings to rotate connections proactively.
- SQLite lock contention:
  - Confirm WAL mode and busy_timeout are applied.
  - Reduce write concurrency or batch updates.
- Pool exhaustion under load:
  - Increase pool_size and max_overflow.
  - Shorten transaction durations and avoid holding sessions too long.
- Graceful shutdown hangs:
  - Ensure no background tasks retain sessions.
  - Verify signal handlers stop intake and await completion before disposing the engine.

Validation examples:
- Test SQLite pragmas to confirm WAL and busy_timeout are set.
- Exercise health endpoint to verify service readiness.

**Section sources**
- [test_db_pragmas.py:6-18](file://b3-qoder-backend/tests/unit/test_db_pragmas.py#L6-L18)
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)
- [app.py:161-177](file://b3-qoder-backend/src/b3_backend/app.py#L161-L177)

## Conclusion
The application uses a clean, minimal database layer built on async SQLAlchemy. Settings drive the engine configuration, while repositories manage short-lived sessions within explicit transactions. Health checks, SQLite-specific tuning, and a well-defined shutdown path provide robustness. For production deployments, tune pool parameters, monitor connection health, and keep sessions scoped narrowly to maximize throughput and reliability.

[No sources needed since this section summarizes without analyzing specific files]
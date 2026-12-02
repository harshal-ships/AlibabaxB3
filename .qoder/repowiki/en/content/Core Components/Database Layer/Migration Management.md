# Migration Management

<cite>
**Referenced Files in This Document**
- [alembic.ini](file://b3-qoder-backend/alembic.ini)
- [env.py](file://b3-qoder-backend/src/b3_backend/migrations/env.py)
- [script.py.mako](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako)
- [0001_initial.py](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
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
This document explains the Alembic migration management system used by the project. It covers environment configuration, version control workflow, and migration script structure. It also provides practical guidance for creating new migrations, applying schema changes, handling data migrations, rolling back safely, resolving conflicts, and deploying across environments. The goal is to make migration practices clear and repeatable for both developers and operators.

## Project Structure
The migration system is centered under the migrations directory with an Alembic configuration file at the project root. The key files are:

- alembic.ini: Top-level Alembic configuration, including script location and default database URL.
- src/b3_backend/migrations/env.py: Environment bootstrap that configures Alembic for async SQLAlchemy and reads DATABASE_URL from the environment.
- src/b3_backend/migrations/script.py.mako: Template used when generating new migration scripts.
- src/b3_backend/migrations/versions/0001_initial.py: First migration defining the initial schema.
- src/b3_backend/store/models.py: SQLAlchemy ORM models whose metadata Alembic uses to detect schema changes.
- pyproject.toml: Declares Alembic as a dependency and defines package layout.

```mermaid
graph TB
A["alembic.ini"] --> B["migrations/env.py"]
B --> C["store/models.py"]
B --> D["migrations/versions/0001_initial.py"]
E["migrations/script.py.mako"] --> D
F["pyproject.toml"] --> A
```

**Diagram sources**
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:10-19](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L10-L19)
- [script.py.mako:1-22](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako#L1-L22)
- [0001_initial.py:1-15](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L1-L15)
- [models.py:22-23](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L23)
- [pyproject.toml:14-17](file://b3-qoder-backend/pyproject.toml#L14-L17)

**Section sources**
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:1-19](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L19)
- [script.py.mako:1-22](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako#L1-L22)
- [0001_initial.py:1-15](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L1-L15)
- [models.py:22-23](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L23)
- [pyproject.toml:14-17](file://b3-qoder-backend/pyproject.toml#L14-L17)

## Core Components
- Alembic configuration (alembic.ini): Defines script_location, prepend_sys_path, and a fallback sqlalchemy.url. Logging levels are configured for sqlalchemy and alembic.
- Migration environment (env.py): Reads DATABASE_URL from environment variables, sets target_metadata to Base.metadata, and supports both offline and online modes. Online mode uses an async engine and runs migrations within a transaction.
- Migration template (script.py.mako): Generates revision metadata and upgrade/downgrade stubs for each new migration.
- Initial migration (0001_initial.py): Creates tables, indexes, constraints, and foreign keys for the application’s domain model.
- ORM models (models.py): Declarative base and table definitions that Alembic uses to infer schema.

Key responsibilities:
- env.py bridges Alembic and SQLAlchemy, ensuring migrations run against the correct database and metadata.
- 0001_initial.py documents the baseline schema and includes explicit downgrade logic.
- alembic.ini centralizes configuration and logging.

**Section sources**
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:12-19](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L12-L19)
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)
- [script.py.mako:11-22](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako#L11-L22)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)
- [0001_initial.py:111-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L111-L124)
- [models.py:22-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L137)

## Architecture Overview
Alembic integrates with the application via the SQLAlchemy declarative base. The environment script loads the Base metadata and configures Alembic to run migrations either offline (SQL generation only) or online (against a live database). The initial migration establishes the schema that matches the ORM models.

```mermaid
sequenceDiagram
participant Dev as "Developer"
participant CLI as "Alembic CLI"
participant Env as "env.py"
participant DB as "Database"
participant Models as "models.py"
Dev->>CLI : alembic revision -m "add feature"
CLI->>Env : load env.py
Env-->>Models : import Base.metadata
CLI-->>Dev : generated migration file
Dev->>CLI : alembic upgrade head
CLI->>Env : configure(target_metadata=Base.metadata)
Env->>DB : execute migration transactions
DB-->>Env : success
Env-->>CLI : migration applied
```

**Diagram sources**
- [env.py:10-19](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L10-L19)
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)
- [script.py.mako:11-22](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako#L11-L22)
- [models.py:22-23](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L23)

## Detailed Component Analysis

### Migration Environment Configuration
- Script location and path resolution:
  - script_location points to the migrations directory.
  - prepend_sys_path allows importing application modules during migration execution.
- Database URL precedence:
  - DATABASE_URL environment variable overrides the default sqlalchemy.url in alembic.ini.
- Target metadata:
  - target_metadata is set to Base.metadata so Alembic can compare desired schema with actual schema.
- Execution modes:
  - Offline mode generates SQL without connecting to a database.
  - Online mode connects to the database using an async engine and runs migrations inside a transaction.

```mermaid
flowchart TD
Start(["Start"]) --> CheckEnv["Check DATABASE_URL"]
CheckEnv --> SetURL{"DATABASE_URL set?"}
SetURL --> |Yes| UseEnv["Use DATABASE_URL"]
SetURL --> |No| UseFallback["Use sqlalchemy.url from alembic.ini"]
UseEnv --> Configure["Configure Alembic with target_metadata"]
UseFallback --> Configure
Configure --> Mode{"Offline or Online?"}
Mode --> |Offline| OfflineRun["Generate and run SQL offline"]
Mode --> |Online| OnlineRun["Connect via async engine and run migrations"]
OfflineRun --> End(["End"])
OnlineRun --> End
```

**Diagram sources**
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:12-19](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L12-L19)
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)

**Section sources**
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:12-19](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L12-L19)
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)

### Version Control Workflow
- Revision metadata:
  - Each migration has a unique revision ID and optional down_revision pointer.
  - branch_labels and depends_on allow branching and dependencies.
- Generation:
  - New migrations are created using Alembic’s revision command; the template fills in revision metadata and upgrade/downgrade stubs.
- History:
  - The versions directory contains ordered migration files representing the evolution of the schema.

```mermaid
classDiagram
class Migration {
+string revision
+string down_revision
+string branch_labels
+string depends_on
+upgrade() void
+downgrade() void
}
class InitialMigration {
+revision = "0001"
+down_revision = None
+upgrade() creates tables/indexes/constraints
+downgrade() drops tables/indexes
}
Migration <|-- InitialMigration
```

**Diagram sources**
- [script.py.mako:11-14](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako#L11-L14)
- [0001_initial.py:11-14](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L11-L14)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)
- [0001_initial.py:111-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L111-L124)

**Section sources**
- [script.py.mako:11-22](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako#L11-L22)
- [0001_initial.py:11-14](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L11-L14)

### Migration Script Structure
- Template-generated fields:
  - revision, down_revision, branch_labels, depends_on.
- Functions:
  - upgrade(): applies forward changes.
  - downgrade(): reverses changes.
- Imports:
  - Alembic op and SQLAlchemy types are available for schema operations.

Practical examples based on the initial migration:
- Adding tables:
  - identities, sessions, dedup, sse_cursors, tool_outbox, usage_ledger, session_usage, issued_tokens.
- Creating indexes and constraints:
  - Composite lookup index on sessions.
  - Unique partial index for active conversations.
  - Check constraint on dedup status.
- Foreign keys:
  - sessions.identity_id references identities.identity_id.

These patterns serve as templates for future migrations:
- To add a column, use op.add_column.
- To modify a column, use op.alter_column.
- To drop a column, use op.drop_column.
- For data migrations, read/write rows using Alembic’s connection and SQLAlchemy expressions.

**Section sources**
- [script.py.mako:11-22](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako#L11-L22)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)
- [0001_initial.py:111-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L111-L124)

### Applying Schema Changes
- Ensure models reflect desired schema in models.py.
- Generate a migration:
  - Use Alembic’s revision command to create a new migration file.
- Review and refine:
  - Inspect generated upgrade/downgrade functions and adjust if needed.
- Apply:
  - Run upgrade to apply migrations to the target database.

Best practices:
- Keep upgrade and downgrade symmetric where possible.
- Use batch mode for dialect-specific alterations.
- Test migrations locally before deployment.

**Section sources**
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)

### Handling Data Migrations
- Read existing data:
  - Use Alembic’s connection to query current rows.
- Transform and write:
  - Update or insert rows as needed within the same transaction.
- Safety:
  - Wrap data changes in transactions to ensure atomicity.
  - Validate data integrity before committing.

Example pattern:
- In upgrade(), select rows matching a condition, compute new values, and update them.
- In downgrade(), reverse the transformation.

**Section sources**
- [env.py:34-41](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L34-L41)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)

### Rollback Procedures
- Downgrade one step:
  - Use Alembic’s downgrade command to revert the last migration.
- Downgrade to a specific revision:
  - Specify the target revision to roll back to a known state.
- Verify:
  - After rollback, confirm schema and data match expectations.

Caution:
- Not all changes are reversible; ensure downgrade implementations exist and are tested.

**Section sources**
- [0001_initial.py:111-124](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L111-L124)

### Conflict Resolution
- Branching:
  - Use branch_labels to mark feature branches.
- Merging:
  - Create a merge revision that reconciles divergent histories.
- Dependencies:
  - Use depends_on to declare external migration dependencies.

Resolution steps:
- Identify conflicting revisions.
- Create a merge migration that combines changes.
- Test upgrade and downgrade paths thoroughly.

**Section sources**
- [script.py.mako:11-14](file://b3-qoder-backend/src/b3_backend/migrations/script.py.mako#L11-L14)

### Multi-Environment Deployment Strategies
- Environment-specific URLs:
  - Set DATABASE_URL per environment (development, staging, production).
- Isolation:
  - Use separate databases or schemas per environment.
- CI/CD:
  - Run migrations as part of deployment pipelines.
- Validation:
  - Include health checks and schema validation post-deployment.

Configuration tips:
- Prefer DATABASE_URL over editing alembic.ini for environment-specific settings.
- Pin Alembic and SQLAlchemy versions to avoid drift.

**Section sources**
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:16-17](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L17)
- [pyproject.toml:14-17](file://b3-qoder-backend/pyproject.toml#L14-L17)

### Migration Testing Approaches
- Unit tests:
  - Test migration logic by running upgrades and downgrades against an ephemeral database.
- Contract tests:
  - Validate that API behavior remains compatible after schema changes.
- Integration tests:
  - Exercise end-to-end flows that depend on schema state.

Recommendations:
- Use SQLite for fast local testing.
- Reset test databases between test runs.
- Record expected schema snapshots for regression detection.

**Section sources**
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)
- [pyproject.toml:44-51](file://b3-qoder-backend/pyproject.toml#L44-L51)

## Dependency Analysis
Alembic is declared as a dependency alongside SQLAlchemy and async drivers. The package layout ensures the migrations directory is discoverable and importable.

```mermaid
graph LR
PyProj["pyproject.toml"] --> Alembic["alembic>=1.13"]
PyProj --> SQLAlchemy["sqlalchemy[asyncio]>=2.0"]
PyProj --> AsyncPG["asyncpg>=0.29"]
PyProj --> AioSQLite["aiosqlite>=0.20"]
Alembic --> EnvPy["migrations/env.py"]
EnvPy --> ModelsPy["store/models.py"]
```

**Diagram sources**
- [pyproject.toml:14-17](file://b3-qoder-backend/pyproject.toml#L14-L17)
- [env.py:1-10](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L10)
- [models.py:22-23](file://b3-qoder-backend/src/b3_backend/store/models.py#L22-L23)

**Section sources**
- [pyproject.toml:14-17](file://b3-qoder-backend/pyproject.toml#L14-L17)
- [env.py:1-10](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L10)

## Performance Considerations
- Batch mode:
  - render_as_batch=True enables dialect-aware ALTER statements, improving compatibility and performance across databases.
- Transactional migrations:
  - Running migrations within transactions ensures consistency and faster rollback on failure.
- Index design:
  - Carefully plan indexes to balance query performance and write overhead.
- Connection pooling:
  - Using NullPool in async mode avoids unnecessary pooling overhead during migrations.

**Section sources**
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)
- [0001_initial.py:40-52](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L40-L52)

## Troubleshooting Guide
Common issues and resolutions:
- DATABASE_URL not recognized:
  - Ensure DATABASE_URL is exported in the environment before running Alembic commands.
- Import errors during migration generation:
  - Verify prepend_sys_path and script_location are correctly set in alembic.ini.
- Dialect-specific syntax errors:
  - Use render_as_batch=True and conditional constructs for cross-database compatibility.
- Migration conflicts:
  - Inspect revision history and create merge revisions to reconcile branches.

Logging:
- Adjust log levels in alembic.ini to increase verbosity for debugging.

**Section sources**
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:16-17](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L17)
- [env.py:22-56](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L22-L56)

## Conclusion
The Alembic setup in this project provides a robust foundation for managing database schema evolution. By leveraging environment-based configuration, async execution, and clear migration templates, teams can confidently create, review, and deploy schema changes. Following the best practices outlined here—symmetric up/down migrations, careful indexing, environment isolation, and thorough testing—will help maintain reliability and performance across development, staging, and production environments.

## Appendices

### Practical Examples Reference
- Adding a table:
  - Follow the pattern in the initial migration’s table creation calls.
- Modifying a column:
  - Use op.alter_column with appropriate type and constraints.
- Managing database state:
  - Combine schema changes with data migrations within the same transaction.

**Section sources**
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)
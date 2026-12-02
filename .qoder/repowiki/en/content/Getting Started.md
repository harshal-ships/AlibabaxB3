# Getting Started

<cite>
**Referenced Files in This Document**
- [pyproject.toml](file://b3-qoder-backend/pyproject.toml)
- [alembic.ini](file://b3-qoder-backend/alembic.ini)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/__main__.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/migrations/env.py)
- [0001_initial.py](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py)
- [base.py](file://b3-qoder-backend/src/b3_backend/secrets/base.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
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
This guide helps you set up and run the B3 Networks Qoder Integration Backend from scratch. You will install Python, create a virtual environment, install dependencies, configure environment variables and secrets, run database migrations, start the server, and verify it with the health endpoint. The instructions cover both beginner-friendly steps and production-oriented configuration details.

## Project Structure
The backend is a FastAPI application that integrates with external services (AgentDuet, Qoder), exposes HTTP endpoints, supports MCP tooling, and persists state using SQLAlchemy with Alembic migrations.

```mermaid
graph TB
subgraph "Application"
A["FastAPI App<br/>build_app()"]
R["Admin Router<br/>HTTP API"]
M["MCP Bridge<br/>Optional"]
end
subgraph "Runtime"
U["Uvicorn Server"]
T["Telecom Adapter"]
TS["TurnService"]
end
subgraph "Data"
E["AsyncEngine"]
S["SessionMaker"]
DB["Database<br/>SQLite or PostgreSQL"]
end
subgraph "Secrets"
SP["SecretsProvider"]
end
A --> R
A --> M
U --> A
T --> TS
TS --> R
TS --> M
E --> DB
S --> E
A --> SP
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [app.py:138-157](file://b3-qoder-backend/src/b3_backend/app.py#L138-L157)
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)
- [env.py:16-17](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L17)

**Section sources**
- [pyproject.toml:1-25](file://b3-qoder-backend/pyproject.toml#L1-L25)
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)

## Core Components
- Application entrypoint: console script `b3-backend` runs the async runtime and starts the server lifecycle.
- Configuration: centralized settings loaded from environment variables and `.env`, validated with pydantic-settings.
- Database: async SQLAlchemy engine and session factory; SQLite defaults for local development.
- Secrets: pluggable secret provider with an environment-based implementation for local development.
- Migrations: Alembic configured to use the same database URL as the application.

Key responsibilities:
- `__main__.py`: process entrypoint.
- `app.py`: composes services, mounts routers, and runs uvicorn.
- `config.py`: strongly typed settings with validation.
- `store/db.py`: engine/session creation and SQLite pragmas.
- `secrets/env.py`: reads secrets from explicit overrides and process environment.
- `migrations/env.py` and `alembic.ini`: migration execution and configuration.

**Section sources**
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:16-17](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L17)

## Architecture Overview
The application bootstraps configuration, creates a shared HTTP client, initializes token management, mapping repositories, admin and forward clients, business tools (optional), turn service, and telecom adapter. It then mounts the FastAPI app, includes the admin router behind bearer authentication, and optionally mounts the MCP bridge. The server listens on configurable host/port and coordinates graceful shutdown via signals.

```mermaid
sequenceDiagram
participant CLI as "CLI / Entrypoint"
participant Main as "__main__.py"
participant App as "app.run()"
participant Cfg as "Settings"
participant DB as "SQLAlchemy Engine"
participant Sec as "SecretsProvider"
participant HTTP as "Uvicorn Server"
CLI->>Main : b3-backend
Main->>App : asyncio.run(run())
App->>Cfg : get_settings()
App->>DB : build_engine(settings)
App->>Sec : EnvSecretsProvider(overrides)
App->>HTTP : serve(host, port)
HTTP-->>CLI : Server running
```

**Diagram sources**
- [__main__.py:8-12](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L12)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [config.py:74-77](file://b3-qoder-backend/src/b3_backend/config.py#L74-L77)
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

## Detailed Component Analysis

### Environment Setup and Installation
Follow these steps to prepare your development or production environment.

1. Install Python 3.12+
   - The project requires Python 3.12 and does not support 3.13+.

2. Create a virtual environment
   - Using uv (recommended):
     - Initialize and activate the environment in the repository root.
   - Using venv:
     - Create and activate the environment in the repository root.

3. Install dependencies
   - Using uv:
     - Install all project dependencies defined in the project manifest.
   - Using pip:
     - Install the package in editable mode from the project directory.

4. Verify installation
   - Confirm the console script is available:
     - Run `b3-backend --help` or similar to ensure the entrypoint resolves.

Notes:
- The project uses hatchling as the build backend and defines a console script named `b3-backend`.
- Development dependencies (pytest, ruff, pyright) are available under a dev dependency group.

**Section sources**
- [pyproject.toml:1-25](file://b3-qoder-backend/pyproject.toml#L1-L25)
- [pyproject.toml:27-34](file://b3-qoder-backend/pyproject.toml#L27-L34)
- [pyproject.toml:36-41](file://b3-qoder-backend/pyproject.toml#L36-L41)

### Configuration Management
Configuration is centralized in a strongly typed settings class. Values are sourced from environment variables and an optional `.env` file.

What you must configure:
- Required fields:
  - `AGENTDUET_API_KEY`
  - `AGENTDUET_CONNECTOR_UUID`
  - `ADMIN_API_TOKEN` (must be at least 16 characters)
- Optional but commonly used:
  - `DATABASE_URL` (defaults to SQLite if unset)
  - `QODER_SA_KEY` (optional service account key override)
  - `B3_BUSINESS_API_BASE_URL` and `B3_BUSINESS_API_TOKEN` (enables optional MCP/business features)
  - `HTTP_HOST`, `HTTP_PORT` (server binding)
  - `MCP_MOUNT_PATH`, `MCP_ALLOWED_HOSTS`, `MCP_WORKSPACE_TOKEN`, `MCP_IDENTITY_TOKENS` (MCP configuration)
  - `LOG_LEVEL`, `ENVIRONMENT` (runtime behavior)

How it works:
- Settings loads from `.env` and environment variables.
- Validators enforce constraints such as non-empty connector UUID, minimum token length, and TTL bounds.
- Secrets can be provided via an environment-based provider that checks explicit overrides first, then process environment.

Example environment variables (names only):
- `AGENTDUET_API_KEY`
- `AGENTDUET_CONNECTOR_UUID`
- `ADMIN_API_TOKEN`
- `DATABASE_URL`
- `QODER_SA_KEY`
- `B3_BUSINESS_API_BASE_URL`
- `B3_BUSINESS_API_TOKEN`
- `HTTP_HOST`
- `HTTP_PORT`
- `MCP_MOUNT_PATH`
- `MCP_ALLOWED_HOSTS`
- `MCP_WORKSPACE_TOKEN`
- `MCP_IDENTITY_TOKENS`
- `LOG_LEVEL`
- `ENVIRONMENT`

Validation rules:
- `AGENTDUET_CONNECTOR_UUID` must be non-empty after trimming.
- `ADMIN_API_TOKEN` must be present and at least 16 characters.
- `SAT_TTL_SECONDS` must be between 1 and 43200 seconds.

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [base.py:4-11](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L11)

### Database Configuration
The application uses SQLAlchemy with async drivers. By default, it uses SQLite for local development. For production, set `DATABASE_URL` to a supported async driver (for example, async PostgreSQL).

Key behaviors:
- SQLite optimizations:
  - WAL mode enabled.
  - Busy timeout configured to reduce lock contention.
- Session factory:
  - Uses async sessionmaker with expiration disabled on commit.

Migration setup:
- Alembic is configured to read `DATABASE_URL` from the environment when running migrations.
- Migration scripts live under `src/b3_backend/migrations`.
- Initial migration creates core tables for identities, sessions, deduplication, cursors, outbox, usage ledger, session usage, and issued tokens.

Running migrations:
- Ensure `DATABASE_URL` is set to your target database.
- Run Alembic from the repository root so the script path resolves correctly.

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:16-17](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L17)
- [0001_initial.py:17-108](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L17-L108)

### Running the Application
Start the server using the console script. The server binds to the configured host and port, mounts the admin API behind bearer authentication, and optionally mounts the MCP bridge when business API settings are provided.

Basic workflow:
1. Set required environment variables and secrets.
2. Run database migrations once.
3. Start the server.
4. Verify the health endpoint.

Health check:
- GET `/healthz` returns a simple status object indicating the server is running.

Graceful shutdown:
- The server handles SIGINT/SIGTERM and ensures orderly teardown of HTTP intake, AgentDuet links, and background tasks.

**Section sources**
- [__main__.py:8-12](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L12)
- [app.py:56-62](file://b3-qoder-backend/src/b3_backend/app.py#L56-L62)
- [app.py:138-175](file://b3-qoder-backend/src/b3_backend/app.py#L138-L175)

### Step-by-Step Installation and First Run
1. Clone the repository and navigate into `b3-qoder-backend`.
2. Install Python 3.12+ and create a virtual environment using uv or venv.
3. Activate the virtual environment.
4. Install dependencies using uv or pip.
5. Create a `.env` file with required variables:
   - `AGENTDUET_API_KEY`
   - `AGENTDUET_CONNECTOR_UUID`
   - `ADMIN_API_TOKEN` (at least 16 characters)
   - Optionally set `DATABASE_URL` to a PostgreSQL DSN for production.
6. Run migrations:
   - With uv: `uv run alembic upgrade head`
   - With pip: `python -m alembic upgrade head`
7. Start the server:
   - With uv: `uv run b3-backend`
   - With pip: `b3-backend`
8. Verify the health endpoint:
   - `curl http://localhost:8080/healthz`

Expected result:
- Health endpoint responds with a JSON object containing a status field indicating the server is healthy.

**Section sources**
- [pyproject.toml:24-25](file://b3-qoder-backend/pyproject.toml#L24-L25)
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)
- [env.py:16-17](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L17)
- [app.py:56-62](file://b3-qoder-backend/src/b3_backend/app.py#L56-L62)

## Dependency Analysis
The application depends on:
- FastAPI and Uvicorn for HTTP serving.
- SQLAlchemy with async drivers for database access.
- Alembic for schema migrations.
- Pydantic-settings for configuration.
- External integrations via HTTPX and websockets.

```mermaid
graph LR
P["pyproject.toml"]
F["FastAPI + Uvicorn"]
S["SQLAlchemy Async"]
A["Alembic"]
PS["Pydantic Settings"]
H["HTTPX / Websockets"]
P --> F
P --> S
P --> A
P --> PS
P --> H
```

**Diagram sources**
- [pyproject.toml:6-22](file://b3-qoder-backend/pyproject.toml#L6-L22)

**Section sources**
- [pyproject.toml:6-22](file://b3-qoder-backend/pyproject.toml#L6-L22)

## Performance Considerations
- SQLite performance:
  - WAL mode improves concurrent read/write performance.
  - Busy timeout reduces failures under short lock contention.
- Connection pooling:
  - Use an async database driver suitable for production (for example, async PostgreSQL) and tune pool sizes according to workload.
- Logging:
  - Adjust `LOG_LEVEL` to control verbosity in development versus production.
- Timeouts:
  - Turn service and other components have configurable timeouts; tune them based on upstream latency expectations.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:

- Missing required environment variables
  - Symptom: Startup fails due to missing secrets or invalid configuration.
  - Resolution: Ensure `AGENTDUET_API_KEY`, `AGENTDUET_CONNECTOR_UUID`, and `ADMIN_API_TOKEN` are set. Validate token length and connector UUID non-empty.

- Invalid ADMIN_API_TOKEN length
  - Symptom: Validation error indicating the token must be at least 16 characters.
  - Resolution: Provide a longer token value.

- Database connection errors
  - Symptom: Alembic or application cannot connect to the database.
  - Resolution: Set `DATABASE_URL` to a valid async database URL. For SQLite, ensure the path is writable. For PostgreSQL, confirm credentials and network access.

- Alembic script path resolution
  - Symptom: Alembic cannot find migration scripts.
  - Resolution: Run Alembic from the repository root where `alembic.ini` resides.

- Secrets not found at runtime
  - Symptom: Secret retrieval raises a “secret not found” error.
  - Resolution: Provide secrets via environment variables or explicit overrides. The environment provider checks overrides first, then process environment.

- Port already in use
  - Symptom: Server fails to bind to the configured port.
  - Resolution: Change `HTTP_PORT` or stop the conflicting process.

- MCP features not loading
  - Symptom: MCP endpoints are not mounted.
  - Resolution: Provide `B3_BUSINESS_API_BASE_URL` and optionally `B3_BUSINESS_API_TOKEN`. Configure `MCP_MOUNT_PATH`, `MCP_ALLOWED_HOSTS`, and identity/workspace tokens as needed.

**Section sources**
- [config.py:52-71](file://b3-qoder-backend/src/b3_backend/config.py#L52-L71)
- [env.py:16-17](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L16-L17)
- [env.py:16-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L16-L20)
- [alembic.ini:1-5](file://b3-qoder-backend/alembic.ini#L1-L5)

## Conclusion
You now have everything needed to set up, configure, migrate, and run the B3 Networks Qoder Integration Backend. Start locally with SQLite and expand to production-grade databases and secrets backends by adjusting environment variables. Use the health endpoint to validate your deployment and consult the troubleshooting guide for common configuration pitfalls.
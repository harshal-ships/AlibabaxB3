# Development Guide

<cite>
**Referenced Files in This Document**
- [pyproject.toml](file://b3-qoder-backend/pyproject.toml)
- [uv.lock](file://b3-qoder-backend/uv.lock)
- [.gitignore](file://b3-qoder-backend/.gitignore)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/__main__.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [base.py](file://b3-qoder-backend/src/b3_backend/secrets/base.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [conftest.py](file://b3-qoder-backend/tests/conftest.py)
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
This guide explains how to develop, test, and contribute to the B3 Networks Qoder Integration Backend. It covers environment setup, IDE configuration, debugging strategies for async applications, code style and type-checking rules, contribution workflow, feature extension guidelines, performance tuning, and troubleshooting techniques. The backend is an asynchronous FastAPI service that integrates AgentDuet, Qoder Cloud Agents, a business API, and an MCP bridge with bearer-based authentication.

## Project Structure
The project is a Python package under `src/b3_backend`. Key areas:
- Application entrypoint and lifecycle management
- Configuration and secrets
- HTTP API (FastAPI)
- Forward client to Qoder Cloud Agents
- Custom tool execution pipeline
- MCP bridge for business tools
- Database engine and session factory
- Secrets providers

```mermaid
graph TB
Entry["Console Entrypoint<br/>__main__.py"] --> App["Application Lifecycle<br/>app.py"]
App --> Config["Settings & Validation<br/>config.py"]
App --> DB["Async Engine & Sessionmaker<br/>store/db.py"]
App --> AdminAPI["Admin HTTP API<br/>http_api/admin.py"]
App --> Forward["Qoder Forward Client<br/>forward/client.py"]
App --> Tools["Custom Tool Executor<br/>tools/executor.py"]
Tools --> Business["Business Client<br/>tools/business.py"]
App --> MCPBridge["MCP Bridge Server<br/>mcp_bridge/server.py"]
MCPBridge --> MCPSecurity["MCP Auth Middleware<br/>mcp_bridge/auth.py"]
App --> SecretsEnv["Secrets Provider (Env)<br/>secrets/env.py"]
```

**Diagram sources**
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)
- [config.py:1-77](file://b3-qoder-backend/src/b3_backend/config.py#L1-L77)
- [db.py:1-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L1-L26)
- [admin.py:1-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L78)
- [client.py:1-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L244)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [env.py:1-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L1-L20)

**Section sources**
- [pyproject.toml:1-60](file://b3-qoder-backend/pyproject.toml#L1-L60)
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)

## Core Components
- Application lifecycle: one process owns signal handling, HTTP intake, and telecom integration; it coordinates startup, shutdown, and resource disposal.
- Settings: strongly typed configuration with validators and secret fields sourced from `.env` or environment variables.
- Database: async SQLAlchemy engine with SQLite pragmas for WAL and busy timeout; session factory configured for async usage.
- Forward client: resilient HTTP/SSE client to Qoder Cloud Agents with retries, idempotency keys, and auth refresh on 401.
- Custom tools: durable execution pipeline with outbox deduplication, caller-scoped authorization, and error mapping.
- MCP bridge: Streamable HTTP MCP server with bearer auth middleware and caller scoping based on workspace vs identity tokens.
- Admin API: FastAPI router for template bootstrap, identity management, and file upload.

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)

## Architecture Overview
The application starts via the console entrypoint, which runs the app lifecycle. The lifecycle builds dependencies (engine, repos, clients), mounts the FastAPI app and optional MCP sub-app, and runs HTTP and telecom tasks concurrently. Shutdown is coordinated through signals and task groups.

```mermaid
sequenceDiagram
participant CLI as "CLI"
participant Main as "__main__.py"
participant App as "app.run()"
participant HTTP as "uvicorn.Server"
participant Telecom as "Telecom Adapter"
participant DB as "SQLAlchemy Engine"
CLI->>Main : python -m b3_backend
Main->>App : asyncio.run(run())
App->>DB : build_engine()
App->>HTTP : serve()
App->>Telecom : run(task_group)
Note over App,Telecom : Signal handlers stop loop gracefully
HTTP-->>App : exit when should_exit
Telecom-->>App : shutdown()
App->>DB : dispose()
```

**Diagram sources**
- [__main__.py:8-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L16)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

## Detailed Component Analysis

### Environment Setup and IDE Configuration
- Python version: use Python 3.12 as constrained by the project metadata.
- Dependency manager: uv is used; install dependencies with `uv sync` or `uv pip install -e .`.
- Virtual environment: create and activate `.venv`; ensure your IDE points to this interpreter.
- Linting and formatting: Ruff is configured with line length 100 and target Python 3.12.
- Type checking: Pyright is configured for Python 3.12 with standard type checking mode.
- Testing: pytest with asyncio auto mode; contract and chaos tests are opt-in via environment flags.

Recommended IDE settings:
- Set Python interpreter to `.venv/bin/python` (or equivalent).
- Configure Ruff as linter/formatter in your editor.
- Enable Pyright for type checking.
- Add environment variables via `.env` file at repository root.

Run commands:
- Start server: `python -m b3_backend` or `b3-backend` script.
- Run tests: `pytest` (unit only); enable contract tests with `RUN_CONTRACT=1 pytest -m contract`; enable chaos tests with `RUN_CHAOS=1 pytest -m chaos`.

**Section sources**
- [pyproject.toml:1-60](file://b3-qoder-backend/pyproject.toml#L1-L60)
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [conftest.py:11-31](file://b3-qoder-backend/tests/conftest.py#L11-L31)

### Code Style, Linting, and Formatting
- Ruff:
  - Line length: 100 characters.
  - Target version: py312.
  - Use `ruff check` for linting and `ruff format` for formatting.
- Pyright:
  - Python version: 3.12.
  - Type checking mode: standard.
  - Uses local venv path defined in config.

Best practices:
- Keep imports grouped and sorted per Ruff conventions.
- Prefer explicit types and avoid dynamic typing where possible.
- Validate configuration using pydantic validators rather than ad-hoc checks.

**Section sources**
- [pyproject.toml:52-60](file://b3-qoder-backend/pyproject.toml#L52-L60)

### Contribution Workflow
Branching strategy:
- Use feature branches named `feature/<short-description>` for new functionality.
- Use `fix/<short-description>` for bug fixes.
- Keep main branch protected and require pull requests.

Pull request process:
- Ensure all unit tests pass locally (`pytest`).
- Run Ruff and fix any lint issues (`ruff check --fix && ruff format`).
- Run Pyright and resolve type errors.
- Include clear descriptions, linked issues, and screenshots if UI changes apply.

Code review procedures:
- Reviewers verify correctness, security, performance implications, and adherence to style/type rules.
- Request changes when missing tests, unclear logic, or potential regressions exist.
- Approve after addressing feedback and ensuring CI passes.

**Section sources**
- [pyproject.toml:43-50](file://b3-qoder-backend/pyproject.toml#L43-L50)

### Writing New Features and Extending Functionality
Guidelines:
- Add new endpoints under `http_api` routers and mount them in the app composition root.
- For external integrations, implement dedicated clients (like `ForwardClient`) with retry and error mapping.
- For background processing, prefer durable patterns (outbox, idempotency keys) to handle failures and retries safely.
- For MCP tools, define tools in `mcp_bridge/server.py` and enforce caller scoping via `mcp_bridge/auth.py`.

Example patterns:
- Durable custom tool execution with outbox deduplication and replay-safe posting.
- Caller-scoped authorization for MCP tools based on workspace vs identity tokens.

**Section sources**
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)

### Implementing Custom Tools
Custom tools follow a consistent pattern:
- Claim an event in the outbox to prevent duplicate execution.
- Execute business action via the business client with caller scoping.
- Persist result before posting back to forward channel.
- Submit result event with idempotency key to ensure safe replay.

Error handling:
- Map permission and business errors to structured responses.
- Propagate transport failures so SSE lease release triggers redelivery.

```mermaid
flowchart TD
Start(["Receive custom tool event"]) --> Claim["Claim event in outbox"]
Claim --> DoneCheck{"Already done?"}
DoneCheck --> |Yes| Replay["Replay posted result"]
DoneCheck --> |No| Execute["Execute business action"]
Execute --> Complete["Complete outbox with result"]
Complete --> Post["Submit result event to forward"]
Replay --> Post
Post --> End(["Done"])
```

**Diagram sources**
- [executor.py:60-77](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L77)

**Section sources**
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)

### Debugging Async Applications
Strategies:
- Use structured logging (structlog) to trace events across async boundaries.
- Inspect signal handling and shutdown order in the app lifecycle.
- Verify SSE stream behavior and Last-Event-ID handling for gap recovery.
- Use httpx-sse EventSource to debug streaming responses.

Tips:
- Add logs around retries and auth refresh in the forward client.
- Validate token resolution in MCP auth middleware.
- Check database pragmas for SQLite concurrency behavior.

**Section sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)

## Dependency Analysis
High-level dependency relationships:

```mermaid
graph LR
App["app.py"] --> Config["config.py"]
App --> DB["store/db.py"]
App --> AdminAPI["http_api/admin.py"]
App --> Forward["forward/client.py"]
App --> Tools["tools/executor.py"]
Tools --> Business["tools/business.py"]
App --> MCP["mcp_bridge/server.py"]
MCP --> Auth["mcp_bridge/auth.py"]
App --> Secrets["secrets/env.py"]
```

**Diagram sources**
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)
- [config.py:1-77](file://b3-qoder-backend/src/b3_backend/config.py#L1-L77)
- [db.py:1-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L1-L26)
- [admin.py:1-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L78)
- [client.py:1-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L244)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [env.py:1-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L1-L20)

**Section sources**
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)

## Performance Considerations
- Database:
  - SQLite WAL mode improves concurrent reads/writes.
  - Busy timeout reduces contention during short lock bursts.
- HTTP:
  - Shared httpx.AsyncClient reduces connection overhead.
  - Retries with exponential backoff mitigate transient failures.
- Streaming:
  - SSE streams minimize latency for agent message deltas.
- Memory:
  - Enforce upload size limits to prevent memory spikes.

Recommendations:
- Monitor Prometheus metrics exposed by prometheus-client.
- Profile CPU-bound operations with cProfile or async-aware profilers.
- Tune retry delays and timeouts based on observed network conditions.

**Section sources**
- [db.py:9-22](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L22)
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

## Troubleshooting Guide
Common issues and resolutions:
- Missing secrets:
  - Ensure required secrets are present in `.env` or environment; EnvSecretsProvider raises a specific error when absent.
- Invalid configuration:
  - Validators enforce non-empty connector UUID, minimum admin token length, and SAT TTL bounds.
- Authentication failures:
  - MCP bearer auth returns 401 when no valid token is provided; verify workspace or identity tokens.
- Forward client errors:
  - 401 triggers token refresh; 409 indicates session busy or disabled identity; budget exceeded is terminal for the turn.
- File uploads:
  - Enforced 500 MiB limit; ensure content size is within bounds.

Debugging steps:
- Validate settings with `get_settings()` and inspect field values.
- Check logs for startup messages and shutdown coordination.
- Use pytest fixtures to isolate DB state and run unit tests without network.

**Section sources**
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)
- [config.py:52-71](file://b3-qoder-backend/src/b3_backend/config.py#L52-L71)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)
- [conftest.py:22-52](file://b3-qoder-backend/tests/conftest.py#L22-L52)

## Conclusion
This development guide provides a comprehensive overview of setting up the environment, adhering to code standards, contributing effectively, extending functionality, and maintaining performance and reliability. By following these practices, contributors can maintain code quality, ensure consistency, and deliver robust features for the B3 Networks Qoder Integration Backend.

## Appendices

### Appendix A: Configuration Reference
Key configuration fields and defaults:
- environment: local/staging/prod
- log_level: INFO
- database_url: sqlite+aiosqlite:///./b3_backend.db
- secrets_backend: env/aws
- agentduet_*: API key, connector UUID, base URL
- qoder_*: SA key, API base URLs, environment ID, template name, model, SAT TTL
- admin_api_token: strong token required
- http_host/http_port: default 0.0.0.0:8080
- mcp_*: mount path, workspace token, identity tokens map, allowed hosts
- b3_business_*: base URL and token for business API
- session_silence_window_seconds: 1800
- dedup_processing_stale_seconds: 300
- forward_turn_timeout_seconds: 300

**Section sources**
- [config.py:8-50](file://b3-qoder-backend/src/b3_backend/config.py#L8-L50)

### Appendix B: Test Lanes
- Unit tests: always run; no network required.
- Contract tests: hit real endpoints; enable with RUN_CONTRACT=1.
- Chaos tests: inject network faults; enable with RUN_CHAOS=1.

**Section sources**
- [pyproject.toml:43-50](file://b3-qoder-backend/pyproject.toml#L43-L50)
- [conftest.py:11-31](file://b3-qoder-backend/tests/conftest.py#L11-L31)
# Deployment & Operations

<cite>
**Referenced Files in This Document**
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/__main__.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [alembic.ini](file://b3-qoder-backend/alembic.ini)
- [env.py](file://b3-qoder-backend/src/b3_backend/migrations/env.py)
- [0001_initial.py](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py)
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [pyproject.toml](file://b3-qoder-backend/pyproject.toml)
- [test_app_health.py](file://b3-qoder-backend/tests/unit/test_app_health.py)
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
This document provides production deployment and operations guidance for the B3 Networks Qoder Integration Backend. It covers containerization, orchestration, cloud deployment patterns, monitoring and observability, scaling, backup and recovery, disaster recovery, maintenance, security hardening, certificate management, network security, troubleshooting, log analysis, performance profiling, incident response runbooks, and capacity planning. The content is grounded in the repository’s configuration, application lifecycle, database setup, MCP bridge, admin API, token management, and secrets handling.

## Project Structure
The backend is a FastAPI + Uvicorn service with:
- A composition root that initializes services, mounts optional MCP, and runs HTTP and telecom workers under a single process lifecycle.
- Configuration via pydantic-settings with environment-driven settings.
- Async SQLAlchemy engine and Alembic migrations.
- Optional MCP server mounted at a configurable path.
- Admin API protected by bearer authentication.
- Token manager for Qoder service account tokens.
- Secrets provider abstraction (environment-based).

```mermaid
graph TB
subgraph "Process"
A["FastAPI App<br/>build_app()"]
B["Uvicorn Server<br/>_Server.serve()"]
C["Telecom Worker<br/>telecom.run()"]
D["MCP Bridge<br/>build_mcp_app()"]
E["Admin Router<br/>build_admin_router()"]
end
subgraph "Data"
F["AsyncEngine<br/>build_engine()"]
G["SessionMaker<br/>build_sessionmaker()"]
H["Alembic Migrations"]
end
subgraph "External"
I["Qoder APIs"]
J["Business API"]
K["Secrets Provider"]
end
A --> B
A --> D
A --> E
B --> F
F --> G
G --> H
A --> I
A --> J
A --> K
C --> I
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)

**Section sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)
- [0001_initial.py:1-50](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L1-L50)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)

## Core Components
- Application entrypoint and lifecycle:
  - The console entrypoint invokes the async runner which sets up the engine, sessions, repositories, clients, and servers.
  - Signal handling ensures graceful shutdown of HTTP intake and telecom worker.
  - Health endpoint returns a simple status for probes.
- Configuration:
  - Settings include HTTP host/port, MCP mount path, Qoder endpoints, SAT TTL and refresh skew, business API toggles, session and dedup timeouts, and logging level.
- Database:
  - Async engine with pool_pre_ping; SQLite-specific pragmas for WAL and busy timeout; sessionmaker configured without expire-on-commit.
- MCP bridge:
  - Streamable HTTP MCP app with optional DNS rebinding protection and allowed hosts/origins; stateless HTTP mode; auth context middleware exposed to tools.
- Admin API:
  - Bearer-guarded routes for template bootstrap, identity ensure, and file upload with size limits.
- Token management:
  - Service Account Token issuance, caching with skew-based refresh, metadata persistence, invalidation on auth errors, and revocation with audit trail.
- Secrets:
  - Environment-backed provider with explicit overrides from settings.

Operational implications:
- Containerize a single-process service exposing HTTP on a configurable port.
- Use environment variables or secret managers to supply sensitive values.
- Run migrations before starting the service.
- Mount MCP only when business API is configured.
- Expose /healthz for liveness and readiness checks.

**Section sources**
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

## Architecture Overview
The runtime composes an HTTP server, optional MCP sub-application, and a telecom worker within one process. The HTTP server exposes health and admin endpoints; MCP is conditionally mounted based on business API configuration. All outbound calls use a shared httpx client. Database access uses async SQLAlchemy with Alembic for schema evolution.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Uvicorn as "Uvicorn"
participant App as "FastAPI App"
participant Admin as "Admin Router"
participant MCP as "MCP Bridge"
participant DB as "SQLAlchemy Engine"
participant Qoder as "Qoder API"
participant Business as "Business API"
Client->>Uvicorn : GET /healthz
Uvicorn->>App : Route to healthz()
App-->>Client : {"status" : "ok"}
Client->>Uvicorn : POST /admin/*
Uvicorn->>App : Include router
App->>Admin : Handle request
Admin->>Qoder : Admin operations
Admin-->>Client : Response
Note over App,MCP : MCP mounted when business API configured
App->>MCP : Forward requests at mcp_mount_path
MCP->>Business : Call tools with scoped caller
Business-->>MCP : Results
MCP-->>Client : JSON responses
App->>DB : Initialize engine/sessions
DB-->>App : Ready
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

## Detailed Component Analysis

### Lifecycle and Shutdown
- The runner initializes the engine, sessions, dedup repo, and clears stale processing leases.
- Signals SIGINT/SIGTERM are captured to trigger orderly shutdown.
- HTTP server and telecom worker are started concurrently; shutdown stops HTTP intake and disconnects telecom links.

```mermaid
flowchart TD
Start(["Process start"]) --> Init["Initialize engine, sessions, repos"]
Init --> ClearLeases["Reset processing leases"]
ClearLeases --> RegisterSignals["Register SIGINT/SIGTERM handlers"]
RegisterSignals --> StartHTTP["Start HTTP server"]
RegisterSignals --> StartTelecom["Start telecom worker"]
StartHTTP --> Running["Running"]
StartTelecom --> Running
Running --> Signal{"Signal received?"}
Signal --> |Yes| StopHTTP["Stop HTTP server"]
StopHTTP --> StopTelecom["Shutdown telecom"]
StopTelecom --> Dispose["Dispose engine"]
Dispose --> End(["Process exit"])
Signal --> |No| Running
```

**Diagram sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)

**Section sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)

### Configuration and Secrets
- Settings define environment, logging level, database URL, secrets backend, Qoder endpoints, SAT TTL and refresh skew, admin token, HTTP host/port, MCP mount path, allowed hosts, business API toggle, session/dedup timeouts.
- Validators enforce non-empty connector UUID, minimum admin token length, and SAT TTL bounds.
- Secrets provider reads from explicit overrides first, then environment variables.

Operational notes:
- Supply all required secrets via environment or secret manager.
- For public deployments, configure MCP allowed hosts to prevent DNS rebinding.
- Tune SAT TTL and refresh skew to balance token reuse and rotation frequency.

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

### Database and Migrations
- Async engine created with pool_pre_ping; SQLite dialect enables WAL journal mode and busy timeout to reduce contention.
- Sessionmaker configured without expire-on-commit for long-lived sessions.
- Alembic script location points to migrations; env reads DATABASE_URL from environment; supports offline and online modes.

Operational procedures:
- Ensure DATABASE_URL is set before running migrations.
- Run migrations prior to starting the service.
- For SQLite, prefer WAL mode and tune busy_timeout if needed.
- For production, consider switching to a robust RDBMS and adjusting connection pooling accordingly.

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [alembic.ini:1-39](file://b3-qoder-backend/alembic.ini#L1-L39)
- [env.py:1-62](file://b3-qoder-backend/src/b3_backend/migrations/env.py#L1-L62)
- [0001_initial.py:1-50](file://b3-qoder-backend/src/b3_backend/migrations/versions/0001_initial.py#L1-L50)

### MCP Bridge Security and Scoping
- MCP app can enable DNS rebinding protection and restrict allowed hosts/origins.
- Stateless HTTP mode ensures per-request task context propagation.
- AuthContextMiddleware is explicitly added so tools can access authenticated claims.
- Customer scoping enforces identity-bound external_id or requires explicit customer_id for workspace scope.

Operational guidance:
- Always set allowed_hosts when exposing MCP publicly.
- Validate that identity credentials carry bound external_id.
- Treat workspace calls as requiring explicit customer_id.

**Section sources**
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

### Admin API and File Upload
- Routes require bearer authentication via dependency injection.
- Template bootstrap validates environment/model configuration.
- Identity ensure creates or updates identities.
- File upload enforces maximum bytes limit and forwards to forward client.

Operational considerations:
- Protect /admin endpoints behind a reverse proxy with TLS and IP allowlists.
- Enforce upload size limits at the proxy layer as well.
- Monitor 502 responses from upstream admin operations.

**Section sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)

### Token Manager and Revocation
- Issues Administrator SAT and per-identity SATs with caching and skew-based refresh.
- Persists token metadata (auth_token_id, issued_at, expires_at) without storing SAT strings.
- Invalidates cached tokens on auth errors; supports revocation with reason and audit marking.

Operational practices:
- Rotate SA keys via secret management; invalidate caches on rotation.
- Monitor token expiry and refresh skew to avoid gaps.
- Implement revocation workflows for compromised tokens.

**Section sources**
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)

## Dependency Analysis
Key runtime dependencies:
- FastAPI/Uvicorn for HTTP serving.
- httpx for outbound calls.
- SQLAlchemy async engine and alembic for migrations.
- structlog and prometheus-client declared as dependencies (logging and metrics libraries available).
- websockets and agentduet for telecom integration.

```mermaid
graph LR
App["app.py"] --> Config["config.py"]
App --> DB["store/db.py"]
App --> Admin["http_api/admin.py"]
App --> MCP["mcp_bridge/server.py"]
App --> Tokens["tokens/manager.py"]
App --> Secrets["secrets/env.py"]
MCP --> Business["tools/business.py"]
Admin --> Forward["forward/client.py"]
Tokens --> Secrets
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

**Section sources**
- [pyproject.toml:1-60](file://b3-qoder-backend/pyproject.toml#L1-L60)

## Performance Considerations
- Concurrency model:
  - Single-process Uvicorn with asyncio; scale horizontally by running multiple replicas behind a load balancer.
- Database tuning:
  - SQLite WAL and busy_timeout help under concurrent readers/writers; for high concurrency, migrate to PostgreSQL/MySQL and tune connection pools.
- Timeouts:
  - Dedup processing stale window, forward turn timeout, and session silence window should be tuned to workload characteristics.
- Token refresh:
  - SAT TTL and refresh skew control cache hit rates and upstream call frequency; adjust to balance latency and token churn.
- Memory and CPU:
  - Keep process memory bounded; monitor GC pressure and long-running tasks; profile hot paths in forward and business tool calls.
- Network:
  - Reuse httpx client connections; ensure upstream rate limits and circuit breakers are configured where applicable.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Startup failures:
  - Missing or invalid environment variables for required settings; check validators for admin token length and connector UUID.
  - Database connectivity errors; verify DATABASE_URL and migration status.
- Health checks failing:
  - Confirm /healthz responds with 200; test via ASGI transport or HTTP probe.
- Admin API 502 errors:
  - Upstream admin operations failed; inspect logs and validate environment/model configuration.
- MCP authentication errors:
  - Ensure allowed_hosts and transport security settings match deployment domain; verify auth context middleware is present.
- Token errors:
  - Check SA key availability and upstream SAT exchange responses; review invalidation and revocation flows.

Log analysis techniques:
- Use structured logging library (structlog) to emit contextual fields; correlate logs by request/session identifiers.
- Filter by log levels and component names; aggregate logs centrally.

Performance profiling:
- Profile Python code using standard profilers; focus on forward client calls, business tool execution, and database queries.
- Monitor Prometheus metrics (library available) and integrate with your metrics stack.

Operational runbook snippets:
- Verify environment variables and secrets resolution.
- Run migrations against the target database.
- Probe /healthz and /admin endpoints.
- Inspect token cache and metadata tables for anomalies.

**Section sources**
- [test_app_health.py:1-13](file://b3-qoder-backend/tests/unit/test_app_health.py#L1-L13)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)

## Conclusion
The B3 Networks Qoder Integration Backend is designed for horizontal scalability, secure token handling, and flexible MCP integration. Production deployments should emphasize environment-driven configuration, robust migrations, strict MCP host restrictions, and careful tuning of timeouts and token lifetimes. Monitoring, structured logging, and clear operational runbooks will improve reliability and incident response.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Containerization with Docker
- Build a minimal image using the project’s Python version constraint and dependencies.
- Copy the package built by hatchling into the image.
- Set environment variables for all required settings and secrets.
- Expose the configured HTTP port and run the console entrypoint.

[No sources needed since this section provides general guidance]

### Orchestration with Kubernetes
- Deploy a Deployment with replicas scaled according to traffic.
- Configure LivenessProbe and ReadinessProbe against /healthz.
- Use ConfigMaps and Secrets for configuration and sensitive values.
- Apply NetworkPolicies to restrict egress to Qoder and Business APIs.
- Use HorizontalPodAutoscaler based on CPU/memory or custom metrics.

[No sources needed since this section provides general guidance]

### Cloud Platform Deployments
- Use managed databases for production; update DATABASE_URL accordingly.
- Store secrets in cloud secret managers; inject via environment variables.
- Place the service behind a managed load balancer with TLS termination.
- Enable access logs and centralized logging pipelines.

[No sources needed since this section provides general guidance]

### Monitoring and Observability
- Metrics:
  - The project declares prometheus-client; expose metrics endpoints via your framework or sidecar.
- Logging:
  - Use structlog for structured logs; include correlation IDs and component names.
- Health:
  - Rely on /healthz for liveness; implement readiness checks that validate database connectivity and upstream reachability.

[No sources needed since this section provides general guidance]

### Scaling Considerations
- Horizontal scaling:
  - Multiple replicas behind a load balancer; ensure statelessness except for in-process caches.
- Resource allocation:
  - Right-size CPU and memory; monitor GC and long-running tasks.
- Performance tuning:
  - Adjust dedup stale window, forward turn timeout, and SAT TTL/refresh skew based on observed latency and error rates.

[No sources needed since this section provides general guidance]

### Backup and Recovery Procedures
- Backups:
  - Schedule regular backups of the database; for SQLite, ensure consistent snapshots while WAL is enabled.
- Recovery:
  - Restore the database, apply migrations, and restart the service.
- Data integrity:
  - Verify token metadata and session records after recovery.

[No sources needed since this section provides general guidance]

### Disaster Recovery Planning
- Define RPO/RTO targets aligned with business needs.
- Maintain cross-region database replication and automated failover.
- Test restoration procedures regularly; document rollback steps for migrations.

[No sources needed since this section provides general guidance]

### Maintenance Operations
- Rolling updates:
  - Update replicas incrementally; verify /healthz after each rollout.
- Migration strategy:
  - Run migrations before deploying new versions; ensure backward compatibility.
- Secret rotation:
  - Rotate SA keys and admin tokens; invalidate caches and revoke old tokens as needed.

[No sources needed since this section provides general guidance]

### Security Hardening Practices
- Certificate management:
  - Terminate TLS at the ingress; rotate certificates automatically.
- Network security:
  - Restrict egress to known endpoints; apply least-privilege IAM roles.
- Authentication:
  - Enforce bearer tokens for /admin; protect MCP with allowed hosts and transport security.
- Secrets:
  - Never commit secrets; use environment variables or secret managers; validate strong tokens.

[No sources needed since this section provides general guidance]

### Incident Response Runbooks
- Symptom: High 5xx errors on /admin
  - Validate environment/model configuration; check upstream admin API; inspect logs for AdminError details.
- Symptom: MCP authentication failures
  - Verify allowed_hosts and transport security; confirm auth context middleware presence.
- Symptom: Token issuance failures
  - Check SA key availability; review SAT exchange responses; invalidate caches and retry.

[No sources needed since this section provides general guidance]

### Capacity Planning Guidelines
- Estimate peak concurrent conversations and map to replica count.
- Size CPU/memory based on profiling results and expected throughput.
- Plan database capacity for read/write ratios and query complexity.
- Monitor token refresh rates and adjust TTL/refresh skew to minimize upstream load.

[No sources needed since this section provides general guidance]
# Deployment & Operations

<cite>
**Referenced Files in This Document**
- [Dockerfile](file://b3-qoder-backend/deploy/Dockerfile)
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
- [logging.py](file://b3-qoder-backend/src/b3_backend/obs/logging.py)
- [metrics.py](file://b3-qoder-backend/src/b3_backend/obs/metrics.py)
</cite>

## Update Summary
**Changes Made**
- Added comprehensive Docker containerization section with production-ready Dockerfile
- Updated containerization guidance to include SQLite data persistence with volume mounting
- Enhanced process management documentation covering graceful shutdown handling
- Added health check configuration for container orchestration
- Updated monitoring and observability section with Prometheus metrics endpoint
- Expanded Kubernetes deployment examples with proper volume mounts and health checks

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
This document provides production deployment and operations guidance for the B3 Networks Qoder Integration Backend. It covers containerization with Docker, orchestration with Kubernetes, cloud deployment patterns, monitoring and observability, scaling, backup and recovery, disaster recovery, maintenance, security hardening, certificate management, network security, troubleshooting, log analysis, performance profiling, incident response runbooks, and capacity planning. The content is grounded in the repository's configuration, application lifecycle, database setup, MCP bridge, admin API, token management, and secrets handling.

## Project Structure
The backend is a FastAPI + Uvicorn service with:
- A composition root that initializes services, mounts optional MCP, and runs HTTP and telecom workers under a single process lifecycle.
- Configuration via pydantic-settings with environment-driven settings.
- Async SQLAlchemy engine and Alembic migrations.
- Optional MCP server mounted at a configurable path.
- Admin API protected by bearer authentication.
- Token manager for Qoder service account tokens.
- Secrets provider abstraction (environment-based).
- Production-ready Docker containerization with SQLite data persistence.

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
I["SQLite Database<br/>/data/b3_backend.db"]
end
subgraph "External"
J["Qoder APIs"]
K["Business API"]
L["Secrets Provider"]
end
subgraph "Container"
M["Docker Image<br/>python:3.12-slim"]
N["Volume Mount<br/>/data"]
O["Health Check<br/>/healthz"]
end
A --> B
A --> D
A --> E
B --> F
F --> G
G --> H
A --> J
A --> K
A --> L
C --> J
M --> N
N --> I
O --> A
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [Dockerfile:1-33](file://b3-qoder-backend/deploy/Dockerfile#L1-L33)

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
- Containerization:
  - Production-ready Docker image with Python 3.12-slim base, uv dependency management, SQLite data persistence, and health checks.

Operational implications:
- Containerize a single-process service exposing HTTP on port 8080.
- Use environment variables or secret managers to supply sensitive values.
- Run migrations before starting the service.
- Mount SQLite data directory as a persistent volume.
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
- [Dockerfile:1-33](file://b3-qoder-backend/deploy/Dockerfile#L1-L33)

## Architecture Overview
The runtime composes an HTTP server, optional MCP sub-application, and a telecom worker within one process. The HTTP server exposes health and admin endpoints; MCP is conditionally mounted based on business API configuration. All outbound calls use a shared httpx client. Database access uses async SQLAlchemy with Alembic for schema evolution. The containerized deployment includes SQLite data persistence through volume mounting and built-in health checking.

```mermaid
sequenceDiagram
participant Client as "Client"
participant Uvicorn as "Uvicorn"
participant App as "FastAPI App"
participant Admin as "Admin Router"
participant MCP as "MCP Bridge"
participant DB as "SQLAlchemy Engine"
participant SQLite as "SQLite Database"
participant Qoder as "Qoder API"
participant Business as "Business API"
participant Docker as "Docker Health Check"
Client->>Uvicorn : GET /healthz
Uvicorn->>App : Route to healthz()
App-->>Client : {"status" : "ok"}
Docker->>Uvicorn : GET /healthz
Uvicorn->>App : Route to healthz()
App-->>Docker : {"status" : "ok"}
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
DB->>SQLite : Connect with WAL mode
SQLite-->>DB : Ready
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [Dockerfile:29-30](file://b3-qoder-backend/deploy/Dockerfile#L29-L30)

## Detailed Component Analysis

### Lifecycle and Shutdown
- The runner initializes the engine, sessions, dedup repo, and clears stale processing leases.
- Signals SIGINT/SIGTERM are captured to trigger orderly shutdown.
- HTTP server and telecom worker are started concurrently; shutdown stops HTTP intake and disconnects telecom links.
- Graceful shutdown ensures in-flight requests complete before process termination.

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

### Containerization with Docker
- **Base Image**: Uses `python:3.12-slim` for minimal footprint and security.
- **Dependency Management**: Leverages `uv` for fast, reproducible dependency installation with bytecode compilation.
- **Layer Optimization**: Dependencies installed first for better cache utilization.
- **Security**: Runs as non-root user `app` with dedicated `/data` directory for SQLite persistence.
- **Data Persistence**: SQLite database stored in `/data/b3_backend.db` with volume mounting support.
- **Health Checking**: Built-in health check endpoint at `/healthz` with configurable intervals.
- **Graceful Shutdown**: Schema migrations run first, then application starts with proper signal handling.

Key features:
- Multi-stage build with dependency caching
- Non-root user execution for security
- Persistent SQLite storage via volume mounts
- Configurable health checks for container orchestration
- Automatic schema migration on startup

**Updated** Added comprehensive Docker containerization with production-ready configuration

**Section sources**
- [Dockerfile:1-33](file://b3-qoder-backend/deploy/Dockerfile#L1-L33)

### Configuration and Secrets
- Settings define environment, logging level, database URL, secrets backend, Qoder endpoints, SAT TTL and refresh skew, admin token, HTTP host/port, MCP mount path, allowed hosts, business API toggle, session/dedup timeouts.
- Validators enforce non-empty connector UUID, minimum admin token length, and SAT TTL bounds.
- Secrets provider reads from explicit overrides first, then environment variables.

Operational notes:
- Supply all required secrets via environment or secret manager.
- For public deployments, configure MCP allowed hosts to prevent DNS rebinding.
- Tune SAT TTL and refresh skew to balance token reuse and rotation frequency.
- Default database URL points to SQLite in `/data` directory for containerized deployments.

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
- In containers, migrations run automatically before application startup.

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
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-78)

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
- Container optimization:
  - Use multi-stage builds and dependency caching for faster deployments.
  - Right-size container resources based on actual usage patterns.

## Troubleshooting Guide
Common issues and resolutions:
- Startup failures:
  - Missing or invalid environment variables for required settings; check validators for admin token length and connector UUID.
  - Database connectivity errors; verify DATABASE_URL and migration status.
  - Container permission issues; ensure proper file ownership for SQLite data directory.
- Health checks failing:
  - Confirm /healthz responds with 200; test via ASGI transport or HTTP probe.
  - Verify container health check configuration matches application port.
- Admin API 502 errors:
  - Upstream admin operations failed; inspect logs and validate environment/model configuration.
- MCP authentication errors:
  - Ensure allowed_hosts and transport security settings match deployment domain; verify auth context middleware is present.
- Token errors:
  - Check SA key availability and upstream SAT exchange responses; review invalidation and revocation flows.
- Data persistence issues:
  - Verify SQLite volume mount permissions and WAL mode operation.

Log analysis techniques:
- Use structured logging library (structlog) to emit contextual fields; correlate logs by request/session identifiers.
- Filter by log levels and component names; aggregate logs centrally.
- Monitor container logs for startup and shutdown events.

Performance profiling:
- Profile Python code using standard profilers; focus on forward client calls, business tool execution, and database queries.
- Monitor Prometheus metrics (library available) and integrate with your metrics stack.
- Analyze container resource usage and optimize accordingly.

Operational runbook snippets:
- Verify environment variables and secrets resolution.
- Run migrations against the target database.
- Probe /healthz and /admin endpoints.
- Inspect token cache and metadata tables for anomalies.
- Check container health status and resource utilization.

**Section sources**
- [test_app_health.py:1-13](file://b3-qoder-backend/tests/unit/test_app_health.py#L1-L13)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [Dockerfile:29-30](file://b3-qoder-backend/deploy/Dockerfile#L29-L30)

## Conclusion
The B3 Networks Qoder Integration Backend is designed for horizontal scalability, secure token handling, and flexible MCP integration. Production deployments should emphasize environment-driven configuration, robust migrations, strict MCP host restrictions, and careful tuning of timeouts and token lifetimes. The containerized deployment provides SQLite data persistence, health checking, and graceful shutdown capabilities. Monitoring, structured logging, and clear operational runbooks will improve reliability and incident response.

## Appendices

### Containerization with Docker
- **Build Process**:
  - Use the provided Dockerfile in `deploy/` directory.
  - Base image: `python:3.12-slim` with `uv` for dependency management.
  - Multi-stage build with dependency caching for optimal performance.
- **Configuration**:
  - Set environment variables for all required settings and secrets.
  - Configure `DATABASE_URL` to point to SQLite in `/data` directory.
  - Expose port 8080 for HTTP traffic.
- **Data Persistence**:
  - Mount `/data` volume for SQLite database persistence.
  - Database file: `/data/b3_backend.db`.
  - Ensure proper file permissions for the `app` user.
- **Health Checks**:
  - Built-in health check endpoint at `/healthz`.
  - Configurable health check intervals and timeouts.
  - Returns `{"status": "ok"}` when healthy.
- **Startup Sequence**:
  - Schema migrations run first (`alembic upgrade head`).
  - Application starts with proper signal handling.
  - Graceful shutdown on SIGINT/SIGTERM signals.

**Updated** Comprehensive Docker containerization with production-ready configuration

**Section sources**
- [Dockerfile:1-33](file://b3-qoder-backend/deploy/Dockerfile#L1-L33)

### Orchestration with Kubernetes
- **Deployment Configuration**:
  - Deploy a Deployment with replicas scaled according to traffic.
  - Configure LivenessProbe and ReadinessProbe against `/healthz`.
  - Use ConfigMaps and Secrets for configuration and sensitive values.
  - Apply NetworkPolicies to restrict egress to Qoder and Business APIs.
  - Use HorizontalPodAutoscaler based on CPU/memory or custom metrics.
- **Volume Management**:
  - Mount PersistentVolumeClaim for `/data` directory.
  - Ensure proper storage class and backup policies.
  - Configure volume permissions for the `app` user.
- **Resource Allocation**:
  - Set appropriate CPU and memory requests/limits.
  - Configure pod disruption budgets for rolling updates.
  - Monitor resource utilization and adjust quotas.

**Updated** Enhanced Kubernetes deployment with volume mounts and health checks

**Section sources**
- [Dockerfile:21-30](file://b3-qoder-backend/deploy/Dockerfile#L21-L30)

### Cloud Platform Deployments
- Use managed databases for production; update DATABASE_URL accordingly.
- Store secrets in cloud secret managers; inject via environment variables.
- Place the service behind a managed load balancer with TLS termination.
- Enable access logs and centralized logging pipelines.
- Configure auto-scaling based on traffic patterns.
- Set up monitoring and alerting for critical metrics.

### Monitoring and Observability
- **Metrics**:
  - The project declares prometheus-client; expose metrics endpoints via your framework or sidecar.
  - Custom metrics for HTTP requests, turns, voice calls, and reconciliation runs.
  - Dedicated CollectorRegistry for deterministic testing.
- **Logging**:
  - Use structlog for structured logs; include correlation IDs and component names.
  - JSON-formatted logs for easy parsing and aggregation.
  - Contextual logging with request/session identifiers.
- **Health**:
  - Rely on `/healthz` for liveness; implement readiness checks that validate database connectivity and upstream reachability.
  - Built-in health checking for container orchestration.
  - Configurable health check intervals and timeouts.

**Updated** Enhanced monitoring with Prometheus metrics and structured logging

**Section sources**
- [logging.py:1-47](file://b3-qoder-backend/src/b3_backend/obs/logging.py#L1-L47)
- [metrics.py:1-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L1-L50)
- [app.py:68-82](file://b3-qoder-backend/src/b3_backend/app.py#L68-L82)

### Scaling Considerations
- Horizontal scaling:
  - Multiple replicas behind a load balancer; ensure statelessness except for in-process caches.
- Resource allocation:
  - Right-size CPU and memory; monitor GC and long-running tasks.
- Performance tuning:
  - Adjust dedup stale window, forward turn timeout, and SAT TTL/refresh skew based on observed latency and error rates.
- Container scaling:
  - Scale horizontally with container orchestration platforms.
  - Use horizontal pod autoscaling based on CPU/memory metrics.
  - Configure pod anti-affinity for high availability.

### Backup and Recovery Procedures
- **Backups**:
  - Schedule regular backups of the SQLite database file at `/data/b3_backend.db`.
  - Ensure consistent snapshots while WAL is enabled.
  - Backup both database files and any associated metadata.
- **Recovery**:
  - Restore the database, apply migrations, and restart the service.
  - Verify database integrity after restoration.
  - Test recovery procedures regularly.
- **Data Integrity**:
  - Verify token metadata and session records after recovery.
  - Check WAL mode operation and database consistency.

**Updated** Enhanced backup procedures for SQLite with WAL mode

**Section sources**
- [db.py:11-20](file://b3-qoder-backend/src/b3_backend/store/db.py#L11-L20)
- [Dockerfile:24-26](file://b3-qoder-backend/deploy/Dockerfile#L24-L26)

### Disaster Recovery Planning
- Define RPO/RTO targets aligned with business needs.
- Maintain cross-region database replication and automated failover.
- Test restoration procedures regularly; document rollback steps for migrations.
- Plan for container orchestration platform failures.
- Implement automated backup and recovery workflows.

### Maintenance Operations
- Rolling updates:
  - Update replicas incrementally; verify `/healthz` after each rollout.
- Migration strategy:
  - Run migrations before deploying new versions; ensure backward compatibility.
  - Automated migration execution in container startup.
- Secret rotation:
  - Rotate SA keys and admin tokens; invalidate caches and revoke old tokens as needed.
- Container maintenance:
  - Regularly update base images and dependencies.
  - Monitor container resource usage and optimize as needed.

**Updated** Enhanced maintenance procedures for containerized deployments

**Section sources**
- [Dockerfile:32-33](file://b3-qoder-backend/deploy/Dockerfile#L32-L33)

### Security Hardening Practices
- Certificate management:
  - Terminate TLS at the ingress; rotate certificates automatically.
- Network security:
  - Restrict egress to known endpoints; apply least-privilege IAM roles.
- Authentication:
  - Enforce bearer tokens for `/admin`; protect MCP with allowed hosts and transport security.
- Secrets:
  - Never commit secrets; use environment variables or secret managers; validate strong tokens.
- Container security:
  - Run as non-root user (`app`).
  - Use minimal base images and keep dependencies updated.
  - Scan images for vulnerabilities regularly.

**Updated** Enhanced security practices for containerized deployments

**Section sources**
- [Dockerfile:21-22](file://b3-qoder-backend/deploy/Dockerfile#L21-L22)

### Incident Response Runbooks
- Symptom: High 5xx errors on `/admin`
  - Validate environment/model configuration; check upstream admin API; inspect logs for AdminError details.
- Symptom: MCP authentication failures
  - Verify allowed_hosts and transport security; confirm auth context middleware presence.
- Symptom: Token issuance failures
  - Check SA key availability; review SAT exchange responses; invalidate caches and retry.
- Symptom: Container health check failures
  - Verify application startup sequence; check database connectivity; review container logs.
- Symptom: Data persistence issues
  - Check volume mount permissions; verify SQLite WAL mode; inspect database file integrity.

**Updated** Enhanced incident response for containerized deployments

**Section sources**
- [Dockerfile:29-30](file://b3-qoder-backend/deploy/Dockerfile#L29-L30)

### Capacity Planning Guidelines
- Estimate peak concurrent conversations and map to replica count.
- Size CPU/memory based on profiling results and expected throughput.
- Plan database capacity for read/write ratios and query complexity.
- Monitor token refresh rates and adjust TTL/refresh skew to minimize upstream load.
- Plan container resource allocation based on actual usage patterns.
- Configure auto-scaling thresholds based on performance metrics.
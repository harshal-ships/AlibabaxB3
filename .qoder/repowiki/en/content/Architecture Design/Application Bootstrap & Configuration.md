# Application Bootstrap & Configuration

<cite>
**Referenced Files in This Document**   
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [secrets/base.py](file://b3-qoder-backend/src/b3_backend/secrets/base.py)
- [secrets/env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/__main__.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [test_app_health.py](file://b3-qoder-backend/tests/unit/test_app_health.py)
- [reconcile.py](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py)
- [lifecycle.py](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py)
- [metrics.py](file://b3-qoder-backend/src/b3_backend/obs/metrics.py)
</cite>

## Update Summary
**Changes Made**   
- Updated FastAPI application lifecycle section to document new `/readyz` and `/metrics` endpoints alongside existing `/healthz`.
- Added Prometheus metrics integration section covering the dedicated registry, HTTP observability metrics, turn metrics, voice call metrics, and usage reconciliation metrics.
- Added Usage Reconciliation component section documenting hourly windowed reconciliation against the Forward usage API with crash safety and catchup behavior.
- Added Identity Lifecycle component section documenting remote-first identity operations including disable, enable, clear, delete, and config upsert.
- Updated dependency analysis diagram to include new reconciler and lifecycle components.
- Enhanced health check endpoint documentation to cover liveness vs readiness semantics.
- Updated configuration management to document new usage reconciliation settings.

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
This document explains the application bootstrap and configuration system for the B3Networks Qoder integration backend. It focuses on:

- FastAPI application lifecycle management through a custom lifespan and mounted MCP sub-application.
- Server initialization using a controlled Uvicorn server instance that avoids installing its own signal handlers.
- Dependency injection setup via explicit composition root wiring in `app.run`.
- Configuration management through a Pydantic-based `Settings` class, environment variable loading, and secret handling.
- Signal handling for graceful shutdown, concurrent task group management, and multi-endpoint health check behavior.
- Prometheus metrics exposure and usage reconciliation background tasks.
- Identity lifecycle orchestration for remote-first identity state management.
- Practical examples of startup flow, configuration validation, service registration patterns, and operational monitoring.

The goal is to make the bootstrap process understandable for both developers integrating new services and operators deploying or troubleshooting the application.

## Project Structure
The bootstrap and configuration logic lives primarily under `src/b3_backend`:

- `app.py` defines the composition root, FastAPI app factory with health/readiness/metrics endpoints, server wrapper, and runtime orchestration.
- `config.py` defines typed settings with validators and a cached loader, including usage reconciliation configuration.
- `secrets/base.py` and `secrets/env.py` define a secrets provider protocol and an environment-backed implementation.
- `http_api/auth.py` provides bearer authentication used by admin routes and mounted sub-applications.
- `__main__.py` is the console entrypoint that starts the asynchronous runtime and calls the bootstrap function.
- `usage/reconcile.py` implements hourly usage reconciliation against the Forward usage API with crash safety.
- `admin/lifecycle.py` orchestrates identity lifecycle operations with remote-first semantics.
- `obs/metrics.py` provides a dedicated Prometheus registry with HTTP, turn, voice, and reconciliation metrics.
- `tests/unit/test_app_health.py` validates the public health endpoint behavior.

```mermaid
graph TB
Entry["Console Entrypoint<br/>__main__.py"] --> Bootstrap["Bootstrap Runtime<br/>app.run()"]
Bootstrap --> SettingsLoader["Settings Loader<br/>get_settings()"]
Bootstrap --> AppFactory["App Factory<br/>build_app()"]
Bootstrap --> Services["Services & Repositories<br/>AdminClient, ForwardClient,<br/>TurnService, TelecomAdapter"]
Bootstrap --> SecretProvider["Secrets Provider<br/>EnvSecretsProvider"]
AppFactory --> HealthEndpoint["Health Endpoint<br/>/healthz"]
AppFactory --> ReadyEndpoint["Readiness Endpoint<br/>/readyz"]
AppFactory --> MetricsEndpoint["Prometheus Metrics<br/>/metrics"]
AppFactory --> MCPServer["MCP Sub-Application<br/>Optional Mount"]
Services --> AuthGuard["Admin Auth Guard<br/>require_bearer"]
Services --> UsageReconciler["Usage Reconciler<br/>Hourly reconciliation"]
Services --> IdentityLifecycle["Identity Lifecycle<br/>Remote-first operations"]
```

**Diagram sources**
- [__main__.py:8-12](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L12)
- [app.py:49-86](file://b3-qoder-backend/src/b3_backend/app.py#L49-L86)
- [app.py:96-226](file://b3-qoder-backend/src/b3_backend/app.py#L96-L226)
- [config.py:8-90](file://b3-qoder-backend/src/b3_backend/config.py#L8-L90)
- [auth.py:19-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L25)

**Section sources**
- [app.py:1-226](file://b3-qoder-backend/src/b3_backend/app.py#L1-L226)
- [config.py:1-90](file://b3-qoder-backend/src/b3_backend/config.py#L1-L90)
- [secrets/base.py:1-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L1-L12)
- [secrets/env.py:1-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L1-L20)
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [auth.py:1-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L1-L42)
- [test_app_health.py:1-13](file://b3-qoder-backend/tests/unit/test_app_health.py#L1-L13)
- [reconcile.py:1-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L1-L171)
- [lifecycle.py:1-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L1-L74)
- [metrics.py:1-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L1-L50)

## Core Components
The bootstrap system is built around a small set of core components:

| Component | Responsibility | Key Behavior |
|---|---|---|
| Console Entrypoint | Starts the application process | Runs the async bootstrap function and handles top-level keyboard interrupts |
| Bootstrap Runtime | Owns lifecycle, signals, tasks, and resources | Creates services, mounts HTTP server, manages shutdown |
| App Factory | Builds the FastAPI application | Registers health, readiness, and metrics endpoints; optional MCP mount; lifespan |
| Settings | Loads and validates configuration | Reads from environment and `.env`, enforces constraints including usage reconciliation |
| Secrets Provider | Supplies secrets to services | Supports overrides and environment variables |
| Admin Auth Guard | Protects admin endpoints | Validates Bearer token using constant-time comparison |
| Health Endpoints | Expose liveness and readiness probes | `/healthz` for process liveness, `/readyz` for dependency readiness |
| Prometheus Metrics | Exposes application metrics | Dedicated registry with HTTP, turn, voice, and reconciliation metrics |
| Usage Reconciler | Hourly usage reconciliation | Compares ledger totals with Forward usage API with crash safety |
| Identity Lifecycle | Remote-first identity operations | Disable, enable, clear, delete, and config upsert with local state sync |

These components are wired together explicitly rather than relying on framework-driven dependency injection containers. The composition root centralizes instantiation order and resource ownership.

**Section sources**
- [__main__.py:8-12](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L12)
- [app.py:49-226](file://b3-qoder-backend/src/b3_backend/app.py#L49-L226)
- [config.py:8-90](file://b3-qoder-backend/src/b3_backend/config.py#L8-L90)
- [secrets/env.py:6-19](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L19)
- [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)
- [test_app_health.py:8-12](file://b3-qoder-backend/tests/unit/test_app_health.py#L8-L12)
- [reconcile.py:51-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L51-L171)
- [lifecycle.py:25-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L25-L74)
- [metrics.py:9-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L9-L50)

## Architecture Overview
The application follows a composition-root pattern: one process owns one event loop, one task group, and one shutdown path. The bootstrap function constructs shared clients, repositories, and services, then starts the HTTP server and telecom adapter concurrently while watching for shutdown signals. New components include the usage reconciler running as a background task and identity lifecycle operations integrated into the admin router.

```mermaid
sequenceDiagram
participant CLI as "CLI / Process"
participant Main as "__main__.py"
participant Run as "app.run()"
participant Settings as "Settings"
participant Engine as "Database Engine"
participant Services as "Business & Integration Services"
participant HTTP as "HTTP Server"
participant Telecom as "Telecom Adapter"
participant Reconciler as "Usage Reconciler"
participant Shutdown as "Shutdown Watcher"
CLI->>Main : Start process
Main->>Run : asyncio.run(run())
Run->>Settings : get_settings()
Run->>Engine : build_engine(settings)
Run->>Services : construct clients, repos, turn service
Run->>Reconciler : create usage reconciler
Run->>HTTP : start uvicorn server
Run->>Telecom : start session manager
Run->>Shutdown : watch SIGINT/SIGTERM
Shutdown-->>HTTP : mark should_exit
Shutdown-->>Telecom : shutdown()
Shutdown-->>Reconciler : stop event
Run->>Engine : dispose engine
```

**Diagram sources**
- [__main__.py:8-12](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L12)
- [app.py:96-226](file://b3-qoder-backend/src/b3_backend/app.py#L96-L226)
- [config.py:88-90](file://b3-qoder-backend/src/b3_backend/config.py#L88-L90)

## Detailed Component Analysis

### FastAPI Application Lifecycle Management
The FastAPI application is created through `build_app`, which registers a lifespan context manager. The lifespan ensures that if an MCP sub-application is provided, its session manager runs for the lifetime of the main application. Because Starlette's `mount` does not invoke the mounted app's lifespan, the session manager is explicitly started inside the parent lifespan.

Key behaviors:
- A minimal FastAPI app is created with title and version metadata.
- An observability middleware is added for HTTP request tracking.
- A `/healthz` endpoint returns a static success response for liveness checks.
- A `/readyz` endpoint performs dependency checks and returns 503 when dependencies are unavailable.
- A `/metrics` endpoint exposes Prometheus metrics from a dedicated registry.
- An optional MCP ASGI app can be mounted at a configurable path.
- The lifespan wraps the MCP session manager so it is active only while the main app is running.

```mermaid
flowchart TD
Start(["build_app called"]) --> CreateApp["Create FastAPI instance"]
CreateApp --> AddMiddleware["Add Observability Middleware"]
AddMiddleware --> RegisterHealth["Register /healthz endpoint"]
RegisterHealth --> RegisterReady["Register /readyz endpoint"]
RegisterReady --> RegisterMetrics["Register /metrics endpoint"]
RegisterMetrics --> CheckMCP{"MCP app provided?"}
CheckMCP --> |Yes| MountMCP["Mount MCP sub-application"]
CheckMCP --> |No| SkipMCP["Skip MCP mount"]
MountMCP --> ReturnApp["Return FastAPI app"]
SkipMCP --> ReturnApp
```

**Diagram sources**
- [app.py:49-86](file://b3-qoder-backend/src/b3_backend/app.py#L49-L86)

**Section sources**
- [app.py:49-86](file://b3-qoder-backend/src/b3_backend/app.py#L49-L86)
- [test_app_health.py:8-12](file://b3-qoder-backend/tests/unit/test_app_health.py#L8-L12)

### Server Initialization Process
The bootstrap uses a custom `_Server` subclass of `uvicorn.Server` to prevent Uvicorn from installing its own signal handlers. This allows `app.run` to own signal handling and control shutdown ordering.

Initialization steps:
- Build database engine and session maker.
- Initialize deduplication repository and clear stale processing leases.
- Create shared HTTP client and compose services.
- Optionally build and mount MCP application.
- Construct TurnService, VoiceCallService, and TelecomAdapter.
- Create UsageReconciler and IdentityLifecycle components.
- Start HTTP server, telecom adapter, and usage reconciler concurrently.
- Watch for shutdown signals and coordinate graceful exit.

```mermaid
flowchart TD
Start(["run(settings)"]) --> LoadSettings["Load or use provided Settings"]
LoadSettings --> InitDB["Build engine and sessions"]
InitDB --> InitDedup["Initialize DedupRepo and reset leases"]
InitDedup --> ComposeServices["Compose clients, repos, services"]
ComposeServices --> OptionalMCP{"Business API configured?"}
OptionalMCP --> |Yes| BuildMCP["Build MCP server and app"]
OptionalMCP --> |No| SkipMCP["No MCP mount"]
BuildMCP --> CreateComponents["Create UsageReconciler & IdentityLifecycle"]
SkipMCP --> CreateComponents
CreateComponents --> StartTasks["Start TaskGroup"]
StartTasks --> ServeHTTP["Serve HTTP"]
StartTasks --> RunTelecom["Run Telecom Adapter"]
StartTasks --> RunReconciler["Run Usage Reconciler (if enabled)"]
StartTasks --> WatchShutdown["Watch Shutdown Signals"]
WatchShutdown --> StopServers["Mark servers should_exit"]
StopServers --> ShutdownTelecom["Call telecom.shutdown()"]
ShutdownTelecom --> DisposeDB["Dispose database engine"]
```

**Diagram sources**
- [app.py:89-93](file://b3-qoder-backend/src/b3_backend/app.py#L89-L93)
- [app.py:96-226](file://b3-qoder-backend/src/b3_backend/app.py#L96-L226)

**Section sources**
- [app.py:89-93](file://b3-qoder-backend/src/b3_backend/app.py#L89-L93)
- [app.py:96-226](file://b3-qoder-backend/src/b3_backend/app.py#L96-L226)

### Dependency Injection Setup and Composition Root Pattern
Instead of using FastAPI's dependency injection container for global services, the application uses an explicit composition root in `app.run`. Services are instantiated in a deterministic order and passed into higher-level components.

Composition responsibilities:
- Shared `httpx.AsyncClient` is created once and reused by admin, forward, business, and token services.
- `TokenManager` receives secrets provider, settings, and database sessions.
- `MappingRepo`, `CursorRepo`, `OutboxRepo`, `DedupRepo`, and `LedgerRepo` share the same session maker.
- `TurnService` coordinates admin client, forward client, mapping, dedup, cursors, settings, optional business client, outbox, and usage recorder.
- `VoiceCallService` integrates with admin and forward clients for voice call handling.
- `TelecomAdapter` depends on settings, turn service, dedup repository, and voice service.
- `UsageReconciler` coordinates admin client, ledger, mapping, dedup, and settings for hourly reconciliation.
- `IdentityLifecycle` provides remote-first identity operations with local state synchronization.
- Admin router is included with a global `Depends(require_bearer)` dependency.

```mermaid
classDiagram
class TokenManager {
+http_client
+secrets_provider
+settings
+sessions
}
class MappingRepo {
+sessions
}
class CursorRepo {
+sessions
}
class OutboxRepo {
+sessions
}
class DedupRepo {
+sessions
+stale_seconds
}
class LedgerRepo {
+sessions
}
class TurnService {
+admin_client
+forward_client
+mapping_repo
+dedup_repo
+cursors_repo
+settings
+business_client
+outbox_repo
+usage_recorder
}
class VoiceCallService {
+admin_client
+forward_client
+settings
+identity_sat
}
class TelecomAdapter {
+settings
+turn_service
+dedup_repo
+voice_service
}
class UsageReconciler {
+admin_client
+ledger_repo
+mapping_repo
+dedup_repo
+settings
+catchup_hours
}
class IdentityLifecycle {
+admin_client
+mapping_repo
+token_manager
}
TokenManager --> Settings : "uses"
TokenManager --> SecretsProvider : "reads secrets"
MappingRepo --> Sessions : "uses"
CursorRepo --> Sessions : "uses"
OutboxRepo --> Sessions : "uses"
DedupRepo --> Sessions : "uses"
LedgerRepo --> Sessions : "uses"
TurnService --> TokenManager : "uses"
TurnService --> MappingRepo : "uses"
TurnService --> DedupRepo : "uses"
TurnService --> CursorRepo : "uses"
TurnService --> OutboxRepo : "uses"
VoiceCallService --> TokenManager : "uses"
TelecomAdapter --> TurnService : "uses"
TelecomAdapter --> DedupRepo : "uses"
TelecomAdapter --> VoiceCallService : "uses"
UsageReconciler --> AdminClient : "uses"
UsageReconciler --> LedgerRepo : "uses"
UsageReconciler --> MappingRepo : "uses"
UsageReconciler --> DedupRepo : "uses"
IdentityLifecycle --> AdminClient : "uses"
IdentityLifecycle --> MappingRepo : "uses"
IdentityLifecycle --> TokenManager : "uses"
```

**Diagram sources**
- [app.py:117-175](file://b3-qoder-backend/src/b3_backend/app.py#L117-L175)

**Section sources**
- [app.py:117-175](file://b3-qoder-backend/src/b3_backend/app.py#L117-L175)

### Configuration Management Through Settings Class
The `Settings` class is a Pydantic `BaseSettings` model that loads values from environment variables and an optional `.env` file. It includes strict validators for required and sensitive fields.

Configuration highlights:
- Environment selection and log level.
- Database URL and secrets backend selector.
- AgentDuet credentials and connector configuration.
- Qoder API URLs, template settings, and token TTL parameters.
- Admin API token with minimum length validation.
- HTTP host/port and MCP mount path.
- MCP workspace token and identity token mapping.
- Business API base URL and token.
- Session silence window, dedup staleness, and forward turn timeout.
- Usage reconciliation enabled flag and catchup hours configuration.

Validation rules include:
- Connector UUID must be non-empty.
- Admin API token must be present and at least 16 characters.
- SAT TTL must be between 1 and 43200 seconds.
- Usage reconcile catchup hours must be between 1 and 744 hours.

The cached `get_settings()` function ensures settings are constructed once per process.

```mermaid
flowchart TD
GetSettings["get_settings()"] --> CacheCheck{"Cached?"}
CacheCheck --> |Yes| ReturnCached["Return cached Settings"]
CacheCheck --> |No| LoadEnv[".env and environment variables"]
LoadEnv --> ValidateFields["Validate required and constrained fields"]
ValidateFields --> BuildSettings["Build Settings instance"]
BuildSettings --> CacheStore["Cache Settings"]
CacheStore --> ReturnSettings["Return Settings"]
```

**Diagram sources**
- [config.py:8-84](file://b3-qoder-backend/src/b3_backend/config.py#L8-L84)
- [config.py:87-90](file://b3-qoder-backend/src/b3_backend/config.py#L87-L90)

**Section sources**
- [config.py:8-84](file://b3-qoder-backend/src/b3_backend/config.py#L8-L84)
- [config.py:87-90](file://b3-qoder-backend/src/b3_backend/config.py#L87-L90)

### Environment Variable Handling and Secret Management Integration
Secrets are accessed through a `SecretsProvider` protocol implemented by `EnvSecretsProvider`. This abstraction allows swapping secret backends while keeping service code decoupled.

Behavior:
- Overrides take precedence over process environment variables.
- Missing or empty values raise `SecretNotFoundError`.
- Settings may pass resolved secret values as overrides when constructing services like `TokenManager`.

```mermaid
classDiagram
class SecretNotFoundError {
+name
}
class SecretsProvider {
<<Protocol>>
+get(name) str
}
class EnvSecretsProvider {
-overrides dict
+get(name) str
}
SecretsProvider <|.. EnvSecretsProvider
EnvSecretsProvider --> SecretNotFoundError : "raises"
```

**Diagram sources**
- [secrets/base.py:4-11](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L11)
- [secrets/env.py:6-19](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L19)

**Section sources**
- [secrets/base.py:1-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L1-L12)
- [secrets/env.py:1-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L1-L20)
- [app.py:110-118](file://b3-qoder-backend/src/b3_backend/app.py#L110-L118)

### Signal Handling for Graceful Shutdown
The bootstrap installs signal handlers for `SIGINT` and `SIGTERM` that set an `asyncio.Event`. A dedicated watcher task waits for this event, marks all HTTP servers for exit, and triggers telecom shutdown. After the task group completes, signal handlers are removed and the database engine is disposed.

Shutdown characteristics:
- One coordinated shutdown path owned by the bootstrap.
- HTTP intake is stopped before disconnecting external links.
- In-flight handler tasks are allowed to finish.
- Resources are cleaned up in a predictable order.
- Usage reconciler respects the stop event for graceful termination.

```mermaid
flowchart TD
Start(["Process starts"]) --> InstallSignals["Install SIGINT/SIGTERM handlers"]
InstallSignals --> RunTasks["Run TaskGroup"]
RunTasks --> SignalReceived{"Signal received?"}
SignalReceived --> |No| Continue["Continue running"]
SignalReceived --> |Yes| SetStopEvent["Set stop event"]
SetStopEvent --> WatcherWakes["Shutdown watcher wakes"]
WatcherWakes --> MarkExit["Mark HTTP servers should_exit"]
MarkExit --> ShutdownTelecom["Call telecom.shutdown()"]
ShutdownTelecom --> RemoveHandlers["Remove signal handlers"]
RemoveHandlers --> DisposeResources["Dispose engine and exit"]
```

**Diagram sources**
- [app.py:105-108](file://b3-qoder-backend/src/b3_backend/app.py#L105-L108)
- [app.py:209-215](file://b3-qoder-backend/src/b3_backend/app.py#L209-L215)
- [app.py:216-226](file://b3-qoder-backend/src/b3_backend/app.py#L216-L226)

**Section sources**
- [app.py:105-108](file://b3-qoder-backend/src/b3_backend/app.py#L105-L108)
- [app.py:209-226](file://b3-qoder-backend/src/b3_backend/app.py#L209-L226)

### Task Group Management for Concurrent Operations
The bootstrap uses `asyncio.TaskGroup` to run multiple concurrent tasks:
- HTTP server serving requests.
- Telecom adapter managing external channel connections.
- Shutdown watcher coordinating graceful termination.
- Usage reconciler running hourly reconciliation when enabled.

This design ensures that:
- Long-running background work (telecom, reconciliation) does not block HTTP startup.
- Shutdown is triggered centrally.
- All tasks are tracked and awaited within a single scope.
- Background tasks respect the stop event for clean termination.

```mermaid
flowchart TD
Start(["TaskGroup entered"]) --> CreateHTTP["Create HTTP task"]
CreateHTTP --> CreateTelecom["Create Telecom task"]
CreateTelecom --> CreateWatcher["Create Shutdown watcher task"]
CreateWatcher --> CheckReconciler{"Usage reconcile enabled?"}
CheckReconciler --> |Yes| CreateReconciler["Create Usage reconciler task"]
CheckReconciler --> |No| AwaitAll["Await all tasks"]
CreateReconciler --> AwaitAll
AwaitAll --> ExitScope["Exit TaskGroup scope"]
```

**Diagram sources**
- [app.py:216-223](file://b3-qoder-backend/src/b3_backend/app.py#L216-L223)

**Section sources**
- [app.py:216-223](file://b3-qoder-backend/src/b3_backend/app.py#L216-L223)

### Health Check Endpoint Implementation
The application now provides three distinct health-related endpoints with different purposes:

**Liveness Check (`/healthz`)**:
- Returns a simple JSON object indicating the process is alive.
- No authentication required.
- Suitable for basic liveness probes.
- Does not validate downstream dependencies.

**Readiness Check (`/readyz`)**:
- Performs dependency validation through a configurable ready_check function.
- Returns 503 status with `{"status": "not_ready"}` when dependencies are unavailable.
- Returns 200 status with `{"status": "ready"}` when all dependencies are healthy.
- Useful for Kubernetes readiness gates and load balancer health checks.

**Prometheus Metrics (`/metrics`)**:
- Exposes application metrics in Prometheus format.
- Uses a dedicated registry to avoid cross-talk with other applications.
- Includes HTTP request metrics, turn metrics, voice call metrics, and usage reconciliation metrics.

```mermaid
sequenceDiagram
participant Client as "Health Checker"
participant FastAPI as "FastAPI Router"
participant Healthz as "healthz handler"
participant Readyz as "readyz handler"
participant Metrics as "metrics handler"
Client->>FastAPI : GET /healthz
FastAPI->>Healthz : Invoke handler
Healthz-->>FastAPI : {"status" : "ok"}
FastAPI-->>Client : 200 OK
Client->>FastAPI : GET /readyz
FastAPI->>Readyz : Invoke handler
Readyz->>Readyz : Check dependencies
Readyz-->>FastAPI : {"status" : "ready"}
FastAPI-->>Client : 200 OK
Client->>FastAPI : GET /metrics
FastAPI->>Metrics : Invoke handler
Metrics-->>FastAPI : Prometheus metrics
FastAPI-->>Client : 200 OK
```

**Diagram sources**
- [app.py:68-82](file://b3-qoder-backend/src/b3_backend/app.py#L68-L82)
- [test_app_health.py:8-12](file://b3-qoder-backend/tests/unit/test_app_health.py#L8-L12)

**Section sources**
- [app.py:68-82](file://b3-qoder-backend/src/b3_backend/app.py#L68-L82)
- [test_app_health.py:1-13](file://b3-qoder-backend/tests/unit/test_app_health.py#L1-L13)

### Prometheus Metrics Integration
The application integrates Prometheus metrics through a dedicated `CollectorRegistry` that keeps metrics isolated from other applications and tests.

Metrics categories:
- **HTTP Request Metrics**: Tracks total requests by method, route template, and status code.
- **HTTP Latency Metrics**: Measures request duration by method and route template.
- **Turn Metrics**: Counts WhatsApp turns by outcome (success/timeout/error).
- **Turn Latency Metrics**: Measures inbound message to agent reply latency.
- **Voice Call Metrics**: Counts TELCO voice calls by outcome (completed/error).
- **Usage Reconciliation Metrics**: Tracks reconciliation runs by outcome and mismatch counts.

The `/metrics` endpoint serves the latest Prometheus format output from the dedicated registry, making it compatible with standard Prometheus scraping configurations.

```mermaid
flowchart TD
App["Application Code"] --> MetricsRegistry["Prometheus Registry"]
MetricsRegistry --> HTTPRequests["HTTP Requests Counter"]
MetricsRegistry --> HTTPLatency["HTTP Latency Histogram"]
MetricsRegistry --> Turns["Turns Counter"]
MetricsRegistry --> TurnLatency["Turn Latency Histogram"]
MetricsRegistry --> VoiceCalls["Voice Calls Counter"]
MetricsRegistry --> ReconcileRuns["Reconcile Runs Counter"]
MetricsRegistry --> ReconcileMismatches["Reconcile Mismatches Counter"]
MetricsRegistry --> MetricsEndpoint["/metrics Endpoint"]
```

**Diagram sources**
- [metrics.py:9-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L9-L50)
- [app.py:80-82](file://b3-qoder-backend/src/b3_backend/app.py#L80-L82)

**Section sources**
- [metrics.py:1-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L1-L50)
- [app.py:80-82](file://b3-qoder-backend/src/b3_backend/app.py#L80-L82)

### Usage Reconciliation Component
The Usage Reconciler implements hourly windowed reconciliation against the Forward usage API with comprehensive crash safety and catchup capabilities.

Key features:
- **Hourly Windows**: Operates on Asia/Shanghai timezone whole-hour windows.
- **Crash Safety**: Uses deduplication leases per hour with automatic retry on failure.
- **Catchup Mode**: Can replay missed hours after downtime, oldest first.
- **Credit Validation**: Compares ledger totals with API responses with configurable tolerance.
- **Template Usage**: Optionally tracks template usage when environment and model are configured.
- **Session Snapshots**: Provides cumulative session usage cross-check data.

Operational behavior:
- Ticks at minute 10 of each hour (Shanghai time), safely past the aggregation completion at minute 05.
- Maintains a last report cache for monitoring and debugging.
- Increments Prometheus metrics for successful and failed reconciliation runs.
- Logs detailed mismatch information for identities where credits don't match.

```mermaid
flowchart TD
Start(["Usage Reconciler Start"]) --> TickSchedule["Schedule tick at minute 10"]
TickSchedule --> GetWindow["Calculate hour window (Asia/Shanghai)"]
GetWindow --> ClaimLease["Claim dedup lease for hour"]
ClaimLease --> CompareUsage["Compare ledger vs API usage"]
CompareUsage --> CheckMatch{"Credits match?"}
CheckMatch --> |Yes| MarkDone["Mark hour as done"]
CheckMatch --> |No| LogMismatch["Log mismatch and increment counter"]
LogMismatch --> MarkDone
MarkDone --> NextHour["Move to next hour (catchup mode)"]
NextHour --> ScheduleNext["Schedule next tick"]
ScheduleNext --> Wait["Wait until next tick"]
```

**Diagram sources**
- [reconcile.py:51-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L51-L171)

**Section sources**
- [reconcile.py:1-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L1-L171)

### Identity Lifecycle Component
The Identity Lifecycle component provides remote-first identity operations that ensure consistency between the Admin API and local state.

Core principles:
- **Remote-First**: Every operation calls the Admin API BEFORE touching local state.
- **Consistency**: Local state is updated only after successful remote operations.
- **Token Invalidation**: Cached Identity SAT tokens are always invalidated after changes.
- **Graceful Degradation**: Remote failures never leave local store out of sync.

Supported operations:
- **Disable/Enable**: Toggles identity status and mirrors to local mapping.
- **Clear**: Archives local sessions while preserving identity history.
- **Delete**: Soft deletes identity mapping while preserving history for re-creation.
- **Config Upsert**: Manages identity-specific configuration overrides without local mirror.

Error handling ensures that if a remote operation fails, no local state changes are made, preventing inconsistent states between the remote system and local database.

```mermaid
flowchart TD
Operation["Identity Operation"] --> CallAdmin["Call Admin API First"]
CallAdmin --> Success{"Remote operation successful?"}
Success --> |Yes| UpdateLocal["Update local state"]
Success --> |No| Fail["Return error without local changes"]
UpdateLocal --> InvalidateToken["Invalidate cached SAT token"]
InvalidateToken --> Complete["Operation complete"]
Fail --> Complete
```

**Diagram sources**
- [lifecycle.py:25-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L25-L74)

**Section sources**
- [lifecycle.py:1-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L1-L74)

## Dependency Analysis
The bootstrap creates a tightly coupled but intentionally centralized dependency graph. External integrations are represented through clients and adapters, while internal state is shared through repositories and services. New components add usage reconciliation and identity lifecycle management.

```mermaid
graph TB
Settings["Settings"] --> TokenManager["TokenManager"]
Settings --> TurnService["TurnService"]
Settings --> TelecomAdapter["TelecomAdapter"]
Settings --> UsageReconciler["UsageReconciler"]
Secrets["EnvSecretsProvider"] --> TokenManager
DBEngine["Database Engine"] --> Repos["Repositories"]
Repos --> MappingRepo["MappingRepo"]
Repos --> DedupRepo["DedupRepo"]
Repos --> CursorRepo["CursorRepo"]
Repos --> OutboxRepo["OutboxRepo"]
Repos --> LedgerRepo["LedgerRepo"]
HTTP["HTTP Server"] --> AdminRouter["Admin Router"]
AdminRouter --> AuthGuard["require_bearer"]
TurnService --> AdminClient["AdminClient"]
TurnService --> ForwardClient["ForwardClient"]
TelecomAdapter --> TurnService
UsageReconciler --> AdminClient
UsageReconciler --> LedgerRepo
UsageReconciler --> MappingRepo
UsageReconciler --> DedupRepo
IdentityLifecycle --> AdminClient
IdentityLifecycle --> MappingRepo
IdentityLifecycle --> TokenManager
```

**Diagram sources**
- [app.py:96-175](file://b3-qoder-backend/src/b3_backend/app.py#L96-L175)
- [auth.py:19-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L25)

**Section sources**
- [app.py:96-175](file://b3-qoder-backend/src/b3_backend/app.py#L96-L175)
- [auth.py:19-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L25)

## Performance Considerations
- Use a shared `httpx.AsyncClient` to avoid creating many connection pools.
- Keep settings construction cached to avoid repeated parsing overhead.
- Avoid heavy work in the FastAPI lifespan; prefer lazy initialization where safe.
- Monitor task group completion to detect hung background tasks.
- Tune TCP keepalive, timeouts, and retry policies for external API calls.
- Use health endpoints for lightweight readiness checks rather than deep dependency probing unless necessary.
- Leverage Prometheus metrics for performance monitoring and capacity planning.
- Configure usage reconciliation catchup hours appropriately based on expected downtime scenarios.
- Use dedicated Prometheus registry to avoid metric cross-talk between applications.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common bootstrap and configuration issues:

| Symptom | Likely Cause | Diagnostic Step | Resolution |
|---|---|---|---|
| Application fails to start due to missing configuration | Required environment variables not set | Inspect `Settings` validation errors | Provide required variables or `.env` file |
| Admin endpoints return unauthorized | Missing or invalid Bearer token | Check `ADMIN_API_TOKEN` and request header | Configure strong token and send correct authorization header |
| MCP endpoints not reachable | MCP not configured or session manager not running | Verify business API settings and MCP mount path | Enable business API and ensure session manager lifespan |
| Shutdown hangs | Background task not responding | Inspect telecom adapter and external connections | Ensure graceful disconnect and proper error handling |
| Secrets not found | Missing override or environment value | Check `EnvSecretsProvider.get` behavior | Add secret to environment or overrides |
| Readiness checks fail | Database or dependencies unavailable | Check `/readyz` endpoint response | Investigate dependency health and connectivity |
| Metrics endpoint not working | Prometheus registry issues | Verify `/metrics` endpoint accessibility | Check Prometheus client installation and registry configuration |
| Usage reconciliation not running | Feature disabled or configuration error | Check `usage_reconcile_enabled` setting | Enable feature and verify configuration parameters |
| Identity operations inconsistent | Remote API failures during operations | Review identity lifecycle logs | Ensure network connectivity and retry mechanisms |

**Section sources**
- [config.py:58-84](file://b3-qoder-backend/src/b3_backend/config.py#L58-L84)
- [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)
- [secrets/env.py:16-19](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L16-L19)
- [app.py:209-226](file://b3-qoder-backend/src/b3_backend/app.py#L209-L226)
- [reconcile.py:151-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L151-L171)
- [lifecycle.py:33-59](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L33-L59)

## Conclusion
The application bootstrap combines a clear composition root, explicit service wiring, robust configuration validation, and controlled lifecycle management. By owning signal handling, task groups, and resource disposal, the system provides predictable startup and shutdown behavior. The separation between FastAPI routing, MCP mounting, and background telecom operations makes the architecture easier to extend, test, and operate.

New enhancements include comprehensive health checking with separate liveness and readiness endpoints, Prometheus metrics integration for operational visibility, hourly usage reconciliation for billing accuracy, and remote-first identity lifecycle management for consistency. These additions provide better operational insights, automated billing reconciliation, and robust identity state management.

For new features, follow the established patterns:
- Add configuration fields to `Settings` with appropriate validators.
- Introduce secrets through the `SecretsProvider` interface.
- Instantiate services in `app.run` and pass them explicitly.
- Register routers or mount sub-applications through `build_app`.
- Keep health checks lightweight and focused on immediate readiness.
- Add Prometheus metrics for new operational concerns.
- Implement crash-safe background tasks with proper deduplication.
- Follow remote-first patterns for external state synchronization.

[No sources needed since this section summarizes without analyzing specific files]
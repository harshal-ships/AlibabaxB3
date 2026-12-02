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
This document explains the application bootstrap and configuration system for the B3Networks Qoder integration backend. It focuses on:

- FastAPI application lifecycle management through a custom lifespan and mounted MCP sub-application.
- Server initialization using a controlled Uvicorn server instance that avoids installing its own signal handlers.
- Dependency injection setup via explicit composition root wiring in `app.run`.
- Configuration management through a Pydantic-based `Settings` class, environment variable loading, and secret handling.
- Signal handling for graceful shutdown, concurrent task group management, and health check endpoint behavior.
- Practical examples of startup flow, configuration validation, and service registration patterns.

The goal is to make the bootstrap process understandable for both developers integrating new services and operators deploying or troubleshooting the application.

## Project Structure
The bootstrap and configuration logic lives primarily under `src/b3_backend`:

- `app.py` defines the composition root, FastAPI app factory, health endpoint, server wrapper, and runtime orchestration.
- `config.py` defines typed settings with validators and a cached loader.
- `secrets/base.py` and `secrets/env.py` define a secrets provider protocol and an environment-backed implementation.
- `http_api/auth.py` provides bearer authentication used by admin routes and mounted sub-applications.
- `__main__.py` is the console entrypoint that starts the asynchronous runtime and calls the bootstrap function.
- `tests/unit/test_app_health.py` validates the public health endpoint behavior.

```mermaid
graph TB
Entry["Console Entrypoint<br/>__main__.py"] --> Bootstrap["Bootstrap Runtime<br/>app.run()"]
Bootstrap --> SettingsLoader["Settings Loader<br/>get_settings()"]
Bootstrap --> AppFactory["App Factory<br/>build_app()"]
Bootstrap --> Services["Services & Repositories<br/>AdminClient, ForwardClient,<br/>TurnService, TelecomAdapter"]
Bootstrap --> SecretProvider["Secrets Provider<br/>EnvSecretsProvider"]
AppFactory --> HealthEndpoint["Health Endpoint<br/>/healthz"]
AppFactory --> MCPServer["MCP Sub-Application<br/>Optional Mount"]
Services --> AuthGuard["Admin Auth Guard<br/>require_bearer"]
```

**Diagram sources**
- [__main__.py:8-12](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L12)
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [config.py:74-77](file://b3-qoder-backend/src/b3_backend/config.py#L74-L77)
- [auth.py:19-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L25)

**Section sources**
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)
- [config.py:1-77](file://b3-qoder-backend/src/b3_backend/config.py#L1-L77)
- [secrets/base.py:1-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L1-L12)
- [secrets/env.py:1-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L1-L20)
- [__main__.py:1-16](file://b3-qoder-backend/src/b3_backend/__main__.py#L1-L16)
- [auth.py:1-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L1-L42)
- [test_app_health.py:1-13](file://b3-qoder-backend/tests/unit/test_app_health.py#L1-L13)

## Core Components
The bootstrap system is built around a small set of core components:

| Component | Responsibility | Key Behavior |
|---|---|---|
| Console Entrypoint | Starts the application process | Runs the async bootstrap function and handles top-level keyboard interrupts |
| Bootstrap Runtime | Owns lifecycle, signals, tasks, and resources | Creates services, mounts HTTP server, manages shutdown |
| App Factory | Builds the FastAPI application | Registers health endpoint, optional MCP mount, and lifespan |
| Settings | Loads and validates configuration | Reads from environment and `.env`, enforces constraints |
| Secrets Provider | Supplies secrets to services | Supports overrides and environment variables |
| Admin Auth Guard | Protects admin endpoints | Validates Bearer token using constant-time comparison |
| Health Endpoint | Exposes readiness/liveness probe | Returns a simple success response without authentication |

These components are wired together explicitly rather than relying on framework-driven dependency injection containers. The composition root centralizes instantiation order and resource ownership.

**Section sources**
- [__main__.py:8-12](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L12)
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [config.py:8-71](file://b3-qoder-backend/src/b3_backend/config.py#L8-L71)
- [secrets/env.py:6-19](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L19)
- [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)
- [test_app_health.py:8-12](file://b3-qoder-backend/tests/unit/test_app_health.py#L8-L12)

## Architecture Overview
The application follows a composition-root pattern: one process owns one event loop, one task group, and one shutdown path. The bootstrap function constructs shared clients, repositories, and services, then starts the HTTP server and telecom adapter concurrently while watching for shutdown signals.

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
participant Shutdown as "Shutdown Watcher"
CLI->>Main : Start process
Main->>Run : asyncio.run(run())
Run->>Settings : get_settings()
Run->>Engine : build_engine(settings)
Run->>Services : construct clients, repos, turn service
Run->>HTTP : start uvicorn server
Run->>Telecom : start session manager
Run->>Shutdown : watch SIGINT/SIGTERM
Shutdown-->>HTTP : mark should_exit
Shutdown-->>Telecom : shutdown()
Run->>Engine : dispose engine
```

**Diagram sources**
- [__main__.py:8-12](file://b3-qoder-backend/src/b3_backend/__main__.py#L8-L12)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [config.py:74-77](file://b3-qoder-backend/src/b3_backend/config.py#L74-L77)

## Detailed Component Analysis

### FastAPI Application Lifecycle Management
The FastAPI application is created through `build_app`, which registers a lifespan context manager. The lifespan ensures that if an MCP sub-application is provided, its session manager runs for the lifetime of the main application. Because Starlette’s `mount` does not invoke the mounted app’s lifespan, the session manager is explicitly started inside the parent lifespan.

Key behaviors:
- A minimal FastAPI app is created with title and version metadata.
- A `/healthz` endpoint returns a static success response.
- An optional MCP ASGI app can be mounted at a configurable path.
- The lifespan wraps the MCP session manager so it is active only while the main app is running.

```mermaid
flowchart TD
Start(["build_app called"]) --> CreateApp["Create FastAPI instance"]
CreateApp --> RegisterHealth["Register /healthz endpoint"]
RegisterHealth --> CheckMCP{"MCP app provided?"}
CheckMCP --> |Yes| MountMCP["Mount MCP sub-application"]
CheckMCP --> |No| SkipMCP["Skip MCP mount"]
MountMCP --> ReturnApp["Return FastAPI app"]
SkipMCP --> ReturnApp
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)

**Section sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [test_app_health.py:8-12](file://b3-qoder-backend/tests/unit/test_app_health.py#L8-L12)

### Server Initialization Process
The bootstrap uses a custom `_Server` subclass of `uvicorn.Server` to prevent Uvicorn from installing its own signal handlers. This allows `app.run` to own signal handling and control shutdown ordering.

Initialization steps:
- Build database engine and session maker.
- Initialize deduplication repository and clear stale processing leases.
- Create shared HTTP client and compose services.
- Optionally build and mount MCP application.
- Construct TurnService and TelecomAdapter.
- Start HTTP server and telecom adapter concurrently.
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
BuildMCP --> StartTasks["Start TaskGroup"]
SkipMCP --> StartTasks
StartTasks --> ServeHTTP["Serve HTTP"]
StartTasks --> RunTelecom["Run Telecom Adapter"]
StartTasks --> WatchShutdown["Watch Shutdown Signals"]
WatchShutdown --> StopServers["Mark servers should_exit"]
StopServers --> ShutdownTelecom["Call telecom.shutdown()"]
ShutdownTelecom --> DisposeDB["Dispose database engine"]
```

**Diagram sources**
- [app.py:65-69](file://b3-qoder-backend/src/b3_backend/app.py#L65-L69)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)

**Section sources**
- [app.py:65-69](file://b3-qoder-backend/src/b3_backend/app.py#L65-L69)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)

### Dependency Injection Setup and Composition Root Pattern
Instead of using FastAPI’s dependency injection container for global services, the application uses an explicit composition root in `app.run`. Services are instantiated in a deterministic order and passed into higher-level components.

Composition responsibilities:
- Shared `httpx.AsyncClient` is created once and reused by admin, forward, business, and token services.
- `TokenManager` receives secrets provider, settings, and database sessions.
- `MappingRepo`, `CursorRepo`, `OutboxRepo`, and `DedupRepo` share the same session maker.
- `TurnService` coordinates admin client, forward client, mapping, dedup, cursors, settings, optional business client, and outbox.
- `TelecomAdapter` depends on settings, turn service, and dedup repository.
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
class TurnService {
+admin_client
+forward_client
+mapping_repo
+dedup_repo
+cursors_repo
+settings
+business_client
+outbox_repo
}
class TelecomAdapter {
+settings
+turn_service
+dedup_repo
}
TokenManager --> Settings : "uses"
TokenManager --> SecretsProvider : "reads secrets"
MappingRepo --> Sessions : "uses"
CursorRepo --> Sessions : "uses"
OutboxRepo --> Sessions : "uses"
DedupRepo --> Sessions : "uses"
TurnService --> TokenManager : "uses"
TurnService --> MappingRepo : "uses"
TurnService --> DedupRepo : "uses"
TurnService --> CursorRepo : "uses"
TurnService --> OutboxRepo : "uses"
TelecomAdapter --> TurnService : "uses"
TelecomAdapter --> DedupRepo : "uses"
```

**Diagram sources**
- [app.py:85-136](file://b3-qoder-backend/src/b3_backend/app.py#L85-L136)

**Section sources**
- [app.py:85-136](file://b3-qoder-backend/src/b3_backend/app.py#L85-L136)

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

Validation rules include:
- Connector UUID must be non-empty.
- Admin API token must be present and at least 16 characters.
- SAT TTL must be between 1 and 43200 seconds.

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
- [config.py:8-71](file://b3-qoder-backend/src/b3_backend/config.py#L8-L71)
- [config.py:74-77](file://b3-qoder-backend/src/b3_backend/config.py#L74-L77)

**Section sources**
- [config.py:8-71](file://b3-qoder-backend/src/b3_backend/config.py#L8-L71)
- [config.py:74-77](file://b3-qoder-backend/src/b3_backend/config.py#L74-L77)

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
- [app.py:85-93](file://b3-qoder-backend/src/b3_backend/app.py#L85-L93)

### Signal Handling for Graceful Shutdown
The bootstrap installs signal handlers for `SIGINT` and `SIGTERM` that set an `asyncio.Event`. A dedicated watcher task waits for this event, marks all HTTP servers for exit, and triggers telecom shutdown. After the task group completes, signal handlers are removed and the database engine is disposed.

Shutdown characteristics:
- One coordinated shutdown path owned by the bootstrap.
- HTTP intake is stopped before disconnecting external links.
- In-flight handler tasks are allowed to finish.
- Resources are cleaned up in a predictable order.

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
- [app.py:80-83](file://b3-qoder-backend/src/b3_backend/app.py#L80-L83)
- [app.py:159-164](file://b3-qoder-backend/src/b3_backend/app.py#L159-L164)
- [app.py:166-175](file://b3-qoder-backend/src/b3_backend/app.py#L166-L175)

**Section sources**
- [app.py:80-83](file://b3-qoder-backend/src/b3_backend/app.py#L80-L83)
- [app.py:159-175](file://b3-qoder-backend/src/b3_backend/app.py#L159-L175)

### Task Group Management for Concurrent Operations
The bootstrap uses `asyncio.TaskGroup` to run three concurrent tasks:
- HTTP server serving requests.
- Telecom adapter managing external channel connections.
- Shutdown watcher coordinating graceful termination.

This design ensures that:
- Long-running background work (telecom) does not block HTTP startup.
- Shutdown is triggered centrally.
- All tasks are tracked and awaited within a single scope.

```mermaid
flowchart TD
Start(["TaskGroup entered"]) --> CreateHTTP["Create HTTP task"]
CreateHTTP --> CreateTelecom["Create Telecom task"]
CreateTelecom --> CreateWatcher["Create Shutdown watcher task"]
CreateWatcher --> AwaitAll["Await all tasks"]
AwaitAll --> ExitScope["Exit TaskGroup scope"]
```

**Diagram sources**
- [app.py:166-171](file://b3-qoder-backend/src/b3_backend/app.py#L166-L171)

**Section sources**
- [app.py:166-171](file://b3-qoder-backend/src/b3_backend/app.py#L166-L171)

### Health Check Endpoint Implementation
The `/healthz` endpoint is registered directly on the FastAPI app and does not require authentication. It returns a simple JSON object indicating operational status. Tests verify that the endpoint responds with a 200 status and expected body.

Operational notes:
- Suitable for liveness probes.
- Does not validate downstream dependencies such as database or external APIs.
- Useful for quick readiness checks during deployment automation.

```mermaid
sequenceDiagram
participant Client as "Health Checker"
participant FastAPI as "FastAPI Router"
participant Healthz as "healthz handler"
Client->>FastAPI : GET /healthz
FastAPI->>Healthz : Invoke handler
Healthz-->>FastAPI : {"status" : "ok"}
FastAPI-->>Client : 200 OK
```

**Diagram sources**
- [app.py:56-58](file://b3-qoder-backend/src/b3_backend/app.py#L56-L58)
- [test_app_health.py:8-12](file://b3-qoder-backend/tests/unit/test_app_health.py#L8-L12)

**Section sources**
- [app.py:56-58](file://b3-qoder-backend/src/b3_backend/app.py#L56-L58)
- [test_app_health.py:1-13](file://b3-qoder-backend/tests/unit/test_app_health.py#L1-L13)

## Dependency Analysis
The bootstrap creates a tightly coupled but intentionally centralized dependency graph. External integrations are represented through clients and adapters, while internal state is shared through repositories and services.

```mermaid
graph TB
Settings["Settings"] --> TokenManager["TokenManager"]
Settings --> TurnService["TurnService"]
Settings --> TelecomAdapter["TelecomAdapter"]
Secrets["EnvSecretsProvider"] --> TokenManager
DBEngine["Database Engine"] --> Repos["Repositories"]
Repos --> MappingRepo["MappingRepo"]
Repos --> DedupRepo["DedupRepo"]
Repos --> CursorRepo["CursorRepo"]
Repos --> OutboxRepo["OutboxRepo"]
HTTP["HTTP Server"] --> AdminRouter["Admin Router"]
AdminRouter --> AuthGuard["require_bearer"]
TurnService --> AdminClient["AdminClient"]
TurnService --> ForwardClient["ForwardClient"]
TelecomAdapter --> TurnService
```

**Diagram sources**
- [app.py:72-136](file://b3-qoder-backend/src/b3_backend/app.py#L72-L136)
- [auth.py:19-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L25)

**Section sources**
- [app.py:72-136](file://b3-qoder-backend/src/b3_backend/app.py#L72-L136)
- [auth.py:19-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L25)

## Performance Considerations
- Use a shared `httpx.AsyncClient` to avoid creating many connection pools.
- Keep settings construction cached to avoid repeated parsing overhead.
- Avoid heavy work in the FastAPI lifespan; prefer lazy initialization where safe.
- Monitor task group completion to detect hung background tasks.
- Tune TCP keepalive, timeouts, and retry policies for external API calls.
- Use health endpoints for lightweight readiness checks rather than deep dependency probing unless necessary.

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

**Section sources**
- [config.py:52-71](file://b3-qoder-backend/src/b3_backend/config.py#L52-L71)
- [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)
- [secrets/env.py:16-19](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L16-L19)
- [app.py:159-175](file://b3-qoder-backend/src/b3_backend/app.py#L159-L175)

## Conclusion
The application bootstrap combines a clear composition root, explicit service wiring, robust configuration validation, and controlled lifecycle management. By owning signal handling, task groups, and resource disposal, the system provides predictable startup and shutdown behavior. The separation between FastAPI routing, MCP mounting, and background telecom operations makes the architecture easier to extend, test, and operate.

For new features, follow the established patterns:
- Add configuration fields to `Settings` with appropriate validators.
- Introduce secrets through the `SecretsProvider` interface.
- Instantiate services in `app.run` and pass them explicitly.
- Register routers or mount sub-applications through `build_app`.
- Keep health checks lightweight and focused on immediate readiness.

[No sources needed since this section summarizes without analyzing specific files]
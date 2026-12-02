# Observability Infrastructure

<cite>
**Referenced Files in This Document**
- [README.md](file://b3-qoder-backend/README.md)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [logging.py](file://b3-qoder-backend/src/b3_backend/obs/logging.py)
- [metrics.py](file://b3-qoder-backend/src/b3_backend/obs/metrics.py)
- [middleware.py](file://b3-qoder-backend/src/b3_backend/obs/middleware.py)
- [test_observability.py](file://b3-qoder-backend/tests/unit/test_observability.py)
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
This document describes the observability infrastructure for the B3Networks Qoder backend. The system provides structured JSON logging with request and business correlation, Prometheus metrics on a dedicated registry, and health/readiness probes. It is designed so that every HTTP request, WhatsApp turn, TELCO voice call, and usage reconciliation run can be traced through consistent context fields such as `request_id`, `external_id`, `session_id`, and `call_id`.

The observability layer is intentionally small and explicit:
- Logging is configured once at startup and applies to all Python loggers.
- Metrics are exposed via `/metrics` using a service-scoped Prometheus registry.
- HTTP requests are wrapped by middleware that injects correlation IDs and records latency and request counts.
- Health and readiness endpoints support liveness and dependency-aware readiness checks.

**Section sources**
- [README.md:19-20](file://b3-qoder-backend/README.md#L19-L20)
- [README.md:131-143](file://b3-qoder-backend/README.md#L131-L143)

## Project Structure
The observability code lives under `src/b3_backend/obs` and is wired into the application composition root.

```mermaid
graph TB
App["FastAPI app<br/>build_app()"] --> Middleware["ObservabilityMiddleware"]
App --> Healthz["GET /healthz"]
App --> Readyz["GET /readyz"]
App --> Metrics["GET /metrics"]
Middleware --> Structlog["structlog contextvars"]
Middleware --> Prometheus["Prometheus counters/histograms"]
App --> Settings["Settings (pydantic-settings)"]
App --> LoggingConfig["configure_logging()"]
```

**Diagram sources**
- [app.py:49-86](file://b3-qoder-backend/src/b3_backend/app.py#L49-L86)
- [middleware.py:19-49](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L19-L49)
- [logging.py:15-47](file://b3-qoder-backend/src/b3_backend/obs/logging.py#L15-L47)
- [config.py:8-90](file://b3-qoder-backend/src/b3_backend/config.py#L8-L90)

**Section sources**
- [app.py:49-86](file://b3-qoder-backend/src/b3_backend/app.py#L49-L86)
- [config.py:8-90](file://b3-qoder-backend/src/b3_backend/config.py#L8-L90)

## Core Components
The observability surface consists of three cooperating components:

| Component | Responsibility | Key Behavior |
|---|---|---|
| Logging configuration | Initialize structlog over stdlib logging | Routes all loggers through one formatter; supports JSON or console output; merges context variables into every log record. |
| HTTP middleware | Correlation and HTTP metrics | Generates or echoes `X-Request-ID`; binds `request_id`, `method`, `path`; records request count and latency per route template. |
| Metrics registry | Prometheus exposition | Dedicated `CollectorRegistry`; exposes HTTP, turn, voice, and usage reconciliation series. |

These components are mounted by the FastAPI application and used throughout the process.

**Section sources**
- [logging.py:1-47](file://b3-qoder-backend/src/b3_backend/obs/logging.py#L1-L47)
- [middleware.py:1-49](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L1-L49)
- [metrics.py:1-50](file://b3-qoder-backend/src/b3-qoder-backend/obs/metrics.py#L1-L50)

## Architecture Overview
At runtime, the application composes services and mounts the observability stack before serving HTTP traffic.

```mermaid
sequenceDiagram
participant Client as "Client"
participant FastAPI as "FastAPI"
participant MW as "ObservabilityMiddleware"
participant Handler as "Route Handler"
participant Log as "structlog"
participant Prom as "Prometheus Registry"
Client->>FastAPI : "HTTP request"
FastAPI->>MW : "ASGI scope"
MW->>Log : "Bind request_id, method, path"
MW->>Handler : "Invoke handler"
Handler-->>MW : "Response"
MW->>Prom : "Increment b3_http_requests_total"
MW->>Prom : "Observe b3_http_request_duration_seconds"
MW-->>Client : "Response with X-Request-ID"
```

**Diagram sources**
- [app.py:65-86](file://b3-qoder-backend/src/b3_backend/app.py#L65-L86)
- [middleware.py:23-49](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L23-L49)
- [metrics.py:11-22](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L11-L22)

## Detailed Component Analysis

### Logging Configuration
The logging component configures structlog once during startup. It:
- Merges context variables from `structlog.contextvars`.
- Adds log level and ISO timestamps.
- Wraps standard library log records so third-party libraries produce the same JSON shape.
- Configures a stdout handler with either JSON or console rendering based on settings.
- Clears uvicorn handlers but keeps propagation enabled so uvicorn logs still flow through the shared formatter.

```mermaid
flowchart TD
Start(["Startup"]) --> Configure["configure_logging(level, json)"]
Configure --> PreChain["Build pre-chain:<br/>contextvars + level + timestamp"]
PreChain --> StructlogConfig["structlog.configure(...)"]
StructlogConfig --> Renderer{"json?"}
Renderer --> |Yes| JSONRenderer["JSONRenderer"]
Renderer --> |No| ConsoleRenderer["ConsoleRenderer"]
JSONRenderer --> Formatter["ProcessorFormatter"]
ConsoleRenderer --> Formatter
Formatter --> Handler["StreamHandler(stdout)"]
Handler --> RootLogger["Root logger configured"]
```

**Diagram sources**
- [logging.py:15-47](file://b3-qoder-backend/src/b3_backend/obs/logging.py#L15-L47)

Key implementation details:
- Context variable merging ensures correlation fields added by middleware or downstream handlers appear in every log line.
- The renderer selection is controlled by the `json` flag, which is derived from `LOG_FORMAT`.
- Uvicorn loggers are explicitly cleared and set to propagate, avoiding duplicate or inconsistent formatting.

**Section sources**
- [logging.py:1-47](file://b3-qoder-backend/src/b3_backend/obs/logging.py#L1-L47)
- [config.py:11-13](file://b3-qoder-backend/src/b3_backend/config.py#L11-L13)
- [app.py:96-99](file://b3-qoder-backend/src/b3_backend/app.py#L96-L99)

### HTTP Observability Middleware
The middleware is an ASGI wrapper around the FastAPI application. Its responsibilities include:
- Request ID handling: reuse `X-Request-ID` if provided, otherwise generate a hex UUID.
- Context binding: bind `request_id`, `method`, and `path` into structlog context variables.
- Response header injection: echo `X-Request-ID` back to the caller.
- Low-cardinality metric labels: use the route template path when available, collapsing unmatched routes to `<unmatched>`.
- Latency measurement: observe request duration using high-resolution timing.

```mermaid
flowchart TD
Enter(["ASGI __call__"]) --> IsHTTP{"scope type == 'http'?"}
IsHTTP --> |No| PassThrough["Call next ASGI app"]
IsHTTP --> |Yes| ReadHeader["Read X-Request-ID or generate UUID"]
ReadHeader --> BindContext["Bind request_id, method, path"]
BindContext --> StartTimer["Start perf_counter"]
StartTimer --> InvokeApp["Invoke inner app"]
InvokeApp --> OnResponse["Capture status from response.start"]
OnResponse --> InjectHeader["Set X-Request-ID in response headers"]
InjectHeader --> RecordMetrics["Record counter + histogram"]
RecordMetrics --> Unbind["Unbind context vars"]
Unbind --> Exit(["Return"])
```

**Diagram sources**
- [middleware.py:23-49](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L23-L49)

Important behaviors:
- Non-HTTP scopes pass through without instrumentation.
- If no response is started before an exception, the default status label remains `500`.
- Route templates come from Starlette/FastAPI’s `route.path`; unmatched routes are labeled `<unmatched>` to avoid cardinality explosion.

**Section sources**
- [middleware.py:1-49](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L1-L49)

### Prometheus Metrics Registry
The metrics module defines a dedicated `CollectorRegistry` and registers several series:

| Metric | Type | Labels | Purpose |
|---|---|---|---|
| `b3_http_requests_total` | Counter | `method`, `path`, `status` | Counts HTTP requests by route template and status. |
| `b3_http_request_duration_seconds` | Histogram | `method`, `path` | Measures HTTP request latency. |
| `b3_turns_total` | Counter | `outcome` | Tracks WhatsApp turn outcomes. |
| `b3_turn_duration_seconds` | Histogram | None | Measures inbound message to agent reply latency. |
| `b3_voice_calls_total` | Counter | `outcome` | Tracks TELCO voice call outcomes. |
| `b3_usage_reconcile_runs_total` | Counter | `outcome` | Tracks hourly usage reconciliation runs. |
| `b3_usage_reconcile_mismatches_total` | Counter | None | Tracks identity credit mismatches between ledger and usage API. |

```mermaid
classDiagram
class MetricsModule {
+REGISTRY : CollectorRegistry
+HTTP_REQUESTS : Counter
+HTTP_LATENCY : Histogram
+TURNS : Counter
+TURN_LATENCY : Histogram
+VOICE_CALLS : Counter
+RECONCILE_RUNS : Counter
+RECONCILE_MISMATCHES : Counter
}
```

**Diagram sources**
- [metrics.py:7-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L7-L50)

Design notes:
- A dedicated registry isolates this service’s metrics from other collectors.
- Route-template labels keep HTTP metrics low-cardinality even when URL paths contain dynamic segments.
- Business-domain metrics (`turns`, `voice_calls`, `usage_reconcile_*`) complement HTTP-level observability.

**Section sources**
- [metrics.py:1-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L1-L50)

### Application Integration
The FastAPI application wires observability into the request pipeline and exposes probes:

- `ObservabilityMiddleware` is added globally.
- `/healthz` returns a simple liveness response.
- `/readyz` performs a dependency check when a `ready_check` callable is provided; in production it verifies database connectivity.
- `/metrics` returns the latest Prometheus exposition format from the dedicated registry.

```mermaid
sequenceDiagram
participant K8s as "Kubernetes / Liveness Probe"
participant Client as "Prometheus / Admin Client"
participant App as "FastAPI"
participant DB as "Database"
K8s->>App : "GET /healthz"
App-->>K8s : "200 {status : ok}"
Client->>App : "GET /metrics"
App-->>Client : "200 text/plain (Prometheus)"
Client->>App : "GET /readyz"
App->>DB : "SELECT 1"
DB-->>App : "OK"
App-->>Client : "200 {status : ready}"
```

**Diagram sources**
- [app.py:68-86](file://b3-qoder-backend/src/b3_backend/app.py#L68-L86)
- [app.py:177-183](file://b3-qoder-backend/src/b3_backend/app.py#L177-L183)

**Section sources**
- [app.py:49-86](file://b3-qoder-backend/src/b3_backend/app.py#L49-L86)
- [app.py:177-183](file://b3-qoder-backend/src/b3_backend/app.py#L177-L183)

### Configuration and Runtime Control
Observability behavior is controlled through settings:

| Setting | Default | Effect |
|---|---:|---|
| `log_level` | `INFO` | Controls the root logger level. |
| `log_format` | `json` | Selects JSON or console output. |
| `http_host` | `0.0.0.0` | Host bound by the HTTP server. |
| `http_port` | `8080` | Port bound by the HTTP server. |
| `mcp_mount_path` | `/mcp` | Mount path for the MCP sub-application. |

The application calls `configure_logging` early in startup and uses these values to determine whether logging should be JSON-formatted.

**Section sources**
- [config.py:8-16](file://b3-qoder-backend/src/b3_backend/config.py#L8-L16)
- [config.py:34-37](file://b3-qoder-backend/src/b3_backend/config.py#L34-L37)
- [app.py:96-99](file://b3-qoder-backend/src/b3_backend/app.py#L96-L99)

## Dependency Analysis
The observability components have clear, minimal dependencies:

```mermaid
graph LR
App["app.py"] --> Logging["obs/logging.py"]
App --> Middleware["obs/middleware.py"]
App --> MetricsEndpoint["GET /metrics"]
Middleware --> Metrics["obs/metrics.py"]
Logging --> Structlog["structlog"]
Metrics --> Prometheus["prometheus_client"]
```

**Diagram sources**
- [app.py:33-35](file://b3-qoder-backend/src/b3_backend/app.py#L33-L35)
- [middleware.py:16](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L16)
- [metrics.py:7](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L7)

Coupling characteristics:
- The middleware depends only on the metrics counters and structlog context variables.
- The logging configuration is independent of HTTP concerns and can be applied globally.
- The metrics registry is isolated and does not depend on application state beyond what is recorded at request time.

Potential risks:
- Global structlog configuration means any later reconfiguration can affect all loggers.
- Route-template labeling relies on Starlette/FastAPI populating `scope["route"]`; unmatched routes fall back to `<unmatched>`.

**Section sources**
- [middleware.py:1-49](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L1-L49)
- [logging.py:1-47](file://b3-qoder-backend/src/b3_backend/obs/logging.py#L1-L47)
- [metrics.py:1-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L1-L50)

## Performance Considerations
- **Low-cardinality labels**: HTTP metrics use route templates rather than raw URLs, reducing label cardinality.
- **Dedicated registry**: Using a custom `CollectorRegistry` avoids cross-talk with other collectors and makes test output deterministic.
- **Minimal overhead**: The middleware only measures wall-clock time and increments counters; it does not perform expensive serialization.
- **Structured logging**: JSON rendering is efficient for machine consumption, while console mode is intended for local development.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Missing or Incorrect `X-Request-ID`
Symptoms:
- No `X-Request-ID` header in responses.
- Logs lack `request_id`.

Checks:
- Confirm the middleware is mounted on the FastAPI app.
- Verify that the request reaches the ASGI pipeline.
- Ensure no custom middleware clears or overrides `X-Request-ID`.

Relevant behavior:
- The middleware generates a UUID if none is present.
- The middleware echoes the provided header back to the client.

**Section sources**
- [middleware.py:27-40](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L27-L40)
- [test_observability.py:17-23](file://b3-qoder-backend/tests/unit/test_observability.py#L17-L23)

### Context Variables Not Appearing in Logs
Symptoms:
- Logs do not include `request_id`, `method`, or `path`.
- Third-party logs do not share the same structure.

Checks:
- Confirm `configure_logging` is called before any logging occurs.
- Verify `LOG_FORMAT` and `log_level` are set correctly.
- Ensure uvicorn handlers are propagating through the root logger.

Relevant behavior:
- The logging configuration merges context variables and wraps stdlib loggers.
- Uvicorn loggers are cleared but kept propagating.

**Section sources**
- [logging.py:15-47](file://b3-qoder-backend/src/b3_backend/obs/logging.py#L15-L47)
- [app.py:96-99](file://b3-qoder-backend/src/b3_backend/app.py#L96-L99)

### `/readyz` Returns 503
Symptoms:
- `/readyz` returns `{"status": "not_ready"}`.
- Load balancer drains traffic.

Checks:
- Inspect the database connection string and credentials.
- Verify the database is reachable from the process.
- Review the readiness check implementation.

Relevant behavior:
- In production, `/readyz` executes a database query.
- Any exception during the readiness check results in a 503.

**Section sources**
- [app.py:73-78](file://b3-qoder-backend/src/b3_backend/app.py#L73-L78)
- [app.py:177-183](file://b3-qoder-backend/src/b3_backend/app.py#L177-L183)
- [test_observability.py:42-53](file://b3-qoder-backend/tests/unit/test_observability.py#L42-L53)

### Unexpected High Cardinality in HTTP Metrics
Symptoms:
- Too many distinct `path` labels in `b3_http_requests_total`.
- Prometheus scrape size grows unexpectedly.

Checks:
- Confirm that route templates are being used.
- Check for unmatched routes; they collapse to `<unmatched>`.
- Avoid adding custom high-cardinality labels outside the middleware.

Relevant behavior:
- The middleware uses `scope["route"].path` when available.
- Unmatched routes are labeled `<unmatched>`.

**Section sources**
- [middleware.py:45-48](file://b3-qoder-backend/src/b3_backend/obs/middleware.py#L45-L48)
- [test_observability.py:56-85](file://b3-qoder-backend/tests/unit/test_observability.py#L56-L85)

### Prometheus Output Missing Series
Symptoms:
- `/metrics` returns 200 but expected series are absent.
- Tests fail because series are not found.

Checks:
- Confirm the dedicated registry is used.
- Verify that the `/metrics` endpoint returns the latest registry output.
- Ensure no other collector registry is being scraped instead.

Relevant behavior:
- The `/metrics` endpoint returns `generate_latest(REGISTRY)`.
- All metrics are registered against the service-specific `REGISTRY`.

**Section sources**
- [app.py:80-82](file://b3-qoder-backend/src/b3_backend/app.py#L80-L82)
- [metrics.py:7-22](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L7-L22)

## Conclusion
The observability infrastructure provides a focused, production-ready foundation for monitoring and debugging the B3Networks Qoder backend. It combines structured logging with correlation context, low-cardinality HTTP metrics, and clear health/readiness signals. The design emphasizes simplicity, deterministic testing, and separation of concerns: logging configuration is global, HTTP instrumentation is centralized in middleware, and metrics are isolated behind a dedicated registry. For operators, the most useful surfaces are `X-Request-ID` for tracing, `/metrics` for Prometheus scraping, and `/healthz`/`/readyz` for deployment health.

[No sources needed since this section summarizes without analyzing specific files]
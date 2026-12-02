---
kind: error_handling
name: Error Handling — Domain Error Classes, Retry/Reauth Middleware, and ASGI Observability
category: error_handling
scope:
    - '**'
source_files:
    - b3-qoder-backend/src/b3_backend/forward/client.py
    - b3-qoder-backend/src/b3_backend/admin/client.py
    - b3-qoder-backend/src/b3_backend/forward/realtime.py
    - b3-qoder-backend/src/b3_backend/config.py
    - b3-qoder-backend/src/b3_backend/obs/middleware.py
    - b3-qoder-backend/src/b3_backend/app.py
---

## Approach

The service uses a **per-layer exception hierarchy** rather than a single global error type. Each outbound client defines its own `*Error` subclass of `RuntimeError`, and HTTP transport errors are translated into these domain exceptions by the client's `_error()` helper. FastAPI routes do not install a custom exception handler; unhandled exceptions bubble to Starlette's default JSON 500 response. A single ASGI middleware (`ObservabilityMiddleware`) wraps every request to capture status codes and emit Prometheus metrics.

## Key files and packages

- `b3-qoder-backend/src/b3_backend/forward/client.py` — `ForwardError` (base) plus `SessionBusyError`, `IdentityDisabledError`, `BudgetExceededError`; `_error_code()` parses server error payloads; `_request()` implements retry + 401 reauth.
- `b3-qoder-backend/src/b3_backend/admin/client.py` — `AdminError(RuntimeError)` raised after bounded retries on admin API calls.
- `b3-qoder-backend/src/b3_backend/forward/realtime.py` — `RealtimeError(RuntimeError)` for protocol violations (oversized frames, non-object frames).
- `b3-qoder-backend/src/b3_backend/config.py` — Pydantic `field_validator`s raise `ValueError` with human-readable messages for invalid settings.
- `b3-qoder-backend/src/b3_backend/obs/middleware.py` — `ObservabilityMiddleware`: binds `X-Request-ID`, records status code (defaulting to 500 if no response started), emits `HTTP_REQUESTS` / `HTTP_LATENCY` Prometheus counters.
- `b3-qoder-backend/src/b3_backend/app.py` — readiness check swallows all exceptions (`except Exception: ... return False`) so `/readyz` never raises; signal handlers drive shutdown via an `asyncio.Event`.

## Architecture and conventions

### Layered exception classes
Each subsystem owns its error types:

| Layer | Base class | Specializations | Purpose |
|---|---|---|---|
| Forward REST/SSE | `ForwardError(RuntimeError)` | `SessionBusyError`, `IdentityDisabledError`, `BudgetExceededError` | Distinguish retryable vs terminal Qoder Cloud responses |
| Admin API | `AdminError(RuntimeError)` | none | Generic failure after retries |
| Realtime WebSocket | `RealtimeError(RuntimeError)` | none | Protocol-level violations |
| Config | `ValueError` | — | Invalid environment configuration |

All three custom errors carry `status_code: int | None` and `code: str | None` attributes (set in `ForwardError.__init__`), allowing callers to inspect the original HTTP status and server-supplied error code without parsing strings.

### Transport retry and auth refresh
Both `ForwardClient._request()` and `AdminClient._request()` implement identical retry logic:
- On `401`, invalidate the cached token once and retry exactly once.
- On `429` or `>= 500`, sleep using a configurable backoff tuple `(1.0, 2.0, 4.0)` and retry up to `len(retry_delays)` times.
- Retries preserve the same `Idempotency-Key` header where applicable.

This is documented in the module docstrings as verified contracts (e.g. `"Retries: 429/5xx with 1->2->4s backoff, max 3, SAME Idempotency-Key."`).

### Server error classification
`ForwardClient._error(resp, context)` maps HTTP status + parsed error code to a specific subclass:
- `409` + `code == "identity_disabled"` → `IdentityDisabledError` (terminal, do not retry)
- `409` → `SessionBusyError` (caller queues per session)
- `400` + code containing `budget` → `BudgetExceededError`
- everything else → generic `ForwardError`

Callers then branch on the concrete exception type (e.g. `turn.py` treats `SessionBusyError` as queueable and `IdentityDisabledError`/`BudgetExceededError` as terminal).

### Validation errors at startup
`config.Settings` uses `pydantic.field_validator` decorators that raise `ValueError` with explicit messages when env vars are missing or out of range. Because `get_settings()` is called during process startup, these surface as immediate process failures rather than runtime errors.

### ASGI-level error capture
`ObservabilityMiddleware` sets `status = 500` before calling the inner app and only updates it when `http.response.start` arrives. This means any exception raised inside a route still produces a metric label of `500`. The middleware also injects `X-Request-ID` into the response headers and clears/rebinds structlog contextvars per request.

### Readiness endpoint is defensive
`app.run`'s `_ready()` wraps the DB probe in `try/except Exception` (annotated `# noqa: BLE001 - readiness reports, never raises`) and returns `False` instead of propagating. This ensures `/readyz` never itself fails, which would otherwise cause Kubernetes to kill the pod.

## Conventions and constraints observed

- **Per-layer exception hierarchy**: each outbound client defines its own `*Error(RuntimeError)` subclass; there is no shared base package for errors.
- **Status + code on errors**: `ForwardError` always exposes `status_code` and `code` attributes populated from the HTTP response body via `_error_code()`.
- **Retry policy is uniform**: 429/5xx with exponential-ish delays `(1.0, 2.0, 4.0)` capped at 3 attempts, plus one-shot 401 reauth, is duplicated verbatim in both `ForwardClient._request` and `AdminClient._request`.
- **Terminal vs retryable distinction is explicit**: `IdentityDisabledError` and `BudgetExceededError` are documented as terminal for the turn; `SessionBusyError` instructs the caller to keep a serial queue per session.
- **Config validation fails fast**: invalid settings raise `ValueError` from `field_validator` methods at import/startup time.
- **No custom FastAPI exception handler**: the repo does not register `@app.exception_handler`; unhandled exceptions rely on Starlette's default behavior.
- **Readiness swallows all exceptions**: `_ready()` catches `Exception` explicitly so health checks never crash the process.
- **Shutdown is event-driven**: `signal.SIGINT`/`SIGTERM` set an `asyncio.Event`; `TaskGroup` coordinates HTTP intake, telecom link, and usage reconciler teardown.
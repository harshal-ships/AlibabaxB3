---
kind: error_handling
name: Domain-Specific Exception Hierarchy with HTTP Layer Translation
category: error_handling
scope:
    - '**'
source_files:
    - b3-qoder-backend/src/b3_backend/forward/client.py
    - b3-qoder-backend/src/b3_backend/admin/client.py
    - b3-qoder-backend/src/b3_backend/http_api/admin.py
    - b3-qoder-backend/src/b3_backend/http_api/auth.py
    - b3-qoder-backend/src/b3_backend/forward/sse.py
    - b3-qoder-backend/src/b3_backend/config.py
---

## Approach

The backend uses a layered exception model: domain-specific `RuntimeError` subclasses are raised inside client/business layers and translated to FastAPI `HTTPException`s at the API boundary. There is no centralized error middleware; translation happens inline in each route handler.

## Key Files and Types

- `b3-qoder-backend/src/b3_backend/forward/client.py` — defines the core hierarchy:
  - `ForwardError(RuntimeError)` — base transport error carrying optional `status_code` and `code` attributes.
  - `SessionBusyError(ForwardError)` — maps Qoder 409 (session processing).
  - `IdentityDisabledError(ForwardError)` — maps Qoder 409 `identity_disabled` (terminal, no retry).
  - `BudgetExceededError(ForwardError)` — maps Qoder 400 budget errors.
  - `_error(resp, context)` centralizes mapping from `httpx.Response` status + JSON `error.code` / top-level `code` into the typed subclass.
- `b3-qoder-backend/src/b3_backend/admin/client.py` — defines `AdminError(RuntimeError)`, raised when admin bootstrap (template/identity creation) fails after bounded retries.
- `b3-qoder-backend/src/b3_backend/http_api/admin.py` — translates `AdminError` → `HTTPException(502)` and `ForwardError` → `HTTPException(502)` via explicit `try/except` blocks around each call.
- `b3-qoder-backend/src/b3_backend/http_api/auth.py` — raises `HTTPException(status_code=401, detail="unauthorized")` directly for bearer-token failures.
- `b3-qoder-backend/src/b3_backend/config.py` — raises plain `ValueError` for invalid settings (`AGENTDUET_CONNECTOR_UUID`, `ADMIN_API_TOKEN`, SAT TTL range).
- `b3-qoder-backend/src/b3_backend/forward/sse.py` — re-raises `ForwardError` on SSE connect failures (401, non-200); wraps all handler/transport exceptions in a broad `except Exception` supervisor loop that triggers bounded reconnect.

## Architecture and Conventions

**Domain-layer errors:**
- Outbound HTTP clients raise typed `RuntimeError` subclasses rather than propagating raw `httpx.HTTPStatusError`. This lets callers distinguish recoverable vs terminal conditions (e.g., `SessionBusyError` vs `IdentityDisabledError`).
- Error messages embed both the HTTP status and the parsed error code string, produced by `_error_code()` which reads `resp.json()["error"]["code"]` or `body["code"]`.

**Retry policy embedded in clients:**
- Both `ForwardClient._request` and `AdminClient._request` implement identical retry logic: 429/5xx with delays `(1.0, 2.0, 4.0)` × 3 attempts, plus a single 401 refresh-and-retry pass using the same `Idempotency-Key`.
- The SSE consumer (`SseConsumer.run`) adds a third layer of transport-level retry: any exception (including handler failures) falls through to a bounded backoff reconnect loop, with per-event dedup leases released on failure so redelivery is immediate.

**API-layer translation:**
- Route handlers catch domain errors and map them to `HTTPException` with explicit status codes:
  - `AdminError` → 502 (Bad Gateway), preserving the original via `from exc` chaining.
  - `ForwardError` → 502.
  - Missing upload config → 503.
  - File too large → 413.
  - Invalid settings → 400.
  - Auth failure → 401.
- No global exception handler is registered; each endpoint handles its own error sources.

**Validation strategy:**
- Configuration validation uses Python's built-in `ValueError` (no custom exception type).
- Request payload validation relies on Pydantic models (`IdentityIn`) and FastAPI's automatic parameter parsing; there is no custom validation error handling.

**SSE crash-safety convention:**
- Events are processed under a strict invariant: `DedupRepo.claim` → handler → `mark_done` → `CursorRepo.advance` (CAS-monotonic). Handler exceptions release the lease so the event is retried immediately; only `done` events are permanently skipped.

## Conventions and Constraints

- Domain-layer functions raise typed `RuntimeError` subclasses (`ForwardError`, `AdminError`); they do not raise `HTTPException` themselves.
- Only the `http_api/*` layer converts domain errors to `HTTPException`; this is enforced by the fact that `admin.py` explicitly catches `AdminError` and `ForwardError` and re-raises as `HTTPException` with 502.
- All outbound HTTP calls go through `_request` in `ForwardClient` / `AdminClient`, which enforces the 429/5xx retry + 401 single-refresh pattern uniformly.
- SSE consumers treat every exception (including handler failures) as transient and reconnect with exponential-ish backoff; permanent skips are limited to `done` events.
- Error payloads carry structured metadata: `ForwardError.status_code` and `ForwardError.code` are set by `_error()`, enabling downstream callers (tests, logs) to inspect the original Qoder error code without parsing strings.
---
kind: logging_system
name: Logging System — structlog over stdlib logging with contextvar correlation
category: logging_system
scope:
    - '**'
source_files:
    - b3-qoder-backend/src/b3_backend/obs/logging.py
    - b3-qoder-backend/src/b3_backend/config.py
    - b3-qoder-backend/src/b3_backend/app.py
    - b3-qoder-backend/src/b3_backend/forward/turn.py
---

## What system/approach is used

The application uses **Python's `logging` stdlib as the transport** and **`structlog` as the structured-logging facade**. All log records are rendered to JSON on `stdout` by default, with a console renderer available for local development. Correlation fields (`request_id`, `external_id`, `session_id`, `call_id`, `identity_id`, `conversation`, `message_id`) are injected into every record via `structlog.contextvars`.

## Key files and packages

- `b3-qoder-backend/src/b3_backend/obs/logging.py` — single configuration entry point `configure_logging(level, json)` that wires the entire logger tree.
- `b3-qoder-backend/src/b3_backend/config.py` — `Settings.log_level: str = "INFO"` and `Settings.log_format: Literal["json", "console"] = "json"` drive the runtime config.
- `b3-qoder-backend/src/b3_backend/app.py` — calls `configure_logging(settings.log_level, json=settings.log_format == "json")` at process start (line 98).
- `b3-qoder-backend/src/b3_backend/forward/turn.py` — example consumer of contextvar-bound fields (`external_id`, `conversation`, `message_id`, `identity_id`, `session_id`).
- Every other module obtains a logger via `logger = logging.getLogger(__name__)` (e.g. `app.py`, `admin/lifecycle.py`, `forward/client.py`, `forward/handlers.py`, `forward/realtime.py`, `forward/sse.py`).

## Architecture and conventions

### Centralized one-shot configuration

`configure_logging()` is called exactly once from `_Server.run()` before any HTTP server or background task starts. It:

1. Builds a `pre_chain` of processors: `merge_contextvars` → `add_log_level` → `TimeStamper(fmt="iso", utc=True)`.
2. Calls `structlog.configure(...)` with `cache_logger_on_first_use=True` and `wrapper_class=BoundLogger`.
3. Selects a renderer: `JSONRenderer()` when `json=True`, otherwise `ConsoleRenderer(colors=False)`.
4. Wraps it in `ProcessorFormatter` with `foreign_pre_chain=pre_chain`, so **any stdlib `logging.Logger` record passes through the same processor chain**.
5. Installs a single `StreamHandler(sys.stdout)` on the root logger and clears all existing handlers.
6. Clears handlers on `uvicorn`, `uvicorn.error`, and `uvicorn.access` but keeps `propagate = True`, so uvicorn logs flow through the same formatter.

### Structured fields via contextvars

Correlation keys are bound per logical request using `structlog.contextvars.bound_contextvars(...)` / `bind_contextvars(...)`. In `forward/turn.py`:

- The outer `bound_contextvars(external_id=..., conversation=..., message_id=...)` wraps the whole turn.
- Inside `_run_turn`, `bind_contextvars(identity_id=..., session_id=...)` adds identity/session fields.
- The `finally` block unbinds `identity_id` and `session_id` to avoid leaking across turns.

These fields are merged into every subsequent log record automatically by `merge_contextvars` in the pre-chain.

### Log levels

Log level is a string setting (`log_level: str = "INFO"`) applied via `root.setLevel(level.upper())`. No custom levels are defined; standard `logging` levels (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) are used. Levels are added to records by `add_log_level`.

### Output sink

All output goes to `sys.stdout` via `logging.StreamHandler`. There are no file handlers, no rotating sinks, and no external sinks (no Sentry, no Datadog, etc.) configured in code. The `json` flag selects between JSON and console rendering.

### Usage pattern in modules

Modules follow the conventional pattern:

```python
import logging
logger = logging.getLogger(__name__)
```

And emit messages like `logger.info("startup: cleared %d processing leases from previous run", recovered)`. Because the root logger is configured centrally, these calls produce JSON records with correlation fields already attached.

## Conventions and constraints

- **One configuration call**: `configure_logging` is invoked once at startup in `app.run`; modules never configure logging themselves.
- **Stdlib logger names**: use `logging.getLogger(__name__)` rather than named loggers; the name becomes the logger category.
- **Structured fields via contextvars**: correlation data is passed through `structlog.contextvars`, not appended as positional args.
- **Unbind after scope exit**: contextvar bindings are explicitly unbound in `finally` blocks (see `forward/turn.py` line 165) to prevent cross-turn leakage.
- **Level and format via settings**: `log_level` and `log_format` come from `Settings` and are read at startup; there is no per-module level override.
- **Uvicorn propagation**: handlers on `uvicorn.*` loggers are cleared but `propagate` is kept `True`, so uvicorn logs are re-processed by the root handler.
- **No extra sinks**: only stdout is configured; no file, network, or third-party sinks exist in the codebase.
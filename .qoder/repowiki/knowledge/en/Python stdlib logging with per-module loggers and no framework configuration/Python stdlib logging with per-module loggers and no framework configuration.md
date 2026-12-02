---
kind: logging_system
name: Python stdlib logging with per-module loggers and no framework configuration
category: logging_system
scope:
    - '**'
source_files:
    - b3-qoder-backend/src/b3_backend/app.py
    - b3-qoder-backend/src/b3_backend/forward/client.py
    - b3-qoder-backend/src/b3_backend/forward/handlers.py
    - b3-qoder-backend/src/b3_backend/forward/sse.py
    - b3-qoder-backend/src/b3_backend/forward/turn.py
    - b3-qoder-backend/src/b3_backend/telecom/adapter.py
    - b3-qoder-backend/src/b3_backend/tools/executor.py
    - b3-qoder-backend/src/b3_backend/migrations/env.py
---

## What system/approach is used

The backend uses **Python's built-in `logging` module** exclusively. There is no third-party logging framework (no structlog, loguru, Sentry SDK, or custom formatter). Log output is not configured programmatically — the application relies on Python's default logging behavior (which routes to `sys.stderr` at level `WARNING`) plus Alembic's own `fileConfig` call for migration logs.

## Key files and packages

- `src/b3_backend/app.py` — composition root; creates a module-level `logger = logging.getLogger(__name__)` and emits startup/shutdown messages via `logger.info(...)`.
- `src/b3_backend/forward/client.py`, `handlers.py`, `sse.py`, `turn.py` — forward-session subsystem; each defines its own `logger = logging.getLogger(__name__)`.
- `src/b3_backend/telecom/adapter.py` — telecom adapter logger.
- `src/b3_backend/tools/executor.py` — business tool executor logger.
- `src/b3_backend/migrations/env.py` — Alembic entry point that calls `from logging.config import fileConfig` and invokes `fileConfig(config.config_file_name)` so Alembic reads its own logging config from `alembic.ini`.

## Architecture and conventions

1. **Per-module logger pattern.** Every source file that logs declares:
   ```python
   import logging
   logger = logging.getLogger(__name__)
   ```
   This is consistent across `app.py`, `forward/client.py`, `forward/handlers.py`, `forward/sse.py`, `forward/turn.py`, `telecom/adapter.py`, and `tools/executor.py`. No shared logger factory or central logger object is used.

2. **No global logging configuration in application code.** The FastAPI process (`run()` in `app.py`) never calls `logging.basicConfig`, `logging.config.dictConfig`, or `logging.setLevel`. It only uses `logger.info(...)` for human-readable startup/shutdown messages. Consequently, runtime log verbosity is controlled by Python's default threshold (`WARNING`) or by an externally applied `basicConfig` / environment-driven setup outside this repo.

3. **Log message style.** Messages are plain positional strings with `%`-style interpolation, e.g. `logger.info("startup: cleared %d processing leases from previous run", recovered)` and `logger.info("shutdown: stopping HTTP intake and AgentDuet link")`. No structured JSON fields, no correlation IDs, no request-scoped context objects are attached to log records.

4. **Alembic migrations have their own logging path.** `migrations/env.py` loads Alembic's logging configuration via `fileConfig(config.config_file_name)`, independent of the application's stdlib logging state.

5. **No sinks beyond stderr.** There are no `StreamHandler`, `RotatingFileHandler`, `SysLogHandler`, or external sink integrations in the codebase. All log records flow through the default handler.

## Conventions and constraints

- **Convention:** Each module that needs logging creates a module-level `logger = logging.getLogger(__name__)` rather than calling `logging.getLogger(...)` inline at each call site. This convention is observed in every logging-using module listed above.
- **Convention:** Log messages use `%`-style formatting with positional arguments (e.g. `logger.info("... %d ...", value)`), not f-strings or `.format()`.
- **Constraint (enforced by absence):** No structured logging fields, correlation/request IDs, or JSON-formatted log lines are produced anywhere in the application code. The only log records emitted by the app are plain text via `logging.Logger.info`.
- **Constraint (enforced by code):** Application startup does not configure the logging root, so without external intervention the effective log level is `WARNING`; debug/info messages (such as the startup/shutdown traces in `app.run`) will be suppressed unless the process is started with a logging setup that lowers the root level.
---
kind: configuration_system
name: Pydantic-Settings Configuration with Pluggable Secrets Providers
category: configuration_system
scope:
    - '**'
source_files:
    - src/b3_backend/config.py
    - src/b3_backend/secrets/base.py
    - src/b3_backend/secrets/env.py
    - .env.example
    - src/b3_backend/app.py
    - alembic.ini
    - pyproject.toml
---

## Approach

The application uses **pydantic-settings** (`BaseSettings`) as the single source of truth for runtime configuration. Settings are declared as typed fields on a `Settings` class with defaults, validated via Pydantic validators, and loaded from environment variables plus an `.env` file. A pluggable `SecretsProvider` protocol abstracts secret backends (currently only `EnvSecretsProvider`, with an `aws` variant reserved by `secrets_backend`).

## Key Files

- `src/b3_backend/config.py` — `Settings` model + cached `get_settings()` singleton.
- `src/b3_backend/secrets/base.py` — `SecretsProvider` Protocol + `SecretNotFoundError`.
- `src/b3_backend/secrets/env.py` — `EnvSecretsProvider` implementation (overrides dict then `os.environ`).
- `.env.example` — documented template of every env var.
- `alembic.ini` — Alembic fallback DB URL; actual URL comes from `DATABASE_URL` / `Settings`.
- `pyproject.toml` — declares `pydantic-settings>=2.4` dependency and entry point `b3-backend = "b3_backend.__main__:main"`.
- `src/b3_backend/app.py` — composition root that calls `get_settings()` once at startup and wires settings into every subsystem.

## Architecture and Conventions

1. **Single `Settings` class.** All configuration lives in `b3_backend.config.Settings`. Fields cover: runtime (`environment`, `log_level`, `log_format`), database (`database_url`), AgentDuet (`agentduet_api_key`, `agentduet_connector_uuid`, `agentduet_base_url`, `call_audio_sample_rate`, `wa_api_version`), Qoder (`qoder_sa_key`, `qoder_api_base_url`, `qoder_openapi_base_url`, `qoder_environment_id`, `qoder_template_name`, `qoder_model`, `sat_ttl_seconds`, `sat_refresh_skew_seconds`), HTTP/auth (`admin_api_token`, `http_host`, `http_port`, `mcp_mount_path`), MCP bridge (`mcp_workspace_token`, `mcp_identity_tokens`, `mcp_allowed_hosts`), business tools (`b3_business_api_base_url`, `b3_business_api_token`), behavior flags (`session_silence_window_seconds`, `dedup_processing_stale_seconds`, `forward_turn_timeout_seconds`), and usage reconciliation (`usage_reconcile_enabled`, `usage_reconcile_catchup_hours`).

2. **Loading order.** `model_config.env_file=".env"` loads `.env` first; process environment variables override it. `extra="ignore"` means unknown env vars are silently dropped. The `.env.example` documents every variable with comments describing its purpose.

3. **Validation via Pydantic field validators.** Required/validated fields include:
   - `agentduet_connector_uuid`: must be non-empty after stripping whitespace.
   - `admin_api_token`: minimum 16 characters (enforced at load time).
   - `sat_ttl_seconds`: range 1..43200.
   - `usage_reconcile_catchup_hours`: range 1..744.

4. **Secret handling.** Sensitive values use `pydantic.SecretStr`. The `secrets_backend` setting selects the backend (default `"env"`, reserved value `"aws"`). `EnvSecretsProvider.get(name)` returns overrides (injected at startup) or `os.environ[name]`, raising `SecretNotFoundError` when absent. It is used by `TokenManager` to fetch Qoder SA keys at runtime.

5. **Singleton access.** `get_settings()` is decorated with `@lru_cache` so the same `Settings` instance is returned across the process. Tests clear the cache via `get_settings.cache_clear()` between cases.

6. **Composition-root wiring.** `app.run(settings=None)` resolves settings via `get_settings()`, configures logging, builds the SQLAlchemy engine/sessionmaker, constructs all services (AdminClient, ForwardClient, BusinessClient, TokenManager, UsageReconciler, IdentityLifecycle, TurnService, VoiceCallService, TelecomAdapter), mounts the FastAPI app, and starts uvicorn with `host=settings.http_host` and `port=settings.http_port`. The MCP sub-app is mounted at `settings.mcp_mount_path` only when `b3_business_api_base_url` is set.

7. **Environment classification.** `environment` is a `Literal["local", "staging", "prod"]` defaulting to `"local"`; `log_format` switches between structured JSON (production) and console (local). No per-environment file loading is implemented — selection is a flag consumed by consumers.

8. **Alembic integration.** `alembic.ini` provides a fallback `sqlite+aiosqlite:///./b3_backend.db`; the migration env reads `DATABASE_URL` from the process environment (set by `Settings`), making the pydantic-settings value authoritative.

## Conventions and Constraints

- All configuration goes through `b3_backend.config.Settings`; there is no ad-hoc `os.environ` reading outside `EnvSecretsProvider`.
- Secret values are typed as `SecretStr` and exposed via `.get_secret_value()` only at the boundary where they are needed (e.g., passed to `TokenManager`, `BusinessClient`).
- New configuration fields should be added to `Settings` with a sensible default and a corresponding line in `.env.example`.
- Validation belongs on `Settings` via `@field_validator`; runtime-only checks belong in the consuming service.
- The `secrets_backend` field reserves `"aws"` as a future backend choice, but only `EnvSecretsProvider` is wired in `app.run` — selecting `aws` currently has no effect beyond the literal validation.
- The `.env` file path is hardcoded to `.env` in `SettingsConfigDict`; it is not configurable.
- `ADMIN_API_TOKEN` is enforced to be ≥ 16 characters at load time, preventing accidental deployment with a weak default token.
---
kind: configuration_system
name: Pydantic-Settings Configuration with Pluggable Secrets Backend
category: configuration_system
scope:
    - '**'
source_files:
    - b3-qoder-backend/src/b3_backend/config.py
    - b3-qoder-backend/src/b3_backend/secrets/base.py
    - b3-qoder-backend/src/b3_backend/secrets/env.py
    - b3-qoder-backend/.env.example
    - b3-qoder-backend/pyproject.toml
    - b3-qoder-backend/src/b3_backend/__main__.py
---

## What system/approach is used

The backend uses **pydantic-settings** (`BaseSettings`) as the single source of truth for runtime configuration. All settings are declared as typed fields on a `Settings` class in `b3_backend/config.py`, loaded from environment variables and an optional `.env` file, then cached via `functools.lru_cache`. A small pluggable secrets abstraction lives under `b3_backend/secrets/` to resolve values that cannot be safely stored in plain env vars.

## Key files and packages

- `b3-qoder-backend/src/b3_backend/config.py` — defines `Settings(BaseSettings)` and the cached `get_settings()` accessor.
- `b3-qoder-backend/src/b3_backend/secrets/base.py` — defines the `SecretsProvider` Protocol and `SecretNotFoundError`.
- `b3-qoder-backend/src/b3_backend/secrets/env.py` — `EnvSecretsProvider` implementation (overrides dict + `os.environ`).
- `b3-qoder-backend/.env.example` — canonical list of all supported environment variables.
- `b3-qoder-backend/pyproject.toml` — declares `pydantic-settings>=2.4` dependency and the `b3-backend` console script entry point.
- `b3-qoder-backend/src/b3_backend/__main__.py` — process bootstrap that calls `asyncio.run(run())` (settings resolved lazily inside `run()`).

## Architecture and conventions

### Settings model

`Settings` is a pydantic `BaseSettings` subclass with `model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")`. This means:

- Every field name maps directly to an uppercase environment variable (e.g. `database_url` ↔ `DATABASE_URL`).
- Values can also come from a `.env` file at the working directory.
- Unknown env vars are silently ignored (`extra="ignore"`).

Fields are grouped by concern:

| Group | Fields | Notes |
|---|---|---|
| Runtime | `environment`, `log_level` | Defaults: `local`, `INFO` |
| Database | `database_url` | Default `sqlite+aiosqlite:///./b3_backend.db` |
| Secrets backend | `secrets_backend` | Literal `"env"` or `"aws"` |
| AgentDuet | `agentduet_api_key`, `agentduet_connector_uuid`, `agentduet_base_url`, `call_audio_sample_rate`, `wa_api_version` |
| Qoder | `qoder_sa_key`, `qoder_api_base_url`, `qoder_openapi_base_url`, `qoder_environment_id`, `qoder_template_name`, `qoder_model`, `sat_ttl_seconds`, `sat_refresh_skew_seconds` |
| HTTP / auth | `admin_api_token`, `http_host`, `http_port`, `mcp_mount_path` |
| MCP bridge | `mcp_workspace_token`, `mcp_identity_tokens`, `mcp_allowed_hosts` |
| Business tools | `b3_business_api_base_url`, `b3_business_api_token` |
| Behavior | `session_silence_window_seconds`, `dedup_processing_stale_seconds`, `forward_turn_timeout_seconds` |

### Validation

Three `@field_validator` methods enforce constraints at load time:

1. `_connector_uuid_nonempty` — `AGENTDUET_CONNECTOR_UUID` must be non-empty after stripping.
2. `_admin_token_strong` — `ADMIN_API_TOKEN` must be present and ≥ 16 characters.
3. `_ttl_cap` — `SAT_TTL_SECONDS` must be between 1 and 43200.

### Caching and access pattern

`get_settings()` is decorated with `@lru_cache`, so the parsed settings object is constructed once per process. Callers import `get_settings` and read attributes (e.g. `get_settings().admin_api_token.get_secret_value()`). Because it is cached, tests that mutate environment variables call `get_settings.cache_clear()` before re-running (see `tests/unit/test_auth.py`).

### Secrets abstraction

`b3_backend.secrets.base.SecretsProvider` is a `Protocol` exposing `async def get(self, name: str) -> str`, raising `SecretNotFoundError` when absent. The only shipped implementation is `EnvSecretsProvider` in `secrets/env.py`, which checks an explicit overrides dict first, then `os.environ`, and raises `SecretNotFoundError` if neither has a non-empty value. The comment notes that pydantic-settings does not export `.env` values into `os.environ`, so callers pass overrides populated from `Settings`.

The `secrets_backend` setting selects the backend (`"env"` vs `"aws"`), but only the `env` provider is implemented; the `aws` branch is a placeholder for future integration.

### Environment variable documentation

`.env.example` documents every supported variable with comments explaining purpose, defaults, and format (e.g. `MCP_IDENTITY_TOKENS` is a JSON map of bearer token → external_id; `MCP_ALLOWED_HOSTS` is a JSON list for DNS-rebinding protection). It serves as the authoritative reference for operators.

### Entry points

The package exposes a console script `b3-backend = "b3_backend.__main__:main"` (declared in `pyproject.toml`). The `__main__.py` shim simply delegates to `b3_backend.app.run()`, where settings are resolved lazily — no eager loading at import time.

## Conventions and constraints

- **Single source of truth**: All configuration goes through `b3_backend.config.Settings`; modules do not read `os.environ` directly except inside `EnvSecretsProvider`.
- **Environment variable naming**: Python field names are snake_case and map to UPPER_SNAKE_CASE env vars automatically via pydantic-settings.
- **Secrets use `SecretStr`**: Sensitive fields (`agentduet_api_key`, `admin_api_token`, `qoder_sa_key`, `b3_business_api_token`, `mcp_workspace_token`) are typed as `SecretStr` so they are masked in logs and repr.
- **Required fields have no default**: `agentduet_api_key`, `agentduet_connector_uuid`, and `admin_api_token` have no default value, forcing them to be supplied at runtime.
- **Validation via `@field_validator`**: Non-trivial constraints live as validators on the `Settings` class rather than ad-hoc checks at call sites.
- **Cached singleton**: `get_settings()` is cached; test code must clear the cache (`get_settings.cache_clear()`) when mutating environment state.
- **Extra env vars ignored**: `extra="ignore"` means unknown variables are silently dropped — there is no hard-fail on typos.
- **Secrets backend selection**: `SECRETS_BACKEND` switches between `env` and `aws`; currently only `env` is implemented.
- **`.env` file location**: pydantic-settings looks for `.env` in the current working directory (not relative to the package).
- **Process bootstrap**: The `b3-backend` CLI entry point is the documented way to start the service; settings are consumed lazily inside `run()`.
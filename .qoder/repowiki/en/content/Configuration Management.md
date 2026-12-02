# Configuration Management

<cite>
**Referenced Files in This Document**
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [db.py](file://b3-qoder-backend/src/b3_backend/store/db.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [base.py](file://b3-qoder-backend/src/b3_backend/secrets/base.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [pyproject.toml](file://b3-qoder-backend/pyproject.toml)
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
10. [Appendices](#appendices)

## Introduction
This document explains how the B3 Networks Qoder Integration Backend manages configuration and secrets. It covers environment variables, validation rules, defaults, secret providers, logging, feature flags, environment-specific behavior, and deployment guidance. The backend uses pydantic-settings for strongly typed configuration with runtime validation and secure handling of sensitive values.

## Project Structure
Configuration is centralized in a single Settings class that reads from environment variables and an optional .env file. At startup, the application composes services using these settings and wires them into HTTP, MCP, database, token management, and external API clients.

```mermaid
graph TB
A["Settings (config.py)"] --> B["App run() (app.py)"]
B --> C["Database engine (store/db.py)"]
B --> D["TokenManager (tokens/manager.py)"]
B --> E["MCP auth registry (mcp_bridge/auth.py)"]
B --> F["EnvSecretsProvider (secrets/env.py)"]
F --> G["SecretsProvider protocol (secrets/base.py)"]
```

**Diagram sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)

## Core Components
- Settings: Centralized configuration model with defaults, environment variable mapping, and validators.
- SecretsProvider protocol and EnvSecretsProvider: Pluggable secret retrieval with environment overrides and process environment fallback.
- Database builder: Creates async SQLAlchemy engine from settings and applies SQLite pragmas when applicable.
- TokenManager: Uses secrets provider to obtain SA key and manage SATs; respects TTL and refresh skew from settings.
- MCP auth registry: Reads workspace and identity tokens from settings and performs constant-time comparisons.

Key responsibilities:
- Strong typing and validation for all configuration fields.
- Secure handling of secrets via SecretStr and provider abstraction.
- Environment-driven behavior through explicit fields and conditional wiring at startup.

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)

## Architecture Overview
The application bootstraps by loading Settings, building the database engine, constructing shared clients, and starting HTTP and background tasks. Secrets are injected into components that need them, such as TokenManager and MCP auth.

```mermaid
sequenceDiagram
participant CLI as "Process"
participant App as "run(settings)"
participant DB as "build_engine()"
participant TM as "TokenManager"
participant SP as "EnvSecretsProvider"
participant MCP as "registry_from_settings()"
participant HTTP as "uvicorn.Server"
CLI->>App : start
App->>DB : create AsyncEngine from settings.database_url
App->>TM : construct with httpx, SP, settings, sessions
App->>SP : get("QODER_SA_KEY")
SP-->>TM : secret value or error
App->>MCP : build TokenRegistry from settings
App->>HTTP : serve on host/port from settings
Note over TM,SP : SA key used for admin and identity SAT flows
```

**Diagram sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [auth.py:66-74](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L66-L74)

## Detailed Component Analysis

### Settings and Validation
- Environment and logging:
  - environment: local, staging, prod (default local).
  - log_level: string (default INFO).
- Database:
  - database_url: default SQLite path; production should point to a managed database.
- Secrets backend selection:
  - secrets_backend: env or aws (default env).
- External integrations:
  - agentduet_api_key (secret), agentduet_connector_uuid (required), agentduet_base_url (optional).
  - call_audio_sample_rate: 8000, 16000, 24000 (default 16000).
  - wa_api_version: default v23.0.
- Qoder integration:
  - qoder_sa_key (secret, optional override), qoder_api_base_url, qoder_openapi_base_url, qoder_environment_id (optional), qoder_template_name (default b3-default), qoder_model (optional).
  - sat_ttl_seconds: validated 1..43200 (default 43200).
  - sat_refresh_skew_seconds: default 60.
- Admin and HTTP:
  - admin_api_token (secret, minimum length enforced).
  - http_host (default 0.0.0.0), http_port (default 8080).
  - mcp_mount_path (default /mcp).
- MCP Vault credentials:
  - mcp_workspace_token (secret, optional).
  - mcp_identity_tokens: map token -> external_id (default empty).
  - mcp_allowed_hosts: allowlist for Host header protection (default empty).
- Business API:
  - b3_business_api_base_url (optional).
  - b3_business_api_token (secret, optional).
- Runtime tuning:
  - session_silence_window_seconds (default 1800).
  - dedup_processing_stale_seconds (default 300).
  - forward_turn_timeout_seconds (default 300).

Validation highlights:
- agentduet_connector_uuid must be non-empty after stripping whitespace.
- admin_api_token must be present and at least 16 characters.
- sat_ttl_seconds must be between 1 and 43200 inclusive.

Environment files:
- Settings loads from .env with UTF-8 encoding and ignores extra keys.

Best practices:
- Use environment variables for all secrets; avoid hardcoding defaults for required fields.
- Keep secrets out of logs; use SecretStr where appropriate.
- Pin sample rates and timeouts per environment.

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)

### Secret Management System
- Protocol:
  - SecretsProvider defines an async get(name) returning a string or raising SecretNotFoundError if absent.
- EnvSecretsProvider:
  - Resolves overrides first, then os.environ.
  - Raises SecretNotFoundError if the value is missing or blank.
- Usage:
  - TokenManager receives a SecretsProvider instance and retrieves the SA key by name.
  - Startup passes an EnvSecretsProvider configured with overrides derived from Settings.

Supported providers:
- Currently implemented: EnvSecretsProvider.
- Future extensibility: Implement SecretsProvider for AWS or other backends and select via secrets_backend.

Encryption strategies:
- Secrets are not decrypted by this layer; they are passed as strings to downstream components.
- Sensitive fields are modeled as SecretStr to reduce accidental exposure in logs and repr.

Operational notes:
- If a required secret is missing, startup will fail fast with a clear error.
- For development, populate .env or environment variables; for production, inject via your platform’s secret store.

```mermaid
classDiagram
class SecretsProvider {
+get(name) str
}
class EnvSecretsProvider {
-_overrides dict
+get(name) str
}
class SecretNotFoundError {
}
SecretsProvider <|.. EnvSecretsProvider : "implements"
EnvSecretsProvider --> SecretNotFoundError : "raises"
```

**Diagram sources**
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

**Section sources**
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [app.py:85-93](file://b3-qoder-backend/src/b3_backend/app.py#L85-L93)

### Database Configuration
- Engine creation:
  - Uses settings.database_url with connection pre-ping enabled.
  - For SQLite dialect, sets WAL journal mode and busy timeout to improve concurrency and resilience.
- Session factory:
  - Builds async sessionmaker with expire_on_commit disabled.

Recommendations:
- Production: set database_url to a managed PostgreSQL or MySQL URL.
- Ensure connection pooling and timeouts match workload expectations.

**Section sources**
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)

### Token Manager and Qoder Credentials
- SA key retrieval:
  - Obtained via SecretsProvider.get("QODER_SA_KEY").
  - Optional override provided at startup from settings.qoder_sa_key.
- SAT lifecycle:
  - Admin SAT exchange uses openapi base URL and scope; identity SAT issuance uses api base URL.
  - TTL and refresh skew come from settings.
  - Metadata persisted without storing actual SAT strings.

Security considerations:
- Never log or expose SA key or issued tokens.
- Enforce strong admin_api_token length.

**Section sources**
- [manager.py:24-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L24-L179)
- [config.py:23-30](file://b3-qoder-backend/src/b3_backend/config.py#L23-L30)

### MCP Authentication and Multi-Tenant Tokens
- Registry:
  - Built from settings.mcp_workspace_token and settings.mcp_identity_tokens.
  - Constant-time comparison prevents timing attacks.
- Caller scope:
  - Workspace token grants service scope; identity token binds to external_id.
- Host allowlist:
  - mcp_allowed_hosts controls DNS-rebinding protection when behind a public domain.

Multi-tenant guidance:
- Map one identity token per end user with its external_id.
- Validate caller context in tools; do not trust customer_id from arguments alone.

**Section sources**
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [config.py:36-43](file://b3-qoder-backend/src/b3_backend/config.py#L36-L43)

## Dependency Analysis
- Settings is consumed by:
  - app.run for composing services and server configuration.
  - store.db.build_engine for database URL.
  - tokens.manager.TokenManager for SA key and TTL parameters.
  - mcp_bridge.auth.registry_from_settings for workspace and identity tokens.
- SecretsProvider is consumed by TokenManager; EnvSecretsProvider provides environment-backed resolution.

```mermaid
graph LR
Settings["Settings (config.py)"] --> AppRun["run() (app.py)"]
Settings --> DBEngine["build_engine() (store/db.py)"]
Settings --> TokenMgr["TokenManager (tokens/manager.py)"]
Settings --> MCPReg["registry_from_settings (mcp_bridge/auth.py)"]
EnvProv["EnvSecretsProvider (secrets/env.py)"] --> TokenMgr
```

**Diagram sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [db.py:9-26](file://b3-qoder-backend/src/b3_backend/store/db.py#L9-L26)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [auth.py:66-74](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L66-L74)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)

## Performance Considerations
- Database:
  - SQLite WAL and busy_timeout improve read/write concurrency in development.
  - In production, prefer a concurrent RDBMS and tune pool sizes accordingly.
- Timeouts:
  - forward_turn_timeout_seconds controls request latency budgets.
  - sat_ttl_seconds and sat_refresh_skew_seconds balance token freshness and upstream load.
- Logging:
  - Set log_level per environment; avoid verbose logging in production.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing or invalid admin_api_token:
  - Must be present and at least 16 characters; otherwise startup fails.
- Empty agentduet_connector_uuid:
  - Must be non-empty after trimming; ensure it is set in environment.
- Invalid sat_ttl_seconds:
  - Must be between 1 and 43200 seconds; adjust to meet policy.
- Missing QODER_SA_KEY:
  - TokenManager raises SecretNotFoundError; ensure it is set in environment or overridden at startup.
- MCP unauthorized:
  - Ensure mcp_workspace_token or mcp_identity_tokens are configured; otherwise all requests 401.
- Host header rejection:
  - Configure mcp_allowed_hosts when exposing MCP behind a public domain.

Operational checks:
- Verify .env presence and encoding.
- Confirm environment variables are exported before process start.
- Inspect startup logs for validation errors and secret lookup failures.

**Section sources**
- [config.py:52-71](file://b3-qoder-backend/src/b3_backend/config.py#L52-L71)
- [env.py:16-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L16-L20)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)

## Conclusion
The backend centralizes configuration in a strongly typed Settings model with robust validation and secure secret handling. Secrets are retrieved via a pluggable provider, currently backed by environment variables. Deployment should configure database URLs, external API endpoints, and secrets through environment variables or a supported secret backend. Follow best practices to keep secrets out of logs, enforce strong tokens, and tailor timeouts and logging per environment.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Environment Variables Reference
- General
  - environment: local | staging | prod
  - log_level: string
- Database
  - database_url: connection string
- Secrets backend
  - secrets_backend: env | aws
- AgentDuet
  - AGENTDUET_API_KEY (secret)
  - AGENTDUET_CONNECTOR_UUID (required)
  - AGENTDUET_BASE_URL (optional)
  - CALL_AUDIO_SAMPLE_RATE: 8000 | 16000 | 24000
  - WA_API_VERSION: string
- Qoder
  - QODER_SA_KEY (secret, optional override)
  - QODER_API_BASE_URL: string
  - QODER_OPENAPI_BASE_URL: string
  - QODER_ENVIRONMENT_ID (optional)
  - QODER_TEMPLATE_NAME: string
  - QODER_MODEL (optional)
  - SAT_TTL_SECONDS: int 1..43200
  - SAT_REFRESH_SKEW_SECONDS: int
- Admin and HTTP
  - ADMIN_API_TOKEN (secret, >= 16 chars)
  - HTTP_HOST: string
  - HTTP_PORT: int
  - MCP_MOUNT_PATH: string
- MCP Vault
  - MCP_WORKSPACE_TOKEN (secret, optional)
  - MCP_IDENTITY_TOKENS: JSON-like map token -> external_id
  - MCP_ALLOWED_HOSTS: list of hostnames
- Business API
  - B3_BUSINESS_API_BASE_URL (optional)
  - B3_BUSINESS_API_TOKEN (secret, optional)
- Runtime tuning
  - SESSION_SILENCE_WINDOW_SECONDS: int
  - DEDUP_PROCESSING_STALE_SECONDS: int
  - FORWARD_TURN_TIMEOUT_SECONDS: int

Note: Field names follow Python attribute naming conventions; pydantic-settings maps them to uppercase environment variables automatically.

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)

### Example .env Template
Create a .env file next to the application with entries matching the reference above. Do not commit secrets to version control.

Example structure:
- AGENTDUET_API_KEY=...
- AGENTDUET_CONNECTOR_UUID=...
- AGENTDUET_BASE_URL=https://...
- CALL_AUDIO_SAMPLE_RATE=16000
- WA_API_VERSION=v23.0
- QODER_SA_KEY=...
- QODER_API_BASE_URL=https://api.qoder.com
- QODER_OPENAPI_BASE_URL=https://openapi.qoder.sh
- QODER_ENVIRONMENT_ID=...
- QODER_TEMPLATE_NAME=b3-default
- QODER_MODEL=...
- SAT_TTL_SECONDS=43200
- SAT_REFRESH_SKEW_SECONDS=60
- ADMIN_API_TOKEN=...
- HTTP_HOST=0.0.0.0
- HTTP_PORT=8080
- MCP_MOUNT_PATH=/mcp
- MCP_WORKSPACE_TOKEN=...
- MCP_IDENTITY_TOKENS={"token1":"external_id1"}
- MCP_ALLOWED_HOSTS=["example.com"]
- B3_BUSINESS_API_BASE_URL=https://...
- B3_BUSINESS_API_TOKEN=...
- SESSION_SILENCE_WINDOW_SECONDS=1800
- DEDUP_PROCESSING_STALE_SECONDS=300
- FORWARD_TURN_TIMEOUT_SECONDS=300

**Section sources**
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)

### Environment-Specific Guidance
- Local
  - Use SQLite database_url default.
  - Enable minimal logging.
  - Provide all required secrets locally.
- Staging
  - Point database_url to a staging database.
  - Set environment=staging.
  - Use staging Qoder endpoints and tokens.
- Production
  - Use a managed database and tuned connection pool.
  - Set environment=prod.
  - Enforce strong ADMIN_API_TOKEN.
  - Configure MCP_ALLOWED_HOSTS for public domains.
  - Prefer injecting secrets via platform secret stores; implement additional SecretsProvider if needed.

[No sources needed since this section provides general guidance]

### Dynamic Configuration Updates
- Current design loads Settings once at startup and caches it.
- To support dynamic updates, reload Settings and reinitialize dependent components (engine, TokenManager, MCP registry) safely during runtime.
- Avoid mutating Settings in place; rebuild instances and propagate changes atomically.

[No sources needed since this section provides general guidance]

### Security Considerations
- Store secrets only in environment variables or a secret manager; never in code or logs.
- Use SecretStr for sensitive fields to minimize accidental exposure.
- Enforce minimum token lengths and validate ranges.
- Use constant-time comparisons for token matching.
- Restrict MCP host headers to prevent DNS rebinding.

**Section sources**
- [config.py:52-71](file://b3-qoder-backend/src/b3_backend/config.py#L52-L71)
- [auth.py:50-63](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L50-L63)
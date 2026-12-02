# Authentication Mechanisms

<cite>
**Referenced Files in This Document**   
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [mcp_auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [mcp_server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [test_auth.py](file://b3-qoder-backend/tests/unit/test_auth.py)
- [test_files.py](file://b3-qoder-backend/tests/unit/test_files.py)
- [test_token_manager.py](file://b3-qoder-backend/tests/unit/test_token_manager.py)
</cite>

## Update Summary
**Changes Made**
- Removed documentation of `BearerAuthASGI` class and ASGI middleware wrapper for mounted sub-applications, as these have been removed from the codebase.
- Added comprehensive documentation for PAT (Personal Access Token) authentication mode for local development scenarios.
- Updated architecture diagrams to reflect simplified authentication flow without ASGI middleware wrappers.
- Enhanced token manager integration section with PAT mode details.
- Updated troubleshooting guide with PAT-specific error scenarios.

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
This document explains the authentication mechanisms used by the HTTP API layer, focusing on bearer token authentication for administrative endpoints and the MCP bridge. It covers:

- How bearer tokens are validated at the HTTP boundary.
- The difference between admin bearer tokens and MCP workspace/identity tokens.
- Token validation, scope binding, and integration with the token manager service.
- Error handling for unauthorized requests.
- Token lifecycle management, refresh strategies, and production security considerations.
- **New**: PAT (Personal Access Token) authentication mode for local development scenarios.

The implementation uses FastAPI route dependencies for `/admin/*` routes and direct ASGI mounting for MCP applications. External Qoder tokens are managed through a dedicated token manager that exchanges short-lived Service Account Tokens (SATs), caches them safely, and persists only metadata for revocation and auditability. **Updated**: The authentication flow has been simplified by removing ASGI middleware wrappers, relying instead on FastAPI dependencies and direct application mounting.

## Project Structure
Authentication-related code is split across three areas:

- HTTP API guard for administrative endpoints.
- MCP bridge bearer authentication and caller scoping.
- Token manager for external Qoder SAT exchange, caching, and revocation.

```mermaid
graph TB
Client["HTTP Client"] --> AdminRouter["Admin Router<br/>/admin/*"]
Client --> McpApp["MCP Streamable HTTP App<br/>mounted under /mcp"]
AdminRouter --> AdminGuard["require_bearer<br/>FastAPI dependency"]
McpApp --> Registry["TokenRegistry<br/>workspace + identity tokens"]
AdminGuard --> Settings["Settings<br/>ADMIN_API_TOKEN"]
Registry --> McpServer["MCP Server App"]
AdminRouter --> ForwardClient["ForwardClient"]
ForwardClient --> TokenManager["TokenManager<br/>SAT cache + revocation"]
TokenManager --> QoderOpenAPI["Qoder OpenAPI<br/>serviceToken/exchange"]
TokenManager --> QoderAPI["Qoder API<br/>forward identities + revoke"]
```

**Diagram sources**
- [admin.py:34-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L34-L162)
- [auth.py:8-22](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L8-L22)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)

**Section sources**
- [admin.py:1-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L162)
- [auth.py:1-22](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L1-L22)
- [mcp_auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [manager.py:1-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L225)

## Core Components
- Administrative bearer guard: validates a single static bearer token from settings for `/admin/*`.
- MCP bearer guard: resolves a workspace or identity bearer token into a caller scope and injects an authenticated user context.
- Token registry: maps static bearer tokens to scopes using constant-time comparisons.
- Token manager: obtains, caches, and revokes Qoder SATs; supports PAT mode for local development; persists only metadata for auditability.

Key responsibilities:
- Enforce strict bearer scheme parsing.
- Use constant-time comparison to prevent timing attacks.
- Reject missing, malformed, or invalid tokens early.
- Bind caller identity to scopes for downstream authorization.
- Manage external token lifecycles securely.
- **New**: Support PAT-based authentication for local development environments.

**Section sources**
- [auth.py:8-22](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L8-L22)
- [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)

## Architecture Overview
There are two distinct bearer authentication paths:

1. Administrative API (`/admin/*`)
   - Uses a single static bearer token configured via `ADMIN_API_TOKEN`.
   - Enforced through a FastAPI dependency.
   - Returns 401 Unauthorized when the Authorization header is missing, wrong scheme, or wrong token.

2. MCP Bridge API (mounted under `/mcp`)
   - Supports two bearer token kinds:
     - Workspace token: shared service credential.
     - Identity token: per-end-user credential bound to an external ID.
   - Resolves the token against a static registry and sets `scope["user"]` as an authenticated user with scopes like `b3.workspace` or `b3.identity`.
   - Downstream tools can access the caller's identity through the MCP auth context.

```mermaid
sequenceDiagram
participant C as "Client"
participant A as "Admin Router"
participant G as "require_bearer"
participant S as "Settings"
participant M as "MCP App"
participant R as "TokenRegistry"
participant U as "AuthenticatedUser"
Note over C,A : Administrative request
C->>A : POST /admin/templates/bootstrap
A->>G : Validate Authorization header
G->>S : Read ADMIN_API_TOKEN
S-->>G : SecretStr value
G-->>A : 401 if invalid, else proceed
Note over C,M : MCP request
C->>M : Bearer <token>
M->>R : resolve(authorization)
R-->>M : CallerScope(workspace|identity)
M->>U : Create AccessToken + claims
M-->>C : 200 with tool result
```

**Diagram sources**
- [admin.py:34-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L34-L162)
- [auth.py:8-22](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L8-L22)
- [mcp_auth.py:50-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L50-L101)

**Section sources**
- [app.py:84-86](file://b3-qoder-backend/src/b3_backend/app.py#L84-L86)
- [app.py:193-198](file://b3-qoder-backend/src/b3_backend/app.py#L193-L198)
- [admin.py:34-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L34-L162)
- [mcp_server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

## Detailed Component Analysis

### Administrative Bearer Guard
The administrative guard enforces a single static bearer token:

- `_authorized` parses the Authorization header, requires the `Bearer` scheme, and compares the presented token against the configured `ADMIN_API_TOKEN` using constant-time comparison.
- `require_bearer` is a FastAPI dependency used by `/admin/*` routes. It raises HTTP 401 on failure.

Security properties:
- No default token: settings validation rejects missing or too-short tokens.
- Constant-time comparison prevents timing-based token guessing.
- Strict scheme enforcement ensures only `Bearer` is accepted.

Error behavior:
- Missing Authorization header: 401.
- Wrong scheme: 401.
- Wrong token: 401.

```mermaid
flowchart TD
Start(["Request"]) --> Parse["Parse Authorization header"]
Parse --> Scheme{"Scheme == 'Bearer'?"}
Scheme --> |No| Deny["Return 401 Unauthorized"]
Scheme --> |Yes| Compare["Constant-time compare token vs ADMIN_API_TOKEN"]
Compare --> Match{"Match?"}
Match --> |No| Deny
Match --> |Yes| Allow["Proceed to route handler"]
```

**Diagram sources**
- [auth.py:8-22](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L8-L22)
- [config.py:74-79](file://b3-qoder-backend/src/b3_backend/config.py#L74-L79)

**Section sources**
- [auth.py:8-22](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L8-L22)
- [config.py:37-37](file://b3-qoder-backend/src/b3_backend/config.py#L37-L37)
- [config.py:74-79](file://b3-qoder-backend/src/b3_backend/config.py#L74-L79)
- [test_auth.py:34-51](file://b3-qoder-backend/tests/unit/test_auth.py#L34-L51)

### MCP Bearer Authentication and Scope Binding
The MCP bridge supports two bearer token kinds:

- Workspace token: represents a shared service credential.
- Identity token: represents a specific end user, bound to an external ID.

The `TokenRegistry.resolve` method:
- Requires the `Bearer` scheme.
- Compares the presented token against configured workspace and identity tokens using constant-time comparison.
- Returns a `CallerScope` indicating the token kind and optional external ID.

`McpAuthASGI`:
- Rejects requests without a valid bearer token with 401.
- Creates an `AccessToken` with scopes `b3.workspace` or `b3.identity`.
- Injects `scope["user"]` as an `AuthenticatedUser`, enabling downstream tools to access caller identity through the MCP auth context.

```mermaid
classDiagram
class TokenRegistry {
+resolve(authorization) CallerScope
-_workspace string
-_identities dict
}
class CallerScope {
+kind string
+token string
+external_id string
}
class McpAuthASGI {
+__call__(scope, receive, send) void
-_registry TokenRegistry
}
class AuthenticatedUser
class AccessToken {
+token string
+client_id string
+scopes list
+claims dict
}
TokenRegistry --> CallerScope : "returns"
McpAuthASGI --> TokenRegistry : "resolves"
McpAuthASGI --> AccessToken : "creates"
McpAuthASGI --> AuthenticatedUser : "injects into scope"
```

**Diagram sources**
- [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)

**Section sources**
- [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [mcp_server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

### Token Manager Integration
The token manager handles external Qoder SATs with support for both SA Key and PAT authentication modes:

- **SA Key Mode**: Admin SAT exchanged via the OpenAPI endpoint with a service account key; Identity SAT issued per identity via the Forward API.
- **PAT Mode**: Local development fallback where QODER_PAT is used directly as the bearer token without exchange or issuance.
- In-memory caching with TTL and refresh skew to reduce upstream calls.
- Metadata persistence for auditability and revocation support.
- Revocation endpoint integration marks tokens revoked and evicts cached entries.

Lifecycle highlights:
- Tokens are never persisted; only metadata such as `auth_token_id`, `issued_at`, `expires_at`, and `revoked_at` are stored.
- Cache invalidation occurs automatically on 401 responses from upstream clients.
- Revocation updates database records and clears matching cached tokens.
- **New**: PAT mode bypasses all network calls and uses the PAT directly as the bearer token.

```mermaid
flowchart TD
Start(["Call admin_sat() or identity_sat(id)"]) --> CheckPat{"PAT mode enabled?"}
CheckPat --> |Yes| ReturnPat["Return PAT directly"]
CheckPat --> |No| CheckCache["Check in-memory cache"]
CheckCache --> Cached{"Cached and not near expiry?"}
Cached --> |Yes| ReturnToken["Return cached token"]
Cached --> |No| Exchange["Exchange/Issue SAT with SA Key"]
Exchange --> Success{"HTTP 200/201?"}
Success --> |No| RaiseError["Raise TokenError"]
Success --> |Yes| ParseBody["Parse access_token + expires_in"]
ParseBody --> PersistMeta["Persist metadata only"]
PersistMeta --> UpdateCache["Update in-memory cache"]
UpdateCache --> ReturnToken
```

**Diagram sources**
- [manager.py:77-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L77-L88)
- [manager.py:90-123](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L90-L123)
- [manager.py:125-166](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L125-L166)

**Section sources**
- [manager.py:1-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L225)
- [config.py:25-28](file://b3-qoder-backend/src/b3_backend/config.py#L25-L28)

### PAT Authentication Mode for Local Development
**New**: The system now supports Personal Access Token (PAT) authentication for local development scenarios:

- **Configuration**: Set `QODER_PAT` environment variable with a token starting with `pt-`.
- **Environment Restriction**: PAT mode is only allowed in `environment=local`; attempting to use it in staging/prod will cause startup to fail.
- **Precedence**: SA Key always takes precedence over PAT when both are configured.
- **Behavior**: In PAT mode, the PAT is used directly as the bearer token for all Qoder API calls without any exchange or issuance process.
- **Limitations**: 
  - No per-Identity SAT isolation (all callers share one PAT).
  - Revocation is unavailable (the token-issuance/revoke endpoints reject PATs with 401).
  - No metadata persistence for audit trail.

Security considerations:
- PAT tokens should be treated as sensitive credentials.
- Never commit PAT values to version control.
- Use environment variables or secret managers for PAT storage.
- PAT mode is explicitly designed for local development only.

**Section sources**
- [config.py:25-28](file://b3-qoder-backend/src/b3_backend/config.py#L25-L28)
- [config.py:95-117](file://b3-qoder-backend/src/b3_backend/config.py#L95-L117)
- [manager.py:77-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L77-L88)
- [manager.py:101-104](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L101-L104)
- [manager.py:138-141](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L138-L141)
- [manager.py:202-205](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L202-L205)

### Administrative Endpoints and Authentication Usage
Administrative endpoints include template bootstrap, identity creation, and file upload. They rely on the bearer guard:

- Template bootstrap requires environment configuration and returns a template ID.
- Identity creation accepts external ID, optional name, and metadata.
- File upload enforces size limits and forwards files to the Forward service using an identity-scoped SAT.

Tests verify:
- Missing bearer token results in 401.
- Valid bearer token allows successful operations.
- File upload respects maximum size limits.

**Section sources**
- [admin.py:34-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L34-L162)
- [test_files.py:156-181](file://b3-qoder-backend/tests/unit/test_files.py#L156-L181)

## Dependency Analysis
The authentication system has clear boundaries:

- HTTP layer depends on settings for static tokens and on guards for request validation.
- MCP bridge depends on a token registry for static bearer resolution and injects authenticated context.
- Business logic depends on the token manager for external SAT acquisition and revocation.
- Tests validate both route-level and ASGI-level authentication behaviors.

```mermaid
graph LR
Config["Settings"] --> AdminGuard["require_bearer"]
Config --> McpRegistry["TokenRegistry"]
AdminGuard --> AdminRoutes["/admin/* Routes"]
McpRegistry --> McpGuard["McpAuthASGI"]
McpGuard --> McpServer["MCP Server App"]
AdminRoutes --> ForwardClient["ForwardClient"]
ForwardClient --> TokenManager["TokenManager"]
TokenManager --> QoderServices["Qoder OpenAPI + API"]
```

**Diagram sources**
- [config.py:8-48](file://b3-qoder-backend/src/b3_backend/config.py#L8-L48)
- [auth.py:8-22](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L8-L22)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)

**Section sources**
- [config.py:8-48](file://b3-qoder-backend/src/b3_backend/config.py#L8-L48)
- [auth.py:8-22](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L8-L22)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)

## Performance Considerations
- Constant-time token comparison avoids timing side channels but adds minimal overhead compared to network calls.
- In-memory SAT caching reduces upstream calls; refresh skew prevents thundering herds near expiry.
- Metadata-only persistence avoids storing sensitive token strings in the database.
- PAT mode eliminates all network overhead for local development by using tokens directly.
- For high-throughput deployments, consider:
  - Centralized secret management with fast retrieval.
  - Monitoring cache hit rates and upstream latency.
  - Rate limiting on token exchange endpoints.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

Common authentication errors and resolutions:

- Missing Authorization header
  - Symptom: 401 Unauthorized.
  - Cause: Request did not include `Authorization: Bearer <token>`.
  - Resolution: Include the correct bearer token for the target surface (`ADMIN_API_TOKEN` for `/admin/*`; workspace or identity token for `/mcp`).

- Wrong scheme
  - Symptom: 401 Unauthorized.
  - Cause: Using `Basic` or another scheme instead of `Bearer`.
  - Resolution: Ensure the header uses `Bearer`.

- Wrong token
  - Symptom: 401 Unauthorized.
  - Cause: Presented token does not match configured value.
  - Resolution: Verify the token value and environment configuration.

- Invalid MCP caller scope
  - Symptom: Tool invocation fails due to mismatched customer identity.
  - Cause: Identity token's external ID does not match provided arguments.
  - Resolution: Ensure tool arguments align with the caller's identity claims.

- Token expiration or upstream error
  - Symptom: Business operations fail with token-related errors.
  - Cause: SAT expired or upstream returned non-success status.
  - Resolution: Check token manager logs, settings TTL values, and upstream availability.

- **New**: PAT mode configuration errors
  - Symptom: Application startup fails with validation error.
  - Cause: `QODER_PAT` set in non-local environment or invalid token format.
  - Resolution: Ensure `environment=local` and PAT starts with `pt-`.

- **New**: PAT mode limitations
  - Symptom: Revocation operations fail with "PAT mode cannot revoke".
  - Cause: Attempting to revoke tokens in PAT mode.
  - Resolution: Switch to SA Key mode for production-like functionality.

Operational checks:
- Confirm `ADMIN_API_TOKEN` is set and meets minimum length requirements.
- Confirm MCP workspace and identity tokens are configured correctly.
- Monitor token manager cache invalidation and revocation events.
- **New**: Verify PAT mode is only used in local development environments.
- **New**: Check that SA Key takes precedence over PAT when both are configured.

**Section sources**
- [test_auth.py:34-51](file://b3-qoder-backend/tests/unit/test_auth.py#L34-L51)
- [test_files.py:156-181](file://b3-qoder-backend/tests/unit/test_files.py#L156-L181)
- [manager.py:83-90](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L83-L90)
- [manager.py:152-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L152-L179)
- [test_token_manager.py:205-261](file://b3-qoder-backend/tests/unit/test_token_manager.py#L205-L261)

## Conclusion
The HTTP API layer implements robust bearer token authentication:

- Administrative endpoints use a single static bearer token enforced by FastAPI dependencies.
- MCP endpoints support workspace and identity bearer tokens, resolving them into scoped authenticated contexts.
- External token lifecycles are managed securely through a token manager that caches SATs, persists only metadata, and supports revocation.
- Security best practices include constant-time comparisons, strict scheme enforcement, no default tokens, and minimal exposure of secrets.
- **New**: PAT authentication mode provides convenient local development capabilities while maintaining security boundaries.

For production deployments:
- Use strong, long-lived static tokens for admin and MCP surfaces.
- Configure appropriate TTL and refresh skew values.
- Enable host allowlists and DNS rebinding protection for public-facing MCP services.
- Monitor token usage, cache performance, and upstream errors.
- **New**: Reserve PAT mode exclusively for local development; use SA Key mode for all other environments.

[No sources needed since this section summarizes without analyzing specific files]
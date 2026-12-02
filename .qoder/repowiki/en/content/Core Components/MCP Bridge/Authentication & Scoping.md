# Authentication & Scoping

<cite>
**Referenced Files in This Document**
- [auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [test_auth.py](file://b3-qoder-backend/tests/unit/test_auth.py)
- [test_qoder_tokens.py](file://b3-qoder-backend/tests/contract/test_qoder_tokens.py)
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
This document explains how the MCP bridge authenticates callers and enforces customer isolation. It covers:
- The `McpAuthASGI` middleware that validates bearer tokens and attaches caller identity to the request scope.
- The `TokenRegistry` that maps static bearer tokens to workspace or identity scopes.
- The `_scoped_customer` function that binds identity-scoped calls to a customer and requires explicit scoping for workspace-scoped calls.
- How Qoder’s Vault static bearer tokens are used, including Administrator SAT-created workspace credentials and Identity SAT-created per-user credentials.
- Security considerations, credential validation flows, and common authentication errors.

The design ensures that identity-scoped calls cannot be hijacked by changing tool arguments, while workspace-scoped calls must explicitly name the target customer.

## Project Structure
The authentication and scoping logic is concentrated in the MCP bridge layer and supported by token management and configuration:

```mermaid
graph TB
Client["Qoder / MCP Client"] --> ASGI["McpAuthASGI<br/>Bearer guard"]
ASGI --> Registry["TokenRegistry<br/>workspace vs identity"]
ASGI --> Scope["scope['user']<br/>AuthenticatedUser"]
Scope --> Server["MCPServer tools<br/>_scoped_customer()"]
Server --> Business["BusinessClient<br/>external_id binding"]
Manager["TokenManager<br/>SAT issuance"] --> App["App composition<br/>build_app()"]
Config["Settings<br/>Vault tokens + SAT config"] --> Registry
Config --> Manager
```

**Diagram sources**
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [manager.py:50-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L125)
- [app.py:117-126](file://b3-qoder-backend/src/b3_backend/app.py#L117-L126)
- [config.py:33-44](file://b3-qoder-backend/src/b3_backend/config.py#L33-L44)

**Section sources**
- [auth.py:1-16](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L16)
- [server.py:1-14](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L14)
- [app.py:117-126](file://b3-qoder-backend/src/b3_backend/app.py#L117-L126)

## Core Components
- `CallerScope`: Represents whether a token is workspace-scoped or identity-scoped, and carries the external ID when applicable.
- `TokenRegistry`: Resolves an incoming Authorization header into a `CallerScope`. Uses constant-time comparison to avoid timing attacks.
- `McpAuthASGI`: Validates bearer tokens, rejects unauthorized requests with 401, and injects `scope["user"]` so downstream tools can read claims via `get_access_token()`.
- `_scoped_customer`: Enforces scoping rules inside tools: identity tokens bind to their `external_id`, workspace tokens require explicit `customer_id`.
- `TokenManager`: Issues and caches Qoder Service Account Tokens (SATs), including admin SATs and per-identity SATs, with revocation metadata persistence.

**Section sources**
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [manager.py:50-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L125)

## Architecture Overview
The MCP service is mounted under the main FastAPI app. Requests arrive at the MCP path, pass through `McpAuthASGI`, which resolves the bearer token against `TokenRegistry`. If valid, it sets `scope["user"]` with an `AccessToken` containing claims (`kind`, `external_id`). Tools then call `_scoped_customer(customer_id)` to resolve the effective customer before invoking business APIs.

```mermaid
sequenceDiagram
participant Client as "Qoder Client"
participant ASGI as "McpAuthASGI"
participant Registry as "TokenRegistry"
participant Server as "MCPServer tools"
participant Tool as "_scoped_customer()"
participant Biz as "BusinessClient"
Client->>ASGI : HTTP request with Authorization : Bearer <token>
ASGI->>Registry : resolve(Authorization)
Registry-->>ASGI : CallerScope(workspace|identity, external_id?)
alt Unauthorized
ASGI-->>Client : 401 unauthorized
else Authorized
ASGI->>Server : set scope["user"] = AuthenticatedUser(claims)
Server->>Tool : lookup_order(order_id, customer_id?)
Tool->>Tool : validate identity/workspace scoping
Tool->>Biz : call with resolved external_id
Biz-->>Tool : result or permission error
Tool-->>Server : structured content or tool error
Server-->>Client : response
end
```

**Diagram sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [business.py:33-50](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L50)

## Detailed Component Analysis

### McpAuthASGI Middleware
Responsibilities:
- Extract the Authorization header from HTTP requests.
- Use `TokenRegistry.resolve()` to determine if the token is workspace or identity scoped.
- Return 401 for missing or invalid tokens.
- Attach `scope["user"]` with an `AccessToken` containing:
  - `client_id`: external ID for identity tokens; "workspace" for workspace tokens.
  - `scopes`: e.g., `b3.workspace` or `b3.identity`.
  - `claims`: includes `kind` and `external_id`.

Security notes:
- Token comparison uses constant-time comparison to mitigate timing side channels.
- No default token: if no workspace or identity tokens are configured, all requests are rejected.

```mermaid
flowchart TD
Start(["HTTP Request"]) --> ReadHeader["Read Authorization header"]
ReadHeader --> Resolve["TokenRegistry.resolve()"]
Resolve --> Valid{"Valid token?"}
Valid --> |No| Reject["Return 401 unauthorized"]
Valid --> |Yes| BuildAccess["Build AccessToken with claims"]
BuildAccess --> SetUser["Set scope['user'] = AuthenticatedUser(access)"]
SetUser --> Next["Call next ASGI app"]
```

**Diagram sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)

**Section sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)

### TokenRegistry
Responsibilities:
- Map static bearer tokens to `CallerScope`.
- Support one workspace token and multiple identity tokens.
- Use constant-time comparison for both workspace and identity tokens.

Data model:
- Workspace token: kind="workspace", no external_id.
- Identity token: kind="identity", external_id bound to the user.

Configuration:
- Built from Settings: `mcp_workspace_token` and `mcp_identity_tokens`.

```mermaid
classDiagram
class TokenRegistry {
-string _workspace
-dict _identities
+resolve(authorization) CallerScope?
}
class CallerScope {
+string kind
+string token
+string? external_id
}
TokenRegistry --> CallerScope : "returns"
```

**Diagram sources**
- [auth.py:31-74](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L74)

**Section sources**
- [auth.py:31-74](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L74)
- [config.py:37-44](file://b3-qoder-backend/src/b3_backend/config.py#L37-L44)

### _scoped_customer Function
Responsibilities:
- Ensure tools always operate on a well-defined customer context.
- For identity-scoped tokens:
  - Require a non-empty `external_id` claim.
  - Reject any mismatching `customer_id` argument.
  - Return the bound `external_id`.
- For workspace-scoped tokens:
  - Require explicit `customer_id` parameter.
  - Return the provided `customer_id`.

Error handling:
- Returns tool errors for unauthenticated callers, missing identity binding, mismatched customer IDs, and missing workspace customer IDs.

```mermaid
flowchart TD
Entry(["Tool call with customer_id?"]) --> GetAccess["Get access token from scope"]
GetAccess --> HasAccess{"Access token present?"}
HasAccess --> |No| ErrorUnauth["Raise 'unauthenticated caller'"]
HasAccess --> |Yes| CheckKind["Check claims.kind"]
CheckKind --> IsIdentity{"kind == 'identity'?"}
IsIdentity --> |Yes| ValidateBound["Validate external_id claim"]
ValidateBound --> BoundOK{"external_id present?"}
BoundOK --> |No| ErrorNoBound["Raise 'identity credential has no bound customer'"]
BoundOK --> |Yes| MatchArg{"customer_id matches external_id?"}
MatchArg --> |No| ErrorMismatch["Raise 'customer_id does not match...'"]
MatchArg --> |Yes| ReturnBound["Return external_id"]
IsIdentity --> |No| Workspace["Workspace scope"]
Workspace --> NeedCid{"customer_id provided?"}
NeedCid --> |No| ErrorReqCid["Raise 'customer_id is required...'"]
NeedCid --> |Yes| ReturnCid["Return customer_id"]
```

**Diagram sources**
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)

**Section sources**
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)

### External ID Binding and Customer Isolation
- Identity-scoped calls:
  - The caller’s `external_id` comes from the authenticated token’s claims.
  - Any explicit `customer_id` argument must match the bound identity; otherwise, the call is rejected.
  - This prevents privilege escalation by altering tool parameters.
- Workspace-scoped calls:
  - There is no implicit caller identity; the caller must explicitly provide `customer_id`.
  - The resolved `customer_id` is passed to the business API as the authoritative scoping value.

Business layer enforcement:
- The `BusinessClient` always sends the resolved `external_id` to downstream APIs.
- Additional checks ensure responses belong to the calling customer, raising permission errors otherwise.

```mermaid
flowchart TD
Scoped["_scoped_customer()"] --> Identity{"Identity-scoped?"}
Identity --> |Yes| Bind["Bind to token.external_id"]
Identity --> |No| Explicit["Require explicit customer_id"]
Bind --> Pass["Pass external_id to BusinessClient"]
Explicit --> Pass
Pass --> BizCheck["BusinessClient verifies ownership"]
BizCheck --> Allowed{"Allowed?"}
Allowed --> |Yes| Success["Return data"]
Allowed --> |No| Deny["Raise PermissionDeniedError"]
```

**Diagram sources**
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business.py:33-50](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L50)

**Section sources**
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)

### Qoder Vault Integration and SAT Tokens
- Vault static bearer tokens:
  - Workspace token: shared service credential created by an Administrator SAT.
  - Identity tokens: per-end-user credentials created by an Identity SAT.
- SAT issuance:
  - Admin SAT: exchanged via OpenAPI endpoint with scope `qca.access forward.access`.
  - Identity SAT: issued per identity via Forward API.
- Caching and refresh:
  - Tokens are cached in memory with expiration skew to avoid thundering herds.
  - On 401 from upstream, cached tokens are invalidated to force re-issuance.
- Revocation:
  - Identity SAT revocation persists metadata (auth_token_id, timestamps) and clears cache entries.

```mermaid
sequenceDiagram
participant App as "App"
participant TM as "TokenManager"
participant Secrets as "SecretsProvider"
participant QOpenAPI as "Qoder OpenAPI"
participant QForward as "Qoder Forward"
App->>TM : admin_sat()
TM->>Secrets : get("QODER_SA_KEY")
TM->>QOpenAPI : POST /serviceToken/exchange
QOpenAPI-->>TM : {access_token, expires_in}
TM-->>App : cached admin SAT
App->>TM : identity_sat(identity_id)
TM->>Secrets : get("QODER_SA_KEY")
TM->>QForward : POST /identities/{id}/service_account_tokens
QForward-->>TM : {access_token, auth_token_id, expires_in}
TM->>TM : persist metadata (auth_token_id, timestamps)
TM-->>App : cached identity SAT
```

**Diagram sources**
- [manager.py:66-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L125)
- [app.py:86-102](file://b3-qoder-backend/src/b3_backend/app.py#L86-L102)

**Section sources**
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)
- [app.py:86-102](file://b3-qoder-backend/src/b3_backend/app.py#L86-L102)
- [config.py:24-31](file://b3-qoder-backend/src/b3_backend/config.py#L24-L31)

## Dependency Analysis
Key dependencies and relationships:
- `McpAuthASGI` depends on `TokenRegistry` and sets `scope["user"]` for downstream middleware.
- `MCPServer` tools depend on `get_access_token()` to read claims and enforce scoping.
- `BusinessClient` depends on the resolved `external_id` to enforce customer isolation.
- `TokenManager` depends on `SecretsProvider` and settings to issue and cache SATs.
- `app.py` composes these components and mounts the MCP app under `/mcp`.

```mermaid
graph LR
McpAuth["McpAuthASGI"] --> Registry["TokenRegistry"]
McpAuth --> Scope["scope['user']"]
Server["MCPServer tools"] --> Scoped["_scoped_customer()"]
Scoped --> Biz["BusinessClient"]
App["app.run/build_app"] --> McpAuth
App --> Manager["TokenManager"]
Manager --> Secrets["SecretsProvider"]
Manager --> Settings["Settings"]
```

**Diagram sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [manager.py:50-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L125)
- [app.py:117-126](file://b3-qoder-backend/src/b3_backend/app.py#L117-L126)

**Section sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [manager.py:50-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L125)
- [app.py:117-126](file://b3-qoder-backend/src/b3_backend/app.py#L117-L126)

## Performance Considerations
- Constant-time comparisons:
  - Both workspace and identity token comparisons use constant-time algorithms to prevent timing-based leakage.
- Token caching:
  - SATs are cached in process memory with refresh skew to reduce upstream load and latency spikes.
- Stateless MCP:
  - MCP server runs stateless HTTP mode, ensuring each request executes within its own task context, allowing caller context propagation without shared mutable state.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common authentication and scoping errors:
- 401 unauthorized:
  - Missing or invalid Authorization header.
  - Wrong scheme (must be Bearer).
  - No configured tokens (safe default denies all).
- Unauthenticated caller:
  - Tool execution without a valid access token in scope.
- Identity credential has no bound customer:
  - Identity token missing or malformed `external_id` claim.
- Mismatched customer_id:
  - Identity-scoped call with a `customer_id` argument that does not match the token’s `external_id`.
- Missing customer_id for workspace calls:
  - Workspace-scoped call without an explicit `customer_id`.
- Permission denied:
  - Downstream business API returned 403 or ownership mismatch.

Diagnostics:
- Verify Vault static bearer tokens are correctly configured in Settings (`mcp_workspace_token`, `mcp_identity_tokens`).
- Confirm SAT issuance endpoints respond successfully and return expected fields.
- Check that `allowed_hosts` is configured when deploying behind public domains to enable DNS rebinding protection.

**Section sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business.py:33-50](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L50)
- [test_auth.py:34-51](file://b3-qoder-backend/tests/unit/test_auth.py#L34-L51)

## Conclusion
The MCP bridge enforces strong caller identity and customer isolation:
- Identity-scoped tokens bind to a specific customer via `external_id`; mismatches are rejected.
- Workspace-scoped tokens require explicit `customer_id` to prevent accidental cross-customer access.
- Static bearer tokens from Qoder’s Vault are validated using constant-time comparisons and injected into the request scope.
- SAT issuance and caching minimize overhead while maintaining security and auditability.
- Business-layer checks add another layer of isolation, ensuring downstream resources are owned by the intended customer.

[No sources needed since this section summarizes without analyzing specific files]
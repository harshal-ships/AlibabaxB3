# Token Management & Security

<cite>
**Referenced Files in This Document**
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [base.py](file://b3-qoder-backend/src/b3_backend/secrets/base.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [mcp_auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [test_token_manager.py](file://b3-qoder-backend/tests/unit/test_token_manager.py)
- [test_token_revoke.py](file://b3-qoder-backend/tests/unit/test_token_revoke.py)
- [test_config.py](file://b3-qoder-backend/tests/unit/test_config.py)
</cite>

## Update Summary
**Changes Made**
- Added comprehensive documentation for Personal Access Token (PAT) authentication mode
- Updated token lifecycle management to include PAT fallback mechanism
- Enhanced security considerations section with local-only PAT usage guidelines
- Added new authentication flow diagrams showing PAT vs SA Key decision logic
- Updated configuration validation documentation to include PAT prefix and environment restrictions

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
This document explains the token management and security infrastructure for Service Account Tokens (SATs), Personal Access Tokens (PATs), secret management, authentication flows, token validation, revocation handling, and production security best practices. The system supports two authentication modes: traditional SAT-based authentication using Service Account Keys, and a simplified PAT mode for local development that bypasses token exchange and issuance endpoints. It focuses on how the system acquires, caches, refreshes, uses, and revokes tokens while keeping sensitive values out of persistent storage.

## Project Structure
The token and security subsystem spans several modules:
- Token lifecycle and caching are implemented in the token manager with dual-mode support (SAT and PAT).
- Secrets are abstracted through a provider interface with an environment-based implementation.
- Configuration validates and constrains token-related settings including PAT prefix validation and environment restrictions.
- The forward client consumes identity-scoped SATs to call external services.
- HTTP and MCP authentication layers validate incoming bearer tokens.
- Database models persist only token metadata for auditability.

```mermaid
graph TB
subgraph "Token Lifecycle"
TM["TokenManager<br/>Dual Mode: SAT + PAT"]
DB["IssuedToken Metadata"]
end
subgraph "Authentication Modes"
SAK["Service Account Key<br/>(Production)"]
PAT["Personal Access Token<br/>(Local Dev Only)"]
end
subgraph "Secrets"
SP["SecretsProvider Interface"]
ENV["EnvSecretsProvider"]
end
subgraph "Configuration"
CFG["Settings<br/>TTL, Skew, URLs, PAT Validation"]
end
subgraph "External API Client"
FC["ForwardClient<br/>Bearer SAT/PAT usage"]
end
subgraph "Authentication Layers"
HTTP_AUTH["HTTP Bearer Guard"]
MCP_AUTH["MCP Bearer Registry"]
end
TM --> SP
TM --> CFG
TM --> DB
TM --> SAK
TM --> PAT
FC --> TM
HTTP_AUTH --> CFG
MCP_AUTH --> CFG
```

**Diagram sources**
- [manager.py:11-14](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L11-L14)
- [manager.py:77-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L77-L88)
- [config.py:25-28](file://b3-qoder-backend/src/b3_backend/config.py#L25-L28)
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [client.py:76-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L130)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)

**Section sources**
- [manager.py:1-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L225)
- [base.py:1-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L1-L12)
- [env.py:1-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L1-L20)
- [config.py:1-123](file://b3-qoder-backend/src/b3_backend/config.py#L1-L123)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [client.py:1-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L271)
- [auth.py:1-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L1-L42)
- [mcp_auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)

## Core Components
- TokenManager: Dual-mode token manager supporting both Service Account Key (SAT) and Personal Access Token (PAT) authentication. Acquires administrator and per-identity SATs, caches them with skew-based early refresh, persists metadata, supports invalidation and revocation. In PAT mode, provides direct access without token exchange or issuance.
- SecretsProvider interface and EnvSecretsProvider: Abstract secret retrieval; environment implementation reads from overrides and process environment.
- Settings: Validates and constrains token TTL, refresh skew, base URLs, required admin/MCP tokens, and PAT-specific validations including 'pt-' prefix requirement and local-only environment restriction.
- ForwardClient: Uses identity-scoped SATs to call Qoder APIs, handles retries, idempotency keys, and automatic auth refresh on 401.
- HTTP and MCP Authentication: Validate incoming bearer tokens using constant-time comparison and registry or settings-backed configuration.
- IssuedToken model: Stores token metadata (IDs, timestamps, revocation state) without storing the actual token string.

**Section sources**
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [config.py:8-123](file://b3-qoder-backend/src/b3_backend/config.py#L8-L123)
- [client.py:76-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L130)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

## Architecture Overview
The system separates concerns between token acquisition/caching, secret retrieval, configuration validation, API usage, and inbound authentication. It now supports dual authentication modes with automatic fallback from SAT to PAT when Service Account Key is unavailable in local development environments.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant FC as "ForwardClient"
participant TM as "TokenManager"
participant SP as "SecretsProvider"
participant QODER as "Qoder API"
participant DB as "Database"
Note over TM : Check for PAT mode
alt PAT Mode Available
TM->>TM : Use PAT directly (no network calls)
else SA Key Available
TM->>SP : get("QODER_SA_KEY")
SP-->>TM : SA Key
TM->>QODER : POST /identities/{id}/service_account_tokens
QODER-->>TM : {access_token, auth_token_id, expires_in}
TM->>DB : Persist metadata (no token string)
end
Caller->>FC : Request with identity_id
FC->>TM : identity_sat(identity_id)
TM-->>FC : access_token or PAT
FC->>QODER : Call with Authorization : Bearer <token>
Note over FC,QODER : On 401, FC refreshes token once
```

**Diagram sources**
- [manager.py:77-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L77-L88)
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)
- [client.py:97-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L130)
- [manager.py:92-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L92-L125)
- [manager.py:127-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L127-L142)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)

## Detailed Component Analysis

### Dual Authentication Mode Support
The TokenManager now supports two authentication modes:

**Service Account Key (SAT) Mode - Production:**
- Uses Service Account Key to exchange for Administrator SAT via OpenAPI endpoint
- Issues per-identity SATs via Forward endpoint
- Maintains per-identity isolation and metadata tracking
- Supports token revocation

**Personal Access Token (PAT) Mode - Local Development:**
- Directly uses PAT as bearer token without any network calls
- No per-identity isolation (shared credential across all identities)
- No metadata persistence or token issuance
- Revocation not supported (returns error)

Key behaviors:
- **Automatic Fallback**: When QODER_SA_KEY is unavailable and environment is "local", automatically falls back to PAT mode
- **Precedence**: Service Account Key always takes precedence over PAT when both are available
- **Security Warnings**: Logs warnings when PAT mode is active due to disabled isolation
- **Validation**: PAT must start with 'pt-' prefix and can only be used in local environment

```mermaid
flowchart TD
Start(["Request Token"]) --> CheckSAKey{"QODER_SA_KEY available?"}
CheckSAKey --> |No| CheckPAT{"PAT available & environment=local?"}
CheckPAT --> |Yes| UsePAT["Use PAT directly<br/>(no network calls)"]
CheckPAT --> |No| RaiseError["Raise SecretNotFoundError"]
CheckSAKey --> |Yes| UseSAKey["Use SA Key flow<br/>(exchange + issuance)"]
UsePAT --> WarnIsolation["Log warning:<br/>isolation disabled"]
WarnIsolation --> ReturnPAT["Return PAT"]
UseSAKey --> ExchangeAdmin["Exchange for Admin SAT"]
ExchangeAdmin --> IssueIdentity["Issue Identity SAT"]
IssueIdentity --> CacheMetadata["Cache + Persist Metadata"]
CacheMetadata --> ReturnSAT["Return SAT"]
```

**Diagram sources**
- [manager.py:77-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L77-L88)
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)
- [manager.py:200-205](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L200-L205)

**Section sources**
- [manager.py:11-14](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L11-L14)
- [manager.py:77-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L77-L88)
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)
- [manager.py:200-205](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L200-L205)
- [test_token_manager.py:205-261](file://b3-qoder-backend/tests/unit/test_token_manager.py#L205-L261)

### Service Account Token Lifecycle
TokenManager manages two categories of tokens in SAT mode:
- Administrator SAT: Used to exchange for higher privileges via OpenAPI endpoint.
- Identity SAT: Per-identity tokens used by ForwardClient to call Qoder APIs.

Key behaviors:
- Caching: Tokens are cached in memory until near expiry based on configured skew.
- Early refresh: If current time is within skew seconds of expiry, a new token is issued.
- Concurrency safety: An async lock prevents concurrent re-issuance.
- Metadata persistence: Only non-sensitive metadata is persisted to the database.
- Invalidation: Forcing cache eviction triggers re-issuance on next use.
- Revocation: Calls the revoke endpoint and updates metadata and cache.

```mermaid
flowchart TD
Start(["Request SAT"]) --> CheckCache["Check cached token<br/>and refresh skew"]
CheckCache --> Cached{"Valid and not near expiry?"}
Cached --> |Yes| ReturnCached["Return cached token"]
Cached --> |No| GetSAKey["Retrieve SA Key from SecretsProvider"]
GetSAKey --> IssueToken["Issue token via Qoder API"]
IssueToken --> ParseExpiry["Parse expires_in or fallback TTL"]
ParseExpiry --> CacheToken["Cache token + metadata"]
CacheToken --> PersistMeta["Persist metadata only"]
PersistMeta --> ReturnNew["Return new token"]
```

**Diagram sources**
- [manager.py:66-90](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L90)
- [manager.py:92-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L92-L125)
- [manager.py:127-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L127-L142)

**Section sources**
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)
- [test_token_manager.py:30-103](file://b3-qoder-backend/tests/unit/test_token_manager.py#L30-L103)

### Automatic Refresh and Caching Strategy
- Skew-based refresh: Tokens are refreshed when the remaining lifetime is less than `sat_refresh_skew_seconds`.
- TTL constraints: `sat_ttl_seconds` must be between 1 and 43200 seconds.
- Admin vs Identity: Both paths use the same skew logic but different endpoints and scopes.
- Concurrency protection: Async lock ensures single issuance path per operation.
- PAT mode bypass: No caching or refresh needed since PAT is used directly.

```mermaid
flowchart TD
Now["Current time"] --> Compare["Compare now vs expires_at - skew"]
Compare --> Safe{"Safe to use?"}
Safe --> |Yes| Use["Use cached token"]
Safe --> |No| Reissue["Re-issue token"]
```

**Diagram sources**
- [manager.py:66-90](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L90)
- [manager.py:92-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L92-L125)
- [config.py:29-30](file://b3-qoder-backend/src/b3_backend/config.py#L29-L30)

**Section sources**
- [manager.py:66-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L125)
- [config.py:29-30](file://b3-qoder-backend/src/b3_backend/config.py#L29-L30)
- [test_token_manager.py:49-62](file://b3-qoder-backend/tests/unit/test_token_manager.py#L49-L62)

### Secure Storage Mechanisms
- Process-memory-only tokens: Actual SAT strings are never persisted.
- Metadata-only persistence: Database stores `auth_token_id`, `identity_id`, timestamps, and revocation status.
- Secret abstraction: SecretsProvider hides backend details; EnvSecretsProvider reads from environment variables.
- PAT mode security: PAT is stored in memory only during runtime, never persisted.

```mermaid
erDiagram
ISSUED_TOKENS {
string auth_token_id PK
string identity_id
datetime issued_at
datetime expires_at
datetime revoked_at
}
```

**Diagram sources**
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [manager.py:168-184](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L168-L184)

**Section sources**
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [manager.py:168-184](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L168-L184)
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

### Secret Management Abstraction
- SecretsProvider protocol defines an asynchronous `get(name)` method returning a string or raising `SecretNotFoundError`.
- EnvSecretsProvider supports explicit overrides and falls back to process environment variables.
- Missing secrets raise a specific exception type for clear error signaling.

```mermaid
classDiagram
class SecretsProvider {
<<protocol>>
+get(name) str
}
class EnvSecretsProvider {
-_overrides dict
+get(name) str
}
SecretsProvider <|.. EnvSecretsProvider : "implements"
```

**Diagram sources**
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)

**Section sources**
- [base.py:1-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L1-L12)
- [env.py:1-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L1-L20)

### Configuration Validation and PAT Security
Enhanced configuration validation ensures secure PAT usage:

**PAT Validation Rules:**
- Must start with 'pt-' prefix to distinguish from other token types
- Can only be used in 'local' environment (development/testing)
- Empty PAT values are treated as unset
- Service Account Key always takes precedence over PAT

**Environment Restrictions:**
- PAT rejected in staging/prod environments with clear error messages
- Local environment allows PAT as fallback when SA Key is unavailable
- Proper error handling for missing credentials

```mermaid
flowchart TD
SetPAT["Set QODER_PAT"] --> ValidatePrefix{"Starts with 'pt-'?"}
ValidatePrefix --> |No| ErrorPrefix["ValidationError: pt- prefix required"]
ValidatePrefix --> |Yes| CheckEnv{"Environment = 'local'?"}
CheckEnv --> |No| ErrorEnv["ValidationError: PAT is local-only"]
CheckEnv --> |Yes| AcceptPAT["Accept PAT for local dev"]
```

**Diagram sources**
- [config.py:95-117](file://b3-qoder-backend/src/b3_backend/config.py#L95-L117)

**Section sources**
- [config.py:25-28](file://b3-qoder-backend/src/b3_backend/config.py#L25-L28)
- [config.py:95-117](file://b3-qoder-backend/src/b3_backend/config.py#L95-L117)
- [test_config.py:38-84](file://b3-qoder-backend/tests/unit/test_config.py#L38-L84)

### Authentication Flow for External Services
ForwardClient integrates with TokenManager to obtain identity-scoped SATs or PATs and attach them to requests:
- Requests include `Authorization: Bearer <token>`.
- Idempotency keys are supported for safe retries.
- On 401, the client refreshes the token once and retries with the same idempotency key.
- Retry/backoff applies to rate limiting (429) and server errors (5xx).
- PAT mode bypasses all network calls for token acquisition.

```mermaid
sequenceDiagram
participant FC as "ForwardClient"
participant TM as "TokenManager"
participant Q as "Qoder API"
Note over TM : Check authentication mode
alt PAT Mode
TM->>TM : Return PAT directly
else SA Key Mode
TM->>Q : Exchange/Issue tokens
Q-->>TM : Return SAT
end
FC->>TM : identity_sat(identity_id)
TM-->>FC : access_token or PAT
FC->>Q : Request with Bearer token
alt 401 Unauthorized
FC->>TM : invalidate(identity_id)
FC->>TM : identity_sat(identity_id)
FC->>Q : Retry request with new token
else 429/5xx
FC->>FC : Backoff retry
FC->>Q : Retry request
end
```

**Diagram sources**
- [client.py:97-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L130)
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)

**Section sources**
- [client.py:76-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L130)
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)

### Token Validation and Revocation Handling
- Token validation at inbound boundaries:
  - HTTP layer validates bearer tokens against a configured admin token using constant-time comparison.
  - MCP layer resolves static bearer tokens into caller scope (workspace or identity) and injects authenticated user context.
- Revocation flow:
  - TokenManager calls the revoke endpoint with reason.
  - Successful revocation evicts matching cached tokens and marks metadata as revoked.
  - Failure raises an error and leaves metadata unchanged.
  - PAT mode explicitly rejects revocation attempts with clear error message.

```mermaid
flowchart TD
RevokeStart["Revoke(auth_token_id, reason)"] --> CheckMode{"PAT mode?"}
CheckMode --> |Yes| RejectPAT["Reject: PAT mode cannot revoke"]
CheckMode --> |No| GetSAKey["Get SA Key"]
GetSAKey --> CallRevoke["POST /service_account_tokens/{id}/revoke"]
CallRevoke --> Success{"Success (200/201/204)?"}
Success --> |Yes| EvictCache["Evict cached tokens with matching ID"]
EvictCache --> MarkRevoked["Mark metadata revoked_at"]
MarkRevoked --> RevokeEnd(["Done"])
Success --> |No| RaiseError["Raise TokenError"]
```

**Diagram sources**
- [manager.py:193-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L193-L225)
- [test_token_revoke.py:21-49](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L21-L49)

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [manager.py:193-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L193-L225)
- [test_token_revoke.py:21-67](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L21-L67)

### Practical Examples
- Token acquisition:
  - Administrator SAT: Exchange SA Key for admin token via OpenAPI endpoint.
  - Identity SAT: Issue per-identity token via Forward endpoint using SA Key.
  - PAT Mode: Direct use of PAT without any network calls when SA Key is unavailable.
- Usage in API calls:
  - ForwardClient attaches Bearer token to all requests and handles 401 refresh.
  - PAT mode bypasses all token acquisition network calls.
- Error handling:
  - TokenError raised on exchange failures, missing fields, or revocation failures.
  - PAT mode revocation attempts raise TokenError with specific message.
  - ForwardError subclasses represent session/busy/budget errors.

**Section sources**
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)
- [manager.py:200-205](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L200-L205)
- [client.py:97-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L130)
- [test_token_manager.py:205-261](file://b3-qoder-backend/tests/unit/test_token_manager.py#L205-L261)
- [test_token_revoke.py:21-67](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L21-L67)

## Dependency Analysis
The following diagram shows how components depend on each other with dual authentication mode support:

```mermaid
graph LR
CFG["Settings<br/>PAT Validation"] --> TM["TokenManager<br/>Dual Mode"]
SP["SecretsProvider"] --> TM
TM --> DB["IssuedToken Model"]
TM --> FC["ForwardClient"]
SAK["Service Account Key"] --> TM
PAT["Personal Access Token"] --> TM
HTTP_AUTH["HTTP Auth"] --> CFG
MCP_AUTH["MCP Auth"] --> CFG
```

**Diagram sources**
- [config.py:25-28](file://b3-qoder-backend/src/b3_backend/config.py#L25-L28)
- [config.py:95-117](file://b3-qoder-backend/src/b3_backend/config.py#L95-L117)
- [manager.py:77-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L77-L88)
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [client.py:76-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L130)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)

**Section sources**
- [config.py:25-28](file://b3-qoder-backend/src/b3_backend/config.py#L25-L28)
- [config.py:95-117](file://b3-qoder-backend/src/b3_backend/config.py#L95-L117)
- [manager.py:77-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L77-L88)
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)
- [client.py:76-130](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L130)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)

## Performance Considerations
- Memory-only token storage reduces I/O overhead and avoids exposing secrets in logs or backups.
- Skew-based refresh minimizes unnecessary network calls while preventing expired-token usage.
- Async lock prevents thundering herd during token refresh.
- ForwardClient's retry/backoff strategy improves resilience under transient failures.
- Constant-time comparisons prevent timing attacks on token validation.
- PAT mode eliminates network overhead for token acquisition in local development.

## Troubleshooting Guide
Common issues and resolutions:
- Missing secrets:
  - Ensure environment variables or overrides provide required keys like `QODER_SA_KEY`.
  - EnvSecretsProvider raises `SecretNotFoundError` if absent.
- PAT configuration errors:
  - Ensure PAT starts with 'pt-' prefix.
  - Verify environment is set to 'local' for PAT usage.
  - Check that PAT is not accidentally set in staging/prod environments.
- Token exchange failures:
  - Invalid SA Key or upstream errors raise `TokenError`; check HTTP status and response structure.
- 401 responses:
  - ForwardClient automatically refreshes the token once; verify that invalidation is triggered.
- Revocation failures:
  - Non-successful HTTP codes raise `TokenError`; metadata remains unmodified.
  - PAT mode revocation attempts are rejected with specific error message.
- Configuration validation:
  - Admin token length and SAT TTL bounds are enforced; adjust settings accordingly.
  - PAT validation requires proper prefix and environment settings.

**Section sources**
- [env.py:16-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L16-L20)
- [manager.py:83-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L83-L88)
- [manager.py:98-105](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L98-L105)
- [manager.py:135-142](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L135-L142)
- [manager.py:200-205](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L200-L205)
- [config.py:95-117](file://b3-qoder-backend/src/b3_backend/config.py#L95-L117)
- [config.py:59-71](file://b3-qoder-backend/src/b3_backend/config.py#L59-L71)

## Conclusion
The token management and security infrastructure provides robust lifecycle control for Service Account Tokens, enhanced support for Personal Access Tokens in local development, secure secret handling, and strong authentication boundaries. By supporting dual authentication modes with automatic fallback, caching tokens with skew-based refresh, persisting only metadata, and enforcing strict configuration validation, the system balances performance and security across different deployment environments. Production deployments should adopt secure secret backends, enforce short TTLs, rotate credentials regularly, monitor revocation events, and ensure PAT is only used in local development environments.

## Appendices

### Security Best Practices
- Never log or store SAT or PAT strings; persist only metadata.
- Use environment-based or vault-backed secret providers; avoid hardcoding secrets.
- Enforce minimum admin token length and bounded SAT TTLs.
- Rotate workspace and identity tokens regularly; revoke compromised tokens immediately.
- Validate inbound bearer tokens with constant-time comparison.
- Restrict allowed hosts for MCP services to mitigate DNS rebinding.
- **PAT Security**: Always use PAT only in local development environments; never deploy PAT to staging/prod.
- **Environment Isolation**: Ensure proper environment separation to prevent accidental PAT usage in production.
- **Credential Precedence**: Service Account Key always takes precedence over PAT when both are available.

**Section sources**
- [manager.py:83-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L83-L88)
- [manager.py:168-184](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L168-L184)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [config.py:95-117](file://b3-qoder-backend/src/b3_backend/config.py#L95-L117)
- [config.py:59-71](file://b3-qoder-backend/src/b3_backend/config.py#L59-L71)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [mcp_auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)

### PAT Mode Limitations and Considerations
- **No Per-Identity Isolation**: All callers share the same PAT credential.
- **No Metadata Tracking**: No database records for PAT usage.
- **No Revocation Support**: PAT mode cannot revoke tokens.
- **Development Only**: PAT is strictly for local development and testing.
- **Automatic Warning System**: Logs warnings when PAT mode is active to alert developers.

**Section sources**
- [manager.py:83-88](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L83-L88)
- [manager.py:139-141](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L139-L141)
- [manager.py:200-205](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L200-L205)
- [test_token_manager.py:212-226](file://b3-qoder-backend/tests/unit/test_token_manager.py#L212-L226)
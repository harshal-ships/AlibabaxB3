# Security Considerations

<cite>
**Referenced Files in This Document**
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [base.py](file://b3-qoder-backend/src/b3_backend/secrets/base.py)
- [env.py](file://b3-qoder-backend/src/b3_backend/secrets/env.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [test_token_manager.py](file://b3-qoder-backend/tests/unit/test_token_manager.py)
- [test_auth.py](file://b3-qoder-backend/tests/unit/test_auth.py)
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
This document provides security-focused documentation for the B3 Networks Qoder Integration Backend. It explains how authentication and authorization are implemented, how Service Account Tokens (SATs) are issued, cached, and revoked, how secrets are loaded, and how data is protected during processing and transit. It also covers API security practices, threat modeling considerations, compliance and audit logging expectations, incident response guidance, penetration testing focus areas, and security code review recommendations.

The backend exposes:
- A FastAPI HTTP server with a health endpoint and an admin API guarded by a static bearer token.
- An optional MCP bridge that authenticates requests using workspace or identity tokens.
- Outbound integration to Qoder APIs for template management, identity management, session lifecycle, file uploads, and event streaming.
- In-memory SAT caching with metadata persistence for revocation tracking.

## Project Structure
Security-relevant modules are organized by responsibility:
- Application composition and server lifecycle: `app.py`
- Configuration and secret-sensitive settings: `config.py`
- Admin API authentication guard: `http_api/auth.py`
- Admin API endpoints: `http_api/admin.py`
- Token lifecycle and caching: `tokens/manager.py`
- Secrets provider abstraction and environment implementation: `secrets/base.py`, `secrets/env.py`
- Database models including token metadata: `store/models.py`
- Qoder Forward client with retry and auth refresh: `forward/client.py`
- MCP bridge authentication and caller scope resolution: `mcp_bridge/auth.py`

```mermaid
graph TB
Client["External Client"] --> AdminRouter["Admin Router<br/>BearerGuard"]
Client --> McpApp["MCP Bridge App<br/>Workspace/Identity Auth"]
AdminRouter --> App["FastAPI App<br/>Health + Admin Routes"]
McpApp --> App
App --> TokenManager["TokenManager<br/>SAT Cache + Metadata"]
App --> ForwardClient["ForwardClient<br/>Qoder Forward API"]
TokenManager --> SecretsProvider["SecretsProvider<br/>EnvSecretsProvider"]
TokenManager --> Database["Database<br/>IssuedToken Metadata"]
ForwardClient --> QoderAPI["Qoder OpenAPI / Forward API"]
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

**Section sources**
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)
- [config.py:1-77](file://b3-qoder-backend/src/b3_backend/config.py#L1-L77)

## Core Components
This section summarizes the primary security components and their responsibilities.

- Admin API bearer guard: Validates a static bearer token using constant-time comparison and rejects unauthorized requests.
- MCP bridge bearer guard: Resolves workspace vs identity tokens and binds caller context to the request scope.
- Token manager: Issues administrator and per-identity SATs, caches them with refresh skew, persists only metadata, and supports revocation.
- Secrets provider: Loads secrets from environment variables with explicit overrides for local development.
- Forward client: Calls Qoder APIs with proper headers, retries transient errors, and refreshes identity tokens on 401.
- Settings: Enforces required configuration, minimum token length, and SAT TTL bounds.

Key security properties:
- No default admin token; validation enforces a minimum length.
- Constant-time comparisons prevent timing attacks on token checks.
- SAT strings remain in process memory; only non-secret metadata is persisted.
- Identity SAT issuance uses the SA key directly rather than reusing the administrator SAT.
- File upload size limits protect against resource exhaustion.

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [manager.py:24-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L24-L179)
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [config.py:52-71](file://b3-qoder-backend/src/b3_backend/config.py#L52-L71)

## Architecture Overview
The runtime composes services under a single process with one shared HTTP client and a controlled shutdown path. The FastAPI app mounts the MCP sub-app when business API support is enabled. Admin routes require a bearer token via route dependencies, while mounted sub-apps use ASGI middleware to enforce authentication.

```mermaid
sequenceDiagram
participant Client as "Client"
participant FastAPI as "FastAPI App"
participant Admin as "Admin Router"
participant Guard as "BearerAuthASGI"
participant MCPServer as "MCP Bridge"
participant TM as "TokenManager"
participant FC as "ForwardClient"
participant Qoder as "Qoder API"
Client->>FastAPI : GET /healthz
FastAPI-->>Client : {"status" : "ok"}
Client->>FastAPI : POST /admin/*
FastAPI->>Admin : Route dependency require_bearer()
Admin-->>Client : 401 or Endpoint Response
Client->>MCPServer : Request with Authorization
MCPServer->>Guard : Check workspace/identity token
Guard-->>MCPServer : Unauthorized or Scope-bound Request
Admin->>TM : admin_sat() / identity_sat(identity_id)
TM->>Qoder : Exchange / Issue SAT
Qoder-->>TM : access_token (+ auth_token_id)
TM-->>Admin : Cached SAT
Admin->>FC : create_session / upload_file / submit_event
FC->>Qoder : Forward API calls with Bearer SAT
Qoder-->>FC : Success / Retryable Error / 401
FC->>TM : invalidate(identity_id) on 401
```

**Diagram sources**
- [app.py:39-175](file://b3-qoder-backend/src/b3_backend/app.py#L39-L175)
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [manager.py:66-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L179)
- [client.py:97-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L244)

## Detailed Component Analysis

### Authentication Mechanisms

#### Admin API Bearer Guard
- Uses a static bearer token configured via settings.
- Compares presented tokens using constant-time comparison to mitigate timing attacks.
- Rejects missing, wrong, or non-Bearer schemes with 401 responses.
- Provides both a FastAPI dependency and an ASGI wrapper for mounted sub-apps.

```mermaid
flowchart TD
Start(["Request Received"]) --> ReadHeader["Read Authorization Header"]
ReadHeader --> SchemeCheck{"Scheme == 'Bearer'?"}
SchemeCheck --> |No| Reject["Return 401 Unauthorized"]
SchemeCheck --> |Yes| Compare["Constant-Time Compare Token"]
Compare --> Match{"Token Matches Configured Secret?"}
Match --> |No| Reject
Match --> |Yes| Allow["Proceed to Handler"]
```

**Diagram sources**
- [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)
- [auth.py:28-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L28-L42)

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [config.py:59-64](file://b3-qoder-backend/src/b3_backend/config.py#L59-L64)

#### MCP Bridge Authentication
- Supports two caller scopes:
  - Workspace: shared service credential used across workspaces.
  - Identity: per-end-user credential bound to an external ID.
- Resolves the presented bearer token against a registry of known tokens.
- Binds caller information into the request scope so downstream tools can enforce per-customer isolation.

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
+string external_id
}
class McpAuthASGI {
-ASGIApp _app
-TokenRegistry _registry
+__call__(scope, receive, send)
}
TokenRegistry --> CallerScope : "returns"
McpAuthASGI --> TokenRegistry : "uses"
```

**Diagram sources**
- [auth.py:31-74](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L74)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)

**Section sources**
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)

### Service Account Token Lifecycle

#### Administrator SAT
- Obtained by exchanging the SA key at the OpenAPI exchange endpoint with a defined scope and TTL.
- Cached in process memory with a refresh skew to avoid last-minute expiry.
- Protected by an async lock to prevent concurrent re-issuance.

#### Per-Identity SAT
- Issued using the SA key directly against the Forward API for a specific identity.
- Returns an access token and an auth token ID used for revocation.
- Caches per identity with refresh skew and persists only metadata such as IDs and timestamps.

```mermaid
flowchart TD
Start(["SAT Request"]) --> CheckCache["Check Cached Token<br/>and Refresh Skew"]
CheckCache --> Hit{"Cache Valid?"}
Hit --> |Yes| ReturnCached["Return Cached Token"]
Hit --> |No| LoadSA["Load SA Key from SecretsProvider"]
LoadSA --> Exchange["Exchange / Issue SAT"]
Exchange --> ValidateResp{"Response Valid?"}
ValidateResp --> |No| RaiseError["Raise TokenError"]
ValidateResp --> |Yes| ParseExpiry["Parse Expiry or Use TTL"]
ParseExpiry --> PersistMeta["Persist Metadata Only"]
PersistMeta --> UpdateCache["Update In-Memory Cache"]
UpdateCache --> ReturnNew["Return New Token"]
```

**Diagram sources**
- [manager.py:66-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L125)
- [manager.py:127-143](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L127-L143)

**Section sources**
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)

### Secure Token Storage and Caching
- SAT strings are stored only in process memory.
- Metadata persisted includes:
  - `auth_token_id`
  - `identity_id`
  - `issued_at`
  - `expires_at`
  - `revoked_at`
- Revocation updates the database record and removes the corresponding cache entry.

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

**Section sources**
- [manager.py:127-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L127-L179)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

### Secrets Management
- `EnvSecretsProvider` loads secrets from environment variables, with explicit overrides injected by the application startup.
- Missing or empty secrets raise a dedicated error type.
- Sensitive values such as the SA key and admin token are handled through `SecretStr` in settings.

```mermaid
flowchart TD
Start(["Get Secret"]) --> Overrides["Check Explicit Overrides"]
Overrides --> Env["Check Environment Variable"]
Env --> Found{"Value Present?"}
Found --> |No| RaiseError["Raise SecretNotFoundError"]
Found --> |Yes| Return["Return Secret Value"]
```

**Diagram sources**
- [env.py:6-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L6-L20)
- [base.py:4-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L4-L12)

**Section sources**
- [env.py:1-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L1-L20)
- [base.py:1-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L1-L12)
- [config.py:8-47](file://b3-qoder-backend/src/b3_backend/config.py#L8-L47)

### Data Protection Measures

#### Encryption in Transit
- All outbound calls to Qoder APIs use HTTPS URLs configured in settings.
- The MCP bridge and admin API run behind FastAPI/Starlette, which typically operate over TLS at the edge; ensure deployment terminates TLS at a trusted proxy or load balancer.

#### Input Validation
- Admin API validates presence of required configuration before template bootstrap.
- File upload endpoints enforce a hard maximum upload size.
- Settings validators enforce minimum admin token length and SAT TTL bounds.

#### Output Sanitization
- Responses generally return structured JSON or plain text.
- Avoid echoing untrusted user input directly in error messages without sanitization; current error handling surfaces upstream error codes and messages, which should be reviewed for sensitive content exposure.

**Section sources**
- [config.py:52-71](file://b3-qoder-backend/src/b3_backend/config.py#L52-L71)
- [admin.py:25-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L76)
- [client.py:30-30](file://b3-qoder-backend/src/b3_backend/forward/client.py#L30-L30)

### API Security Practices

#### Rate Limiting
- No built-in rate limiting is present in the analyzed code.
- Recommendation: implement rate limiting at the reverse proxy or API gateway layer, especially for `/admin/*` and MCP endpoints.

#### Request Validation
- Admin endpoints validate required configuration and payload types via Pydantic models.
- File uploads include size checks and content-type defaults.

#### Security Headers
- The analyzed code does not explicitly set security headers such as `Content-Security-Policy`, `X-Frame-Options`, or `Strict-Transport-Security`.
- Recommendation: configure these headers at the web server or middleware level.

**Section sources**
- [admin.py:14-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L14-L76)
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)

### Authorization Patterns and Access Control
- Admin API requires a static bearer token for all `/admin/*` routes.
- MCP bridge differentiates between workspace and identity callers:
  - Workspace calls are treated as service-level operations.
  - Identity calls bind the caller’s external ID; tools must enforce customer isolation based on this context.

```mermaid
flowchart TD
Request["Incoming Request"] --> ScopeType{"Caller Scope"}
ScopeType --> |Workspace| ServiceOps["Service-Level Operations"]
ScopeType --> |Identity| CustomerOps["Customer-Bound Operations"]
ServiceOps --> EnforceRules["Enforce Tool-Level Policies"]
CustomerOps --> BindContext["Bind external_id to Context"]
BindContext --> EnforceRules
```

**Diagram sources**
- [auth.py:1-16](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L16)
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)

**Section sources**
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)

### Error Handling and Retry Behavior
- Forward client implements retry logic for 429 and 5xx responses with exponential backoff.
- On 401, it invalidates the identity SAT and retries once with a refreshed token.
- Specific error types distinguish session busy, identity disabled, and budget exceeded conditions.

```mermaid
flowchart TD
Start(["HTTP Request"]) --> Send["Send Request"]
Send --> Status{"Status Code"}
Status --> |401| Invalidate["Invalidate Identity SAT"]
Invalidate --> RetryOnce["Retry Once With Fresh Token"]
Status --> |429 or 5xx| Backoff["Backoff and Retry"]
Status --> |Success| Return["Return Response"]
Backoff --> Send
RetryOnce --> Send
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)

**Section sources**
- [client.py:33-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L141)

## Dependency Analysis
The following diagram shows security-related dependencies among core modules.

```mermaid
graph LR
App["app.py"] --> AdminAuth["http_api/auth.py"]
App --> MCPAuth["mcp_bridge/auth.py"]
App --> TokenMgr["tokens/manager.py"]
TokenMgr --> SecretsBase["secrets/base.py"]
TokenMgr --> SecretsEnv["secrets/env.py"]
TokenMgr --> Models["store/models.py"]
App --> ForwardClient["forward/client.py"]
```

**Diagram sources**
- [app.py:21-34](file://b3-qoder-backend/src/b3_backend/app.py#L21-L34)
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [manager.py:20-23](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L20-L23)
- [client.py:76-90](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L90)

**Section sources**
- [app.py:21-34](file://b3-qoder-backend/src/b3_backend/app.py#L21-L34)
- [manager.py:20-23](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L20-L23)

## Performance Considerations
- In-memory SAT caching reduces upstream token issuance overhead.
- Refresh skew prevents thundering herds near token expiry.
- Async locks serialize token issuance per manager instance.
- Forward client retries are bounded and use exponential backoff to reduce load spikes.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide

### Common Authentication Failures
- Missing or short admin token: Settings validation rejects tokens shorter than the configured minimum.
- Wrong bearer scheme or token: Both admin and MCP guards reject non-Bearer schemes and mismatched tokens.
- MCP workspace/identity misconfiguration: Ensure workspace token and identity token mappings are correctly provided.

**Section sources**
- [config.py:59-71](file://b3-qoder-backend/src/b3_backend/config.py#L59-L71)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [auth.py:31-74](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L74)

### Token Issuation and Revocation Issues
- SA key not found: Secrets provider raises a missing secret error.
- Upstream exchange failure: Token manager raises a token error with HTTP status details.
- Revocation not reflected: Verify metadata update and cache invalidation after revocation.

**Section sources**
- [env.py:16-20](file://b3-qoder-backend/src/b3_backend/secrets/env.py#L16-L20)
- [manager.py:74-90](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L74-L90)
- [manager.py:152-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L152-L179)

### Forward API Errors
- Session busy: Queue and retry after idle.
- Identity disabled: Terminal error; do not retry.
- Budget exceeded: Surface budget constraints to callers.

**Section sources**
- [client.py:40-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L40-L50)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)

## Conclusion
The B3 Networks Qoder Integration Backend implements robust authentication and authorization patterns for both admin and MCP interfaces, secure SAT lifecycle management with in-memory caching and metadata-only persistence, and resilient outbound communication with Qoder APIs. To strengthen security posture further, consider adding rate limiting, security headers, centralized audit logging, and formalized incident response procedures aligned with organizational policies.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Threat Modeling Considerations
- Credential leakage: Protect SA keys, admin tokens, and MCP tokens at rest and in transit.
- Token replay: Rely on short-lived SATs and revocation mechanisms.
- Denial of service: Enforce upload size limits and consider rate limiting at the edge.
- DNS rebinding: MCP allowed hosts configuration mitigates host header abuse.

[No sources needed since this section provides general guidance]

### Vulnerability Assessment Procedures
- Validate configuration requirements and secret presence.
- Test admin and MCP authentication paths with valid and invalid tokens.
- Exercise SAT issuance, caching, and revocation flows.
- Inspect error responses for sensitive information disclosure.
- Review retry and timeout behavior under network failures.

**Section sources**
- [config.py:52-71](file://b3-qoder-backend/src/b3_backend/config.py#L52-L71)
- [test_auth.py:34-52](file://b3-qoder-backend/tests/unit/test_auth.py#L34-L52)
- [test_token_manager.py:30-134](file://b3-qoder-backend/tests/unit/test_token_manager.py#L30-L134)

### Security Best Practices
- Store secrets in a secure vault; use environment variables only for development.
- Rotate admin tokens and MCP tokens regularly.
- Monitor token revocation events and audit logs.
- Deploy behind TLS-terminating proxies with strict security headers.
- Implement least privilege for tool access and enforce customer isolation in MCP tools.

[No sources needed since this section provides general guidance]

### Compliance Requirements, Audit Logging, and Security Monitoring
- Maintain audit trails for token issuance and revocation using the `issued_tokens` table.
- Log authentication failures and upstream API errors for monitoring and alerting.
- Align retention and masking policies with organizational compliance requirements.

**Section sources**
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

### Security Incident Response Guidance
- Immediate steps:
  - Revoke compromised identity SATs via the token manager.
  - Invalidate cached tokens to force re-issuance.
  - Rotate affected credentials (admin token, MCP tokens, SA key if necessary).
- Post-incident:
  - Analyze logs for unauthorized access attempts.
  - Review token usage and revocation timelines.
  - Update controls and add monitoring alerts for anomalous patterns.

**Section sources**
- [manager.py:144-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L144-L179)

### Penetration Testing Focus Areas
- Admin API authentication bypass attempts.
- MCP workspace/identity token confusion attacks.
- Token caching and refresh skew exploitation.
- File upload abuse and resource exhaustion.
- Error message information disclosure.

**Section sources**
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)

### Security Code Review Checklist
- Are all secrets loaded securely and never logged?
- Are token comparisons constant-time?
- Are SAT strings kept out of persistent storage?
- Are input validations enforced for all public endpoints?
- Are retries bounded and idempotency keys used where appropriate?
- Are error responses sanitized to avoid leaking sensitive data?

**Section sources**
- [manager.py:127-143](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L127-L143)
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [admin.py:25-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L76)
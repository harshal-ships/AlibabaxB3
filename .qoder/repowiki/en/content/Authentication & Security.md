# Authentication & Security

<cite>
**Referenced Files in This Document**   
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)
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
This document explains the authentication and security framework for the B3Networks Qoder Integration. It focuses on the three-layered authentication model:
- SA Key management for service-to-service communication
- Administrator SAT issuance for administrative operations
- Identity SAT management for user-specific access

It also covers token lifecycles, scopes, identity mapping between external users and internal identities, secret management, token storage, access control patterns, and concrete authentication flows with error handling strategies.

## Project Structure
The integration architecture centers around a Backend Server that mediates between channels (AgentDuet), business systems, and Qoder Cloud Agents. The Backend Server hosts:
- AgentDuet SDK Adapter
- Identity and Session Mapper
- Forward Client
- Tool Handlers
- Token Manager
- Admin Module

Qoder Cloud Agents provide the managed runtime, including sessions, events, sandboxing, MCP connector, usage aggregation, policies, and vaults.

```mermaid
graph TB
subgraph "Backend Server"
AD["AgentDuet SDK Adapter"]
IMS["Identity and Session Mapper"]
FC["Forward Client"]
TH["Tool Handlers"]
TM["Token Manager"]
AM["Admin Module"]
end
subgraph "Qoder Cloud Agents"
FAPI["Forward API Gateway"]
RTAPI["Realtime API (Beta)"]
ADMINAPI["Admin APIs"]
TOKENISSUE["Token Issuance"]
MCPCONN["MCP Connector"]
USAGE["Usage Aggregation"]
POLICY["Policies · Vault"]
end
CH["Channels<br/>Telkomsel Network · WhatsApp"] --> AD
AD --> IMS
IMS --> FC
FC --> FAPI
FC --> RTAPI
AM --> ADMINAPI
TM --> TOKENISSUE
TH --> MCPCONN
MCPCONN --> POLICY
FAPI --> USAGE
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Core Components
- SA Key: Long-lived credential stored in a secrets store; used by the Backend Server to obtain short-lived tokens from Qoder.
- Administrator SAT: Short-lived token for admin operations such as managing templates, identities, and reading usage.
- Identity SAT: Short-lived token scoped to a single end-user identity; used for session creation and per-user operations.
- Token Manager: Retrieves SA Key from secrets, issues and caches Administrator SAT and Identity SATs.
- Identity and Session Mapper: Maps external user identifiers to internal identity_id and conversations to session_id.
- Forward Client: Creates sessions, submits events, consumes SSE streams, and handles retries/backoff.
- Admin Module: Manages templates, identities, and reads usage via admin APIs.
- Secrets Store: Holds SA Key and other secrets chosen by B3Networks.

Key responsibilities:
- Secure retrieval and caching of tokens
- Enforcing scope-based authorization
- Managing token lifetimes and rotation
- Mapping external identities to internal identities

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Architecture Overview
The authentication architecture uses an SA Key to issue two types of tokens:
- Administrator SAT for account-level admin APIs
- Identity SAT for per-user session operations

Both tokens are short-lived and cached in process memory. The Backend Server uses these tokens to call Qoder’s Forward API and Realtime API.

```mermaid
sequenceDiagram
participant SS as "Secrets Store"
participant BS as "Backend Server"
participant TM as "Token Manager"
participant TI as "Token Issuance"
participant AG as "Forward API Gateway"
Note over SS,TI : Service-to-service trust boundary
SS-->>BS : "SA Key"
BS->>TM : "Initialize with SA Key"
TM->>TI : "POST /api/v1/serviceToken/exchange<br/>Bearer SA Key, scopes : qca.access, forward.access"
TI-->>TM : "Administrator SAT"
TM-->>BS : "Cached Administrator SAT"
BS->>AG : "Admin requests with Authorization : Bearer <Administrator SAT>"
AG-->>BS : "Admin responses"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Detailed Component Analysis

### SA Key Management
Purpose:
- Provide a secure, long-lived credential for the Backend Server to obtain short-lived tokens from Qoder.
- Keep SA Key out of application code and logs; store it in a secrets store selected by B3Networks.

Lifecycle:
- Generated once in the console and shown only at creation time.
- Rotated or revoked via the console when needed.
- Read at startup by the Backend Server and never persisted beyond process memory.

Security best practices:
- Restrict access to the secrets store to the Backend Server service account.
- Rotate keys periodically and immediately upon suspected compromise.
- Avoid logging or exposing SA Key values.

Implementation notes:
- The Token Manager retrieves the SA Key from the configured secrets store at startup.
- The SA Key is used exclusively for token exchange endpoints.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Administrator SAT Issuance
Purpose:
- Enable administrative operations across the account: template management, identity management, and usage readout.

Issuance flow:
- Backend Server calls POST /api/v1/serviceToken/exchange with Bearer SA Key and required scopes (qca.access, forward.access).
- Qoder returns an access_token (Administrator SAT) valid up to 12 hours.

Scope and use:
- Scope: Forward admin APIs of the account.
- Use: Backend Server Admin Module calls to manage templates, identities, and read usage.

Storage:
- Cached in Backend Server process memory; not persisted to disk.

Rotation:
- Tokens expire after up to 12 hours; re-issue automatically before expiration.

Error handling:
- On invalid or expired SA Key, retry with backoff and alert operators.
- On insufficient scopes, fail fast and log a clear error indicating missing permissions.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Identity SAT Management
Purpose:
- Provide short-lived, per-user tokens for session creation and operations bound to a specific identity.

Issuance flow:
- Backend Server calls POST /forward/identities/{id}/service_account_tokens with Bearer SA Key and ttl_seconds.
- Qoder returns an access_token (Identity SAT) and auth_token_id.

Lifetime:
- Configurable from 1 second to 12 hours.

Scope and use:
- Scope: Sessions, configuration, and Vaults of that Identity only.
- Use: Backend Server session requests using Authorization: Bearer <Identity SAT>.

Storage:
- Cached in Backend Server process memory; not persisted to disk.

Rotation:
- Re-issue Identity SAT before expiry based on TTL; cache and reuse within TTL window.

Error handling:
- On invalid identity or insufficient privileges, return a clear error to the caller.
- On network errors, retry with exponential backoff and circuit breaker.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Identity Mapping Between External Users and Internal Identities
Concept:
- External users arrive via channels (e.g., Telkomsel NGage Number, WhatsApp Business Account).
- The Identity and Session Mapper resolves the external identifier to an internal identity_id and maps the conversation to a session_id.

Mapping rules:
- Channel + external_id -> identity_id
- Conversation context -> session_id
- Used to select the correct Identity SAT and Template configuration for each request.

Operational considerations:
- Maintain a consistent mapping store for external_id to identity_id.
- Ensure mappings are updated when users change channels or accounts.
- Validate incoming channel identifiers to prevent spoofing.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Token Lifecycles and Scopes
- SA Key: Long-lived; rotated or revoked in the console; used only for token issuance.
- Administrator SAT: Up to 12 hours; scope: Forward admin APIs of the account; stored in process memory.
- Identity SAT: 1 second to 12 hours; scope: Sessions, configuration, and Vaults of that Identity only; stored in process memory.

Scoping principles:
- Least privilege: Each token has minimal necessary scope.
- Separation of duties: Admin operations vs. per-user session operations.
- Time-bound access: All operational tokens are short-lived.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Secret Management and Token Storage
Secrets:
- SA Key stored in a secrets store chosen by B3Networks.
- Additional credentials for MCP connectors and vaults are supplied securely through vaults.

Token storage:
- Administrator SAT and Identity SAT cached in process memory only.
- No persistence to disk or logs.

Best practices:
- Encrypt secrets at rest and in transit.
- Restrict access to secrets store via IAM policies.
- Audit access to secrets and tokens.
- Implement automatic rotation for all secrets.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Access Control Patterns
- Scope-based authorization:
  - Administrator SAT grants account-wide admin capabilities.
  - Identity SAT restricts access to a single identity’s sessions and resources.
- Policy enforcement:
  - Policies and vaults govern tool permissions and credential access.
- Channel authentication:
  - Channels authenticate end users before mapping to identity_id.

Patterns:
- Deny-by-default: Only explicitly permitted tools and endpoints are accessible.
- Per-identity isolation: Data and sessions isolated by identity_id.
- Auditability: Hooks and usage aggregation capture actions for compliance.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Implementation Details: Token Generation, Validation, and Rotation
Token generation:
- Administrator SAT: POST /api/v1/serviceToken/exchange with Bearer SA Key and scopes qca.access, forward.access.
- Identity SAT: POST /forward/identities/{id}/service_account_tokens with Bearer SA Key and ttl_seconds.

Validation:
- Verify token presence and format.
- Check scopes against requested operation.
- Validate expiry and re-issue if near expiration.

Rotation:
- Automatic refresh before expiry.
- Graceful fallback to previous token during refresh windows.
- Alert on repeated failures.

Retry and resilience:
- Exponential backoff with jitter.
- Circuit breaker for persistent failures.
- Metrics and alerts for token issuance latency and error rates.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Authentication Flows

#### Flow A: Admin Operation Using Administrator SAT
```mermaid
sequenceDiagram
participant AM as "Admin Module"
participant TM as "Token Manager"
participant TI as "Token Issuance"
participant AG as "Admin APIs"
AM->>TM : "Need Administrator SAT"
TM->>TI : "POST /api/v1/serviceToken/exchange<br/>Bearer SA Key, scopes : qca.access, forward.access"
TI-->>TM : "Administrator SAT"
TM-->>AM : "Cached Administrator SAT"
AM->>AG : "Admin request with Authorization : Bearer <Administrator SAT>"
AG-->>AM : "Admin response"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

#### Flow B: User Session Using Identity SAT
```mermaid
sequenceDiagram
participant CH as "Channel"
participant IMS as "Identity and Session Mapper"
participant TM as "Token Manager"
participant FC as "Forward Client"
participant FAPI as "Forward API Gateway"
CH->>IMS : "Incoming message with external_id"
IMS-->>FC : "identity_id, session_id"
FC->>TM : "Request Identity SAT for identity_id"
TM->>FAPI : "POST /forward/identities/{id}/service_account_tokens<br/>Bearer SA Key, ttl_seconds"
FAPI-->>TM : "Identity SAT, auth_token_id"
TM-->>FC : "Identity SAT"
FC->>FAPI : "Session request with Authorization : Bearer <Identity SAT>"
FAPI-->>FC : "200 or SSE event stream"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Error Handling Strategies
Common errors:
- Invalid or expired SA Key: Fail fast, rotate key, alert.
- Insufficient scopes: Reject request, log details, notify operator.
- Network timeouts: Retry with backoff, then failover or degrade gracefully.
- Identity not found: Return clear error to upstream caller.

Resilience measures:
- Circuit breakers around token issuance endpoints.
- Health checks for secrets store connectivity.
- Metrics for token issuance success/failure rates and latency.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Dependency Analysis
The authentication subsystem depends on:
- Secrets Store for SA Key
- Token Issuance endpoint for Administrator SAT
- Forward API Gateway for Identity SAT and session operations
- Admin APIs for account-level management
- Vault and Policies for tool and credential access control

```mermaid
graph LR
SS["Secrets Store"] --> TM["Token Manager"]
TM --> TI["Token Issuance"]
TM --> FAPI["Forward API Gateway"]
AM["Admin Module"] --> ADMINAPI["Admin APIs"]
TH["Tool Handlers"] --> POLICY["Policies · Vault"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Performance Considerations
- Cache Administrator SAT and Identity SAT in process memory to minimize round trips.
- Pre-warm tokens at startup to reduce first-request latency.
- Use connection pooling and HTTP keep-alive for token issuance and API calls.
- Monitor token issuance latency and error rates; set SLOs and alerts.
- Avoid unnecessary token re-issuance by extending TTL where safe.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Symptoms and resolutions:
- 401 Unauthorized on admin calls:
  - Verify Administrator SAT presence and scopes.
  - Confirm SA Key validity and permissions.
- 403 Forbidden on session calls:
  - Check Identity SAT scope matches target identity.
  - Ensure identity mapping is correct.
- High latency on token issuance:
  - Inspect network connectivity to Qoder endpoints.
  - Review rate limits and throttling.
- Frequent token rotations:
  - Adjust TTL settings for Identity SAT.
  - Investigate upstream failures causing premature invalidation.

Operational checks:
- Validate secrets store connectivity.
- Confirm environment variables and configuration for base URLs and regions.
- Review audit logs and usage metrics for anomalies.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Conclusion
The B3Networks Qoder Integration employs a robust, three-layered authentication model:
- SA Key secures service-to-service trust boundaries
- Administrator SAT enables account-wide administrative operations
- Identity SAT enforces per-user isolation and least-privilege access

By combining short-lived tokens, strict scoping, secure secret management, and resilient token lifecycle handling, the system ensures strong security posture while maintaining operational efficiency. Proper identity mapping, policy enforcement, and observability complete the security framework, enabling safe multi-user operations at scale.

[No sources needed since this section summarizes without analyzing specific files]
# Token Manager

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
This document explains the Token Manager component responsible for managing Service Account (SA) Keys, Administrator SAT tokens, and Identity SAT tokens throughout their lifecycle. It covers token acquisition flows, scope-based authorization, caching and refresh strategies, expiration handling, rotation practices, and secure storage guidance. The content is derived from the provided architecture documentation describing how the Backend Server obtains and uses these credentials to interact with Qoder Cloud Agents and related APIs.

## Project Structure
The repository contains a single architectural document that describes the integration between B3Networks and Qoder Cloud Agents. Within this document, the Token Manager is part of the Backend Server and interacts with:
- A secrets store holding the long-lived SA Key
- The Token Exchange endpoint for issuing an Administrator SAT
- The Forward API Gateway endpoints for issuing Identity SATs and consuming session resources
- The Admin Module for administrative operations using the Administrator SAT

```mermaid
graph TB
Secrets["Secrets Store<br/>Holds SA Key"] --> TM["Token Manager<br/>(Backend Server)"]
TM --> AdminAPI["Admin APIs<br/>Templates · Identities · Usage"]
TM --> SessionAPI["Forward API Gateway<br/>Sessions · Configuration · Vaults"]
TM --> TokenExchange["Token Exchange<br/>serviceToken/exchange"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

## Core Components
The Token Manager encapsulates the following responsibilities:
- Retrieving the SA Key from the secrets store at startup or on demand
- Issuing an Administrator SAT for account-level admin operations
- Issuing Identity SATs scoped to a specific end user identity for session access
- Caching short-lived tokens in process memory to reduce network calls
- Refreshing tokens before expiration to maintain uninterrupted service
- Enforcing scope-based authorization by selecting the correct token per operation

Key characteristics based on the architecture documentation:
- SA Key: Long-lived credential stored securely; used only by the Token Manager
- Administrator SAT: Up to 12 hours lifetime; used for templates, identities, and usage APIs
- Identity SAT: 1 second to 12 hours lifetime; used for sessions, configuration, and vaults of a specific identity
- Storage: Tokens are kept in process memory; the SA Key remains in the secrets store

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

## Architecture Overview
The token issuance and usage flow involves three main actors:
- Backend Server Token Manager: orchestrates token acquisition and caching
- Token Exchange: issues the Administrator SAT using the SA Key
- Forward API Gateway: issues Identity SATs and serves session-related requests

```mermaid
sequenceDiagram
participant Secrets as "Secrets Store"
participant TM as "Token Manager"
participant Exchange as "Token Exchange"
participant Gateway as "Forward API Gateway"
participant Admin as "Admin APIs"
participant Sessions as "Session APIs"
Note over TM : Startup
TM->>Secrets : Read SA Key
Secrets-->>TM : SA Key
Note over TM : Administrator SAT
TM->>Exchange : POST /api/v1/serviceToken/exchange<br/>Bearer SA Key, scopes
Exchange-->>TM : Administrator SAT
Note over TM : Admin request
TM->>Admin : Authorization : Bearer <Administrator SAT>
Admin-->>TM : Response
Note over TM : Identity SAT
TM->>Gateway : POST /forward/identities/{id}/service_account_tokens<br/>Bearer SA Key, ttl_seconds
Gateway-->>TM : Identity SAT + auth_token_id
Note over TM : Session request
TM->>Sessions : Authorization : Bearer <Identity SAT>
Sessions-->>TM : 200 or SSE event stream
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

## Detailed Component Analysis

### Token Lifecycle Management
The Token Manager manages three credential types across their lifecycles:

- SA Key lifecycle
  - Source: Generated in the console and shown once
  - Storage: Secrets store chosen by B3Networks
  - Rotation: Rotated or revoked in the console when needed
  - Usage: Only consumed by the Token Manager to issue SATs

- Administrator SAT lifecycle
  - Issuance: POST /api/v1/serviceToken/exchange with Bearer SA Key and required scopes
  - Lifetime: Up to 12 hours
  - Scope: Forward admin APIs for the account (templates, identities, usage)
  - Storage: Process memory within the Backend Server
  - Refresh: Re-issue before expiration to avoid downtime

- Identity SAT lifecycle
  - Issuance: POST /forward/identities/{id}/service_account_tokens with Bearer SA Key and ttl_seconds
  - Lifetime: 1 second to 12 hours
  - Scope: Sessions, configuration, and vaults of that specific identity only
  - Storage: Process memory within the Backend Server
  - Refresh: Re-issue per identity as needed, respecting TTL and concurrency

```mermaid
flowchart TD
Start(["Token Manager Entry"]) --> LoadSA["Load SA Key from Secrets Store"]
LoadSA --> ChooseType{"Operation Type?"}
ChooseType --> |Admin| GetAdminSAT["Request Administrator SAT via Token Exchange"]
ChooseType --> |Session| GetIdSAT["Request Identity SAT via Forward API"]
GetAdminSAT --> CacheAdmin["Cache Administrator SAT in Memory"]
GetIdSAT --> CacheId["Cache Identity SAT in Memory"]
CacheAdmin --> UseAdmin["Use for Admin APIs"]
CacheId --> UseId["Use for Session APIs"]
UseAdmin --> CheckExpiry{"Near Expiration?"}
UseId --> CheckExpiry
CheckExpiry --> |Yes| Refresh["Refresh Token Before Expiry"]
CheckExpiry --> |No| Continue["Continue Using Cached Token"]
Refresh --> End(["Return Valid Token"])
Continue --> End
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

### Token Acquisition Flows

#### Administrator SAT Flow
- Step 1: Token Manager reads the SA Key from the secrets store
- Step 2: Token Manager calls POST /api/v1/serviceToken/exchange with Bearer SA Key and appropriate scopes
- Step 3: Token Exchange returns an access_token (Administrator SAT)
- Step 4: Token Manager caches the Administrator SAT in process memory
- Step 5: Admin Module uses the cached Administrator SAT for templates, identities, and usage operations

```mermaid
sequenceDiagram
participant TM as "Token Manager"
participant Secrets as "Secrets Store"
participant Exchange as "Token Exchange"
participant Admin as "Admin APIs"
TM->>Secrets : Read SA Key
Secrets-->>TM : SA Key
TM->>Exchange : POST /api/v1/serviceToken/exchange<br/>Bearer SA Key, scopes
Exchange-->>TM : Administrator SAT
TM->>Admin : Authorization : Bearer <Administrator SAT>
Admin-->>TM : Response
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

#### Identity SAT Flow
- Step 1: Token Manager reads the SA Key from the secrets store
- Step 2: Token Manager calls POST /forward/identities/{id}/service_account_tokens with Bearer SA Key and ttl_seconds
- Step 3: Forward API Gateway returns an access_token (Identity SAT) and auth_token_id
- Step 4: Token Manager caches the Identity SAT in process memory
- Step 5: Session APIs use the cached Identity SAT for sessions, configuration, and vaults of that identity

```mermaid
sequenceDiagram
participant TM as "Token Manager"
participant Secrets as "Secrets Store"
participant Gateway as "Forward API Gateway"
participant Sessions as "Session APIs"
TM->>Secrets : Read SA Key
Secrets-->>TM : SA Key
TM->>Gateway : POST /forward/identities/{id}/service_account_tokens<br/>Bearer SA Key, ttl_seconds
Gateway-->>TM : Identity SAT + auth_token_id
TM->>Sessions : Authorization : Bearer <Identity SAT>
Sessions-->>TM : 200 or SSE event stream
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

### Scope-Based Authorization
- Administrator SAT scope: Grants access to Forward admin APIs for the account, including templates, identities, and usage
- Identity SAT scope: Restricts access to sessions, configuration, and vaults of a specific identity only
- Best practice: Always select the least-privileged token for each operation to minimize risk exposure

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

### Secure Storage Practices
- SA Key: Stored exclusively in the secrets store chosen by B3Networks; never persisted in application code or logs
- Administrator SAT and Identity SAT: Stored in process memory only; do not write to disk or external stores
- Rotation: Rotate or revoke the SA Key in the console when necessary; ensure the Token Manager can reload it safely
- Development/testing: A PAT (starting with pt-) may be used for development and testing, but production should rely on the SA Key and SATs

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

### Expiration Handling and Refresh Strategies
- Administrator SAT: Valid up to 12 hours; refresh proactively before expiry to avoid admin API failures
- Identity SAT: Valid from 1 second to 12 hours; refresh per identity according to TTL and operational needs
- Recommended strategy:
  - Track token creation time and TTL
  - Refresh tokens when approaching a safety margin (for example, 10–15% before expiry)
  - Handle transient errors gracefully with retry and backoff
  - Invalidate cached tokens immediately upon receiving authentication errors indicating invalidation

```mermaid
flowchart TD
Start(["Acquire Token"]) --> SetTTL["Set TTL and Expiry Window"]
SetTTL --> UseToken["Use Cached Token"]
UseToken --> NearExpiry{"Within Refresh Window?"}
NearExpiry --> |Yes| RefreshToken["Reissue Token"]
NearExpiry --> |No| Continue["Continue Using Token"]
RefreshToken --> UpdateCache["Update Cache with New Token"]
UpdateCache --> End(["Return Valid Token"])
Continue --> End
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

### Security Best Practices for Credential Management
- Limit SA Key exposure: Only the Token Manager should read and use the SA Key
- Minimize token lifetime: Prefer shorter TTLs for Identity SATs where feasible
- Enforce scope isolation: Use Administrator SAT only for admin operations; use Identity SAT only for per-identity session operations
- Avoid logging sensitive data: Do not log SA Keys, Administrator SATs, or Identity SATs
- Monitor token usage and errors: Alert on repeated authentication failures or unexpected token refreshes
- Plan for rotation: Coordinate SA Key rotation with minimal disruption by refreshing dependent tokens promptly

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

## Dependency Analysis
The Token Manager depends on:
- Secrets Store: Provides the SA Key
- Token Exchange: Issues the Administrator SAT
- Forward API Gateway: Issues Identity SATs and serves session-related endpoints
- Admin Module: Consumes the Administrator SAT for administrative tasks
- Session APIs: Consume the Identity SAT for per-identity operations

```mermaid
graph LR
Secrets["Secrets Store"] --> TM["Token Manager"]
Exchange["Token Exchange"] --> TM
Gateway["Forward API Gateway"] --> TM
TM --> Admin["Admin Module"]
TM --> Sessions["Session APIs"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

## Performance Considerations
- Caching in process memory reduces latency and network overhead for frequent token usage
- Preemptive refresh avoids request failures near token expiry
- Per-identity Identity SAT caching prevents unnecessary reissuance for the same identity
- Rate limiting and backoff protect downstream services during bursts of token refreshes

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Authentication failures due to expired tokens
  - Ensure proactive refresh logic is in place
  - Validate TTL and expiry window calculations
- Invalid SA Key errors
  - Verify SA Key retrieval from the secrets store
  - Confirm SA Key has not been rotated or revoked without updating the Token Manager
- Unauthorized scope errors
  - Confirm Administrator SAT scopes include required admin operations
  - Confirm Identity SAT is scoped to the correct identity
- High token refresh rates
  - Review TTL settings and cache invalidation triggers
  - Implement jitter and backoff to avoid thundering herds

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-201](file://B3Networks Qoder Integration Architecture.html#L126-L201)

## Conclusion
The Token Manager centralizes secure credential management for the Backend Server by handling SA Keys, Administrator SATs, and Identity SATs. It enforces scope-based authorization, caches tokens in process memory, and implements refresh strategies to maintain reliable access to Qoder Cloud Agents and related APIs. Following the recommended security and performance practices ensures robust, auditable, and resilient token operations across the integration.

[No sources needed since this section summarizes without analyzing specific files]
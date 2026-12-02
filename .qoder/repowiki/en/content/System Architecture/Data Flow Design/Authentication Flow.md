# Authentication Flow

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
This document explains the multi-layered authentication flow from Secrets Store to Token Manager to Qoder Cloud Agents. It covers Service Account Key management, Administrator SAT issuance, Identity SAT lifecycle, token types and scopes, expiration policies, security best practices, implementation details for token generation, validation, rotation, credential storage, access control, and audit logging. The guidance is derived from the B3Networks Qoder Integration Architecture documentation.

## Project Structure
The repository contains a single architecture guide that describes the integration between AgentDuet, the Backend Server, and Qoder Cloud Agents. Authentication is centered around:
- A secrets store holding the long-lived SA Key
- A Backend Server with a Token Manager component
- Qoder Cloud Agents exposing token issuance and session APIs

```mermaid
graph TB
subgraph "B3Networks"
SS["Secrets Store<br/>SA Key"]
BS["Backend Server<br/>Token Manager"]
end
subgraph "Qoder Cloud Agents"
TG["Token Issuance<br/>serviceToken/exchange"]
FG["Forward API Gateway<br/>/api/v1/forward"]
end
SS --> BS
BS --> TG
BS --> FG
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

## Core Components
- Secrets Store: Holds the long-lived SA Key used only by the Backend Server’s Token Manager.
- Token Manager (Backend Server): Reads the SA Key at startup, exchanges it for an Administrator SAT, and issues short-lived Identity SATs per end user.
- Forward API Gateway: Validates tokens and enforces scope-based access for admin operations and per-Identity sessions.

Key responsibilities:
- Secure retrieval of SA Key
- Administrator SAT acquisition and caching
- Identity SAT issuance scoped to a specific Identity
- Session request authorization using Identity SAT

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

## Architecture Overview
The authentication system uses two token layers:
- Administrator SAT: For account-level admin operations such as managing Templates, Identities, and usage.
- Identity SAT: For all Sessions belonging to one end user; scoped strictly to that Identity’s sessions, configuration, and Vaults.

```mermaid
sequenceDiagram
participant SS as "Secrets Store"
participant TM as "Token Manager"
participant TI as "Token Issuance"
participant FG as "Forward API Gateway"
SS-->>TM : "SA Key"
TM->>TI : "POST /api/v1/serviceToken/exchange<br/>Bearer SA Key, scope=qca.access forward.access"
TI-->>TM : "Administrator SAT"
TM->>FG : "Admin requests<br/>Authorization : Bearer <Administrator SAT>"
FG-->>TM : "Admin response"
Note over TM,FG : "Administrator SAT used for account-level operations"
TM->>FG : "POST /forward/identities/{id}/service_account_tokens<br/>Bearer SA Key, ttl_seconds"
FG-->>TM : "Identity SAT + auth_token_id"
TM->>FG : "Session requests<br/>Authorization : Bearer <Identity SAT>"
FG-->>TM : "200 or SSE event stream"
Note over TM,FG : "Identity SAT scoped to one end user"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

## Detailed Component Analysis

### Secrets Store and SA Key Management
- Purpose: Centralized, secure storage for the long-lived SA Key.
- Access: Only the Backend Server’s Token Manager reads the SA Key at startup.
- Rotation: SA Keys are rotated or revoked via the console.
- Security: Never embedded in code or logs; accessed through the chosen secrets store.

Best practices:
- Restrict secrets store access to the Backend Server service identity.
- Enable audit logging for key read, rotate, and revoke events.
- Use least privilege: do not grant broader permissions than required for token issuance.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

### Administrator SAT Lifecycle
- Generation: Exchange the SA Key for an Administrator SAT via the token exchange endpoint.
- Scope: Account-level Forward admin APIs (Templates, Identities, Usage).
- Lifetime: Up to 12 hours.
- Storage: In-memory within the Backend Server process.
- Usage: Sent as Authorization header for admin operations.

Implementation notes:
- Cache the Administrator SAT until near-expiration to reduce token exchange calls.
- Validate scopes on every admin request before processing.
- Rotate the Administrator SAT proactively before expiry.

```mermaid
flowchart TD
Start(["Startup"]) --> ReadSK["Read SA Key from Secrets Store"]
ReadSK --> Exchange["Exchange SA Key for Administrator SAT"]
Exchange --> CacheSAT["Cache Administrator SAT in memory"]
CacheSAT --> AdminUse["Use for Admin API calls"]
AdminUse --> NearExp{"Near expiration?"}
NearExp --> |Yes| Refresh["Refresh Administrator SAT"]
NearExp --> |No| Continue["Continue normal operation"]
Refresh --> AdminUse
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

### Identity SAT Lifecycle
- Generation: Request per-Identity tokens using the SA Key and a TTL.
- Scope: Limited to sessions, configuration, and Vaults of that Identity only.
- Lifetime: Configurable from 1 second up to 12 hours.
- Storage: In-memory within the Backend Server process.
- Usage: Sent as Authorization header for session-related requests.

Lifecycle considerations:
- Issue Identity SATs close to use time to minimize exposure window.
- Reuse cached Identity SATs while valid; refresh before expiry.
- Bind each Identity SAT to a specific Identity ID to enforce isolation.

```mermaid
flowchart TD
Start(["Per-User Operation"]) --> CheckCache["Check cached Identity SAT"]
CheckCache --> Valid{"Valid and not near expiry?"}
Valid --> |Yes| UseSAT["Use cached Identity SAT"]
Valid --> |No| RequestSAT["Request Identity SAT with ttl_seconds"]
RequestSAT --> CacheSAT["Cache Identity SAT"]
CacheSAT --> UseSAT
UseSAT --> SessionReq["Send session request with Identity SAT"]
SessionReq --> End(["Response or SSE stream"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

### Token Types, Scopes, and Expiration Policies
- SA Key: Long-lived credential stored in the secrets store; used only for token issuance.
- Administrator SAT: Short-lived token for account-level admin operations; up to 12 hours.
- Identity SAT: Short-lived token scoped to a single end user’s sessions and resources; 1 second to 12 hours.

Policy guidance:
- Prefer shorter TTLs for Identity SATs when possible.
- Enforce scope checks server-side for both token types.
- Avoid persisting tokens beyond process memory.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

### Security Best Practices
- Credential storage: Keep SA Keys exclusively in the secrets store; never log or expose them.
- Least privilege: Limit SA Key permissions to token issuance only.
- Token scoping: Ensure Administrator SATs cannot access per-Identity data; ensure Identity SATs cannot perform admin actions.
- Transport security: All communications occur over HTTPS; Realtime voice uses WSS where applicable.
- Auditability: Capture token issuance and revocation events; maintain organization audit logs for administrative operations.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

### Implementation Details: Token Generation, Validation, and Rotation
- Generation:
  - Administrator SAT: POST to the token exchange endpoint with the SA Key and required scopes.
  - Identity SAT: POST to the per-Identity token endpoint with the SA Key and desired TTL.
- Validation:
  - Verify token type and scope before authorizing requests.
  - Reject expired tokens and enforce strict Identity scoping.
- Rotation:
  - Rotate Administrator SATs before expiry.
  - Rotate Identity SATs according to TTL policy.
  - Rotate SA Keys via the console and update the secrets store accordingly.

Operational recommendations:
- Implement retry with backoff for transient network errors during token exchange.
- Monitor token cache hit rates and refresh latency.
- Alert on repeated token issuance failures or unexpected revocations.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

### Credential Storage Security and Access Control
- Secrets Store:
  - Restrict access to the Backend Server service identity.
  - Enable encryption at rest and in transit.
  - Log access attempts and rotations.
- Process Memory:
  - Tokens must not be written to disk or logs.
  - Clear sensitive variables after use.
- Access Control:
  - Administrator SAT: Account-level operations only.
  - Identity SAT: Per-Identity sessions, configuration, and Vaults only.
  - Tool permissions: Use permission policies (always_allow, always_ask, always_deny) to constrain tool execution.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

### Audit Logging for Authentication Events
- Token Issuance and Revocation:
  - Records include identifiers for the token, service account, and optional purpose metadata.
  - Revocation includes a reason field.
- Administrative Operations:
  - Organization Audit Log captures member, identity, model, and billing operations, including SA Key creation, rotation, and revocation.
- Operational Visibility:
  - Live event streams and event history provide visibility into session activity and tool usage.
  - Usage reconciliation aggregates Credits and Tokens by Identity and Template.

Recommendations:
- Integrate token issuance and revocation events into your central audit platform.
- Correlate authentication events with session activity for forensic analysis.
- Retain audit logs per compliance requirements.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

## Dependency Analysis
Authentication depends on:
- Secrets Store for SA Key provisioning
- Token Issuance endpoints for exchanging credentials
- Forward API Gateway for enforcing token scopes and routing requests

```mermaid
graph LR
SS["Secrets Store"] --> TM["Token Manager"]
TM --> TI["Token Issuance"]
TM --> FG["Forward API Gateway"]
TI --> FG
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

## Performance Considerations
- Minimize token exchange calls by caching Administrator and Identity SATs until near-expiration.
- Use appropriate TTLs for Identity SATs to balance security and performance.
- Monitor token cache hit ratios and refresh latencies.
- Implement exponential backoff for retries on transient failures.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid or missing SA Key:
  - Verify the secrets store is reachable and the SA Key exists.
  - Confirm the Backend Server has read access to the secrets store.
- Administrator SAT failures:
  - Check scopes sent during exchange; ensure they include required permissions.
  - Validate network connectivity to the token exchange endpoint.
- Identity SAT not authorized:
  - Ensure the correct Identity ID was used when requesting the token.
  - Confirm the request includes a valid Identity SAT in the Authorization header.
- Token expiration:
  - Refresh tokens before expiry; monitor cache TTLs.
  - Alert on repeated 401 responses indicating expired or invalid tokens.
- Revocation events:
  - Investigate revocation reasons in audit logs.
  - Rotate SA Keys if compromise is suspected.

Operational checks:
- Validate HTTPS/WSS connectivity to Qoder endpoints.
- Review live event streams and event history for failed authentication attempts.
- Cross-check usage reconciliation reports for anomalies.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks Qoder Integration Architecture.html#L120-L135)

## Conclusion
The authentication flow relies on a secure separation between long-lived SA Keys and short-lived tokens. The Backend Server’s Token Manager manages the lifecycle of Administrator and Identity SATs, ensuring minimal exposure and strict scoping. Proper secrets management, token rotation, scope enforcement, and comprehensive audit logging are essential to maintaining a secure and observable authentication system.

[No sources needed since this section summarizes without analyzing specific files]
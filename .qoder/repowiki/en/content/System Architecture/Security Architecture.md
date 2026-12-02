# Security Architecture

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
10. [Appendices](#appendices)

## Introduction
This document describes the security architecture for the B3Networks Qoder Integration. It focuses on the multi-layered token-based authentication system, including SA Key management, Administrator SAT issuance, and Identity SAT management. It also documents security boundaries, trust models, access control mechanisms, token lifecycles, scope management, data protection, secure communication channels, audit logging requirements, implementation guidance, and common security pitfalls.

The integration uses a Backend Server that authenticates end users through existing channels and then issues short-lived tokens to interact with Qoder Cloud Agents in Forward Mode. The SA Key is the long-lived root secret stored in a secrets store chosen by B3Networks. From it, the Backend Server obtains:
- An Administrator SAT for account-level administration such as Templates, Identities, and usage.
- One or more Identity SATs scoped to a single end user’s Sessions, configuration, and Vaults.

This design separates administrative operations from per-user session operations and limits the exposure of credentials through short-lived tokens.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-125](file://B3Networks Qoder Integration Architecture.html#L120-L125)
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

## Project Structure
The repository contains a single architectural guide describing the target integration. The security-relevant structure is defined by components and flows rather than source code files:
- Channels and telecom access remain unchanged.
- The Backend Server hosts the integration logic, including the Token Manager, Admin Module, Forward Client, Tool Handlers, and Identity/Session mappers.
- Qoder Cloud Agents provide the managed agent runtime, sessions, sandbox, MCP connector, policies, vaults, and usage aggregation.

```mermaid
graph TB
Channels["Channels<br/>Telkomsel Network · WhatsApp"] --> AgentDuet["AgentDuet<br/>Telecom Layer"]
AgentDuet --> BackendServer["Backend Server<br/>Integration Service"]
BackendServer --> SecretsStore["Secrets Store<br/>SA Key"]
BackendServer --> ForwardAPI["Forward API Gateway<br/>api.qoder.com"]
ForwardAPI --> CloudAgents["Qoder Cloud Agents<br/>Forward Mode"]
CloudAgents --> BusinessMCP["Business MCP Services"]
CloudAgents --> Vault["Vaults<br/>Credentials"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

## Core Components
The security model centers on these components:
- SA Key: Long-lived credential generated in the console and stored in a secrets store chosen by B3Networks.
- Token Manager: Backend Server component responsible for reading the SA Key and issuing Administrator SAT and Identity SAT.
- Administrator SAT: Short-lived token used for account-level admin APIs such as Templates, Identities, and usage.
- Identity SAT: Short-lived token scoped to one end user’s Sessions, configuration, and Vaults.
- Forward API Gateway: Entry point for Forward APIs and Realtime voice endpoints.
- Vault: Storage for MCP service credentials, with write-only secret fields and per-Vault enablement.
- Hooks: Audit hooks triggered by events such as UserPromptSubmit, PostToolUse, and Stop.

Key security properties:
- SA Key never leaves the Backend Server process except when calling the token exchange endpoint.
- Administrator SAT and Identity SAT are cached only in process memory.
- Identity SATs can be revoked by auth_token_id.
- Vault secret fields are write-only and not returned by the API.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

## Architecture Overview
The security architecture enforces clear trust boundaries:
- External channels authenticate end users through AgentDuet and channel-specific mechanisms.
- The Backend Server owns the SA Key and controls token issuance.
- Qoder Cloud Agents enforce per-Identity isolation for Sessions, files, memory, drive, and Vault access.
- MCP services are accessed through a controlled connector using Vault-managed credentials.
- Audit hooks capture prompts, tool use, and lifecycle events for compliance and reconciliation.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AgentDuet as "AgentDuet"
participant Backend as "Backend Server"
participant Secrets as "Secrets Store"
participant Exchange as "Token Exchange"
participant Gateway as "Forward API Gateway"
participant Cloud as "Qoder Cloud Agents"
Channel->>AgentDuet : Inbound message
AgentDuet->>Backend : Session mapped to identity_id
Backend->>Secrets : Read SA Key
Backend->>Exchange : POST /serviceToken/exchange
Exchange-->>Backend : Administrator SAT
Backend->>Gateway : Admin request with Administrator SAT
Backend->>Exchange : POST /identities/{id}/service_account_tokens
Exchange-->>Backend : Identity SAT + auth_token_id
Backend->>Gateway : Session request with Identity SAT
Gateway-->>Cloud : Create Session
Cloud-->>Gateway : SSE event stream
Gateway-->>Backend : Events
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

## Detailed Component Analysis

### SA Key Management
- Source: Generated in the console and shown once.
- Storage: Secrets store chosen by B3Networks.
- Lifecycle: Long-lived; rotated or revoked in the console.
- Usage: Only the Backend Server Token Manager reads it at startup and uses it to obtain short-lived tokens.

Security considerations:
- Do not log or expose the SA Key.
- Restrict access to the secrets store to the Backend Server runtime identity.
- Rotate keys according to organizational policy and revoke compromised keys immediately.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

### Administrator SAT Issuance
- Endpoint: POST /api/v1/serviceToken/exchange.
- Authentication: Bearer SA Key.
- Scope: qca.access and forward.access.
- Lifetime: Up to 12 hours.
- Use: Backend Server Admin Module calls Forward admin APIs for Templates, Identities, and usage.

Security considerations:
- Cache the Administrator SAT only in process memory.
- Refresh before expiration.
- Limit admin API calls to required endpoints and least privilege scopes.

```mermaid
flowchart TD
Start(["Startup"]) --> ReadSA["Read SA Key from Secrets Store"]
ReadSA --> ExchangeAdmin["POST /serviceToken/exchange<br/>Bearer SA Key<br/>scope=qca.access forward.access"]
ExchangeAdmin --> AdminSAT{"Administrator SAT received?"}
AdminSAT --> |Yes| CacheAdmin["Cache in Process Memory"]
AdminSAT --> |No| RetryAdmin["Retry with Backoff"]
CacheAdmin --> AdminAPI["Call Admin APIs"]
RetryAdmin --> ExchangeAdmin
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

### Identity SAT Management
- Endpoint: POST /forward/identities/{id}/service_account_tokens.
- Authentication: Bearer SA Key.
- Parameters: ttl_seconds.
- Response: access_token (Identity SAT) and auth_token_id.
- Lifetime: 1 second to 12 hours.
- Scope: Sessions, configuration, and Vaults of that Identity only.
- Revocation: POST /service_account_tokens/{auth_token_id}/revoke.

Security considerations:
- Issue an Identity SAT per end user and bind it to the correct identity_id.
- Use short TTLs for sensitive operations.
- Revoke tokens promptly on session termination or suspicious activity.
- Never persist Identity SATs beyond process memory.

```mermaid
flowchart TD
Start(["User Request"]) --> MapIdentity["Map external_id to identity_id"]
MapIdentity --> IssueSAT["POST /identities/{id}/service_account_tokens<br/>Bearer SA Key<br/>ttl_seconds"]
IssueSAT --> SATReceived{"Identity SAT received?"}
SATReceived --> |Yes| CacheSAT["Cache in Process Memory"]
SATReceived --> |No| RetrySAT["Retry with Backoff"]
CacheSAT --> SessionReq["Create Session with Identity SAT"]
RetrySAT --> IssueSAT
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)

### Access Control and Trust Model
- End-user authentication occurs at the channel and Backend Server level.
- Each end user maps to an Identity in Forward.
- Administrator SAT authorizes account-level operations.
- Identity SAT authorizes per-user operations: Sessions, configuration, and Vaults.
- Vault credentials are isolated by owner:
  - Workspace Vault: shared by all users under the Workspace.
  - Identity Vault: owned by a specific Identity and not visible to other Identities.

```mermaid
classDiagram
class SAKey {
+string value
+secret_store_location
+rotation_policy
+revocation_endpoint
}
class AdministratorSAT {
+string token
+datetime expires_at
+scopes
+usage_scope
}
class IdentitySAT {
+string token
+string auth_token_id
+datetime expires_at
+identity_id
+scopes
}
class Vault {
+string id
+string owner_type
+string owner_id
+credentials
+enabled
}
SAKey --> AdministratorSAT : "issues via exchange"
SAKey --> IdentitySAT : "issues per identity"
IdentitySAT --> Vault : "accesses Identity Vault"
AdministratorSAT --> Vault : "creates Workspace Vault"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

### Data Protection and Secure Communication
- All Forward API calls use HTTPS.
- Realtime voice conversations use WebSocket over HTTPS with Identity SAT authorization.
- Audio frames are JSON text frames carrying PCM16 audio payloads.
- File uploads use multipart upload and are mounted into the sandbox under a controlled path.
- Vault secret fields are write-only and never returned by the API.
- Files and resources are bound at Template, Identity, or Session levels with explicit mounting paths.

Security considerations:
- Enforce TLS for all outbound connections.
- Validate and sanitize file metadata and content types.
- Limit file size and number of mounted files per binding level.
- Ensure Vault credentials are refreshed before expiry and logged without exposing secrets.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

### Audit Logging and Reconciliation
- Qoder Hooks support command and http handlers.
- Recommended hook triggers:
  - UserPromptSubmit: capture incoming prompts.
  - PostToolUse: capture tool execution outcomes.
  - Stop: capture session lifecycle completion.
- Hook handlers should forward structured audit events to a centralized log platform.
- Audit records should include identity_id, session_id, template_id, timestamp, event type, and outcome, without including secrets.

Implementation guidance:
- Use idempotent audit collectors to handle duplicate events during stream recovery.
- Correlate events across Backend Server logs and Qoder event streams.
- Retain audit logs according to regulatory and business requirements.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

### Custom Tool Callback Security
Custom tools execute in the Backend Server and bridge to business systems. The flow pauses the Session while waiting for results and resumes after submitting the result.

Security considerations:
- Validate tool inputs and outputs strictly.
- Apply least privilege to business system integrations.
- Implement idempotency keys for write operations.
- Log tool names, parameters (sanitized), and outcomes without sensitive data.

```mermaid
sequenceDiagram
participant Backend as "Backend Server"
participant Gateway as "Forward API Gateway"
participant Cloud as "Agent Loop"
participant Tool as "Tool Handler"
participant Business as "B3 Business System"
Backend->>Gateway : POST /sessions/{id}/events with user.message
Gateway-->>Cloud : user.message
Cloud-->>Gateway : agent.custom_tool_use
Gateway-->>Backend : session.status_idle requires_action
Backend->>Tool : Execute lookup_order(order_id)
Tool->>Business : Query order status
Business-->>Tool : Order result
Tool-->>Backend : Structured result
Backend->>Gateway : POST /sessions/{id}/events with user.custom_tool_result
Gateway-->>Cloud : Resume processing
Cloud-->>Gateway : agent.message reply
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

## Dependency Analysis
The security dependencies are centered around token issuance and scoped access:
- Backend Server depends on Secrets Store for SA Key.
- Backend Server depends on Token Exchange for Administrator SAT and Identity SAT.
- Backend Server depends on Forward API Gateway for admin and session operations.
- Cloud Agents depend on Vault for MCP credentials and on Policies for tool permissions.
- Audit hooks depend on command or HTTP handlers for external logging.

```mermaid
graph LR
Secrets["Secrets Store"] --> Backend["Backend Server"]
Backend --> Exchange["Token Exchange"]
Backend --> Gateway["Forward API Gateway"]
Gateway --> Cloud["Qoder Cloud Agents"]
Cloud --> Vault["Vaults"]
Cloud --> Policies["Policies"]
Backend --> Hooks["Audit Hooks"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

## Performance Considerations
- Token caching reduces repeated exchanges but must respect expiration and revocation.
- Identity SAT TTL should balance security and latency; shorter TTLs increase overhead.
- SSE stream recovery should implement exponential backoff and idempotent event submission.
- Voice conversation handling should buffer audio frames efficiently and handle interruptions without leaking state.
- Audit hooks should be asynchronous and non-blocking to avoid impacting session latency.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common security-related issues and resolutions:
- SA Key rotation failures:
  - Verify secrets store connectivity and permissions.
  - Confirm new SA Key is valid and not revoked.
- Administrator SAT expiration:
  - Refresh before 12-hour limit.
  - Check scope includes qca.access and forward.access.
- Identity SAT invalidation:
  - Reissue after revocation or TTL expiry.
  - Ensure correct identity_id mapping.
- Vault credential refresh errors:
  - Validate OAuth refresh details and expiry timestamps.
  - Ensure mcp_server_url matches the configured service.
- Audit hook failures:
  - Check command handler availability and HTTP endpoint reachability.
  - Validate payload structure and idempotency.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-168](file://B3Networks Qoder Integration Architecture.html#L126-L168)
- [B3Networks Qoder Integration Architecture.html:169-200](file://B3Networks Qoder Integration Architecture.html#L169-L200)

## Conclusion
The B3Networks Qoder Integration implements a robust, multi-layered security model built around a protected SA Key and short-lived tokens. Administrator SATs govern account-level operations, while Identity SATs confine per-user access to Sessions, configuration, and Vaults. Secure communication is enforced through HTTPS and WebSocket channels, and audit hooks provide comprehensive observability. Proper configuration, strict scope management, and disciplined token lifecycle handling are essential to maintaining strong security posture.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Security Best Practices Checklist
- Store SA Key exclusively in a secrets store accessible only to the Backend Server.
- Use least privilege scopes for both Administrator SAT and Identity SAT.
- Set conservative TTLs for Identity SATs based on operational needs.
- Revoke Identity SATs promptly upon session termination or suspected compromise.
- Enable Vault credentials only for required services and owners.
- Configure audit hooks for prompt submission, tool use, and session stop.
- Validate and sanitize all inputs to custom tools and business systems.
- Enforce TLS for all outbound connections and verify certificates.
- Monitor token issuance, revocation, and usage endpoints for anomalies.
- Test stream recovery, callback idempotency, and voice interruption handling.

[No sources needed since this section provides general guidance]
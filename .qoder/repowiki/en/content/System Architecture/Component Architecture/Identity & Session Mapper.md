# Identity & Session Mapper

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
This document explains the Identity & Session Mapper component within the B3Networks integration with Qoder Cloud Agents. The mapper is responsible for:
- Mapping external user identities to internal identity IDs.
- Mapping conversations to session IDs.
- Managing per-user session state and conversation context.
- Enforcing multi-user isolation so that each end user has isolated sessions.
- Supporting user registration, session creation, and cleanup.
- Addressing security considerations around identity isolation and performance optimization for concurrent sessions.

The design is part of a Backend Server integration service that sits between AgentDuet channels and Qoder Cloud Agents in Forward Mode.

## Project Structure
The repository contains an architecture guide describing the target system. The Identity & Session Mapper is one of several components inside the Backend Server, alongside the AgentDuet SDK Adapter, Forward Client, Tool Handlers, Token Manager, and Admin Module. A Mapping Store outside the Backend Server holds the mappings from external identifiers to internal identity IDs and from conversations to session IDs.

```mermaid
graph TB
Channels["Channels<br/>Telkomsel Network · WhatsApp"] --> AgentDuet["AgentDuet<br/>Telecom Layer"]
AgentDuet --> Backend["Backend Server"]
subgraph "Backend Server"
Adapter["AgentDuet SDK Adapter"]
Mapper["Identity and Session Mapper"]
Client["Forward Client"]
Tools["Tool Handlers"]
Tokens["Token Manager"]
Admin["Admin Module"]
end
MappingStore["Mapping Store<br/>external_id → identity_id<br/>conversation → session_id"]
Qoder["Qoder Cloud Agents<br/>Forward API · Realtime API"]
AgentDuet --> Adapter
Adapter --> Mapper
Mapper --> Client
Client --> Qoder
Mapper --> MappingStore
Tools --> Client
Tokens --> Client
Admin --> Client
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

## Core Components
The Identity & Session Mapper is a focused component with two primary responsibilities:
- Identity mapping: resolve an external user identifier to an internal identity ID used by Qoder Cloud Agents.
- Conversation-to-session mapping: associate a channel conversation with a Qoder session ID.

It works closely with:
- AgentDuet SDK Adapter: receives inbound messages and connection events.
- Forward Client: creates and manages sessions on Qoder Cloud Agents.
- Mapping Store: persists identity and conversation mappings.
- Token Manager: obtains short-lived tokens scoped per identity.
- Tool Handlers: execute business actions tied to a specific session.

Key behaviors derived from the architecture:
- Each end user corresponds to one Identity in Qoder.
- Each conversation maps to one Session.
- The Backend Server creates a Session on Cloud Agents for each conversation using a Template and an Identity.
- Data and resources in Qoder are isolated by Identity.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

## Architecture Overview
The Identity & Session Mapper participates in the end-to-end flow from channel input to agent execution and back.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AgentDuet as "AgentDuet"
participant Adapter as "AgentDuet SDK Adapter"
participant Mapper as "Identity and Session Mapper"
participant Store as "Mapping Store"
participant Client as "Forward Client"
participant Qoder as "Qoder Cloud Agents"
Channel->>AgentDuet : Inbound message or call
AgentDuet->>Adapter : Session event
Adapter->>Mapper : Resolve external identity and conversation
Mapper->>Store : Lookup external_id → identity_id
Store-->>Mapper : identity_id
Mapper->>Store : Lookup conversation → session_id
alt Existing session
Store-->>Mapper : session_id
Mapper->>Client : Submit user.message to session_id
else New conversation
Mapper->>Client : Create session with template and identity_id
Client-->>Mapper : session_id
Mapper->>Store : Persist conversation → session_id
Mapper->>Client : Submit user.message to session_id
end
Client->>Qoder : HTTPS / SSE events
Qoder-->>Client : agent.message or requires_action
Client-->>Mapper : Event result
Mapper-->>Adapter : Deliver reply through AgentDuet
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

## Detailed Component Analysis

### Identity Mapping Workflow
The mapper resolves an external user identifier to an internal identity ID before creating or reusing a session.

```mermaid
flowchart TD
Start(["Inbound request"]) --> Extract["Extract external_id from channel payload"]
Extract --> Lookup["Lookup external_id in Mapping Store"]
Lookup --> Found{"identity_id found?"}
Found --> |Yes| UseId["Use existing identity_id"]
Found --> |No| Register["Register new Identity via Admin APIs"]
Register --> SaveId["Persist external_id → identity_id"]
SaveId --> UseId
UseId --> NextStep(["Proceed to conversation-to-session mapping"])
```

Operational notes:
- External identifiers come from channels such as Telkomsel NGage numbers or WhatsApp Business Account users.
- Registration uses the Backend Server’s Admin Module and Administrator SAT.
- The Mapping Store must guarantee uniqueness and consistency for external_id to identity_id.

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

### Conversation-to-Session Mapping and Lifecycle
Each conversation is mapped to a session. The lifecycle includes creation, reuse, continuation, and cleanup.

```mermaid
stateDiagram-v2
[*] --> Resolving : "Receive inbound event"
Resolving --> ReuseExisting : "conversation → session_id exists"
Resolving --> CreatingNew : "new conversation"
CreatingNew --> Active : "session created"
ReuseExisting --> Active : "lookup succeeded"
Active --> RequiresAction : "agent.custom_tool_use"
RequiresAction --> Active : "user.custom_tool_result submitted"
Active --> IdleEndTurn : "agent.message with end_turn"
IdleEndTurn --> Active : "next user.message"
Active --> Terminated : "cancel or termination"
RequiresAction --> Terminated : "cancel or termination"
```

Lifecycle rules:
- Initial state after creation is idle.
- Running state indicates the agent loop is active.
- Requires action means the agent is waiting for a client result; the Backend Server executes custom tools and submits results.
- End turn completes a turn; the next user message starts a new turn.
- Termination occurs when cancelled or terminated.

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

### Multi-User Design Pattern and Data Isolation
The system follows a strict multi-user pattern:
- One Identity per end user.
- One Session per conversation.
- Resources in Qoder are isolated by Identity.
- The Backend Server authenticates the end user through the channel and maps it to an Identity.

```mermaid
erDiagram
EXTERNAL_USER {
string external_id PK
string channel_type
string channel_identifier
}
INTERNAL_IDENTITY {
string identity_id PK
string name
string status
}
CONVERSATION {
string conversation_key PK
string channel_type
string channel_identifier
}
SESSION {
string session_id PK
string identity_id FK
string status
timestamp created_at
timestamp updated_at
}
EXTERNAL_USER ||--|| INTERNAL_IDENTITY : "maps to"
CONVERSATION ||--|| SESSION : "maps to"
INTERNAL_IDENTITY ||--o{ SESSION : "owns"
```

Isolation guarantees:
- Identity-scoped tokens (Identity SAT) limit access to sessions and configuration for that Identity only.
- Qoder isolates files, memory, and drive by Identity.
- Usage aggregation is available by Identity and Template.

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

### User Registration Flow
When an external user is not yet mapped:
1. Extract external_id from the inbound channel event.
2. Check Mapping Store for existing identity_id.
3. If missing, register a new Identity using the Admin Module.
4. Persist external_id → identity_id in Mapping Store.
5. Proceed to conversation-to-session mapping.

Security considerations:
- Registration should validate the channel’s authentication of the end user.
- Idempotency is important to avoid duplicate identities for the same external_id.
- Audit registration operations through organization audit logs where applicable.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

### Session Creation and Continuation Flow
For a new conversation:
1. Resolve identity_id from external_id.
2. Create a Session on Qoder Cloud Agents using a Template and the resolved identity_id.
3. Persist conversation → session_id in Mapping Store.
4. Submit the first user.message to the new session.

For subsequent messages:
1. Look up conversation → session_id.
2. Submit user.message to the existing session.
3. Handle agent responses, including tool calls and replies.

Cleanup:
- Sessions can be terminated explicitly or reach terminal states.
- Mapping Store entries may be retained for audit and reconciliation.
- Cleanup policies should consider retention requirements and usage reconciliation windows.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

### Security Considerations for Identity Isolation
- Authentication: The channel and Backend Server authenticate the end user before mapping to an Identity.
- Authorization: Identity SATs are scoped to a single Identity and restrict access to that Identity’s sessions, configuration, and Vaults.
- Token management: Administrator SATs manage templates, identities, and usage; Identity SATs manage runtime sessions.
- Data isolation: Qoder isolates files, memory, and drive by Identity.
- Auditability: Events carry session-level identifiers and can be audited; administrative operations are recorded.

Best practices:
- Never mix external identifiers across identities.
- Validate and sanitize channel payloads before mapping.
- Rotate SA Keys and revoke tokens according to policy.
- Log and monitor mapping failures and token refreshes.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

### Performance Optimization for Concurrent Sessions
- Cache identity mappings: Keep recent external_id → identity_id mappings in process memory with a bounded cache and persistence fallback.
- Cache conversation-to-session mappings: Maintain active conversation → session_id mappings per process instance.
- Connection pooling: Reuse HTTP connections to Qoder Forward API and AgentDuet SDK endpoints.
- Concurrency control: Limit concurrent session creations and tool executions per identity to prevent overload.
- Backoff and retries: Implement retry with exponential backoff for transient network errors.
- Streaming events: Use SSE consumption efficiently and batch processing where appropriate.
- Resource limits: Apply per-identity quotas and session budgets to protect system stability.

[No sources needed since this section provides general guidance]

## Dependency Analysis
The Identity & Session Mapper depends on several components and services:

```mermaid
graph LR
Mapper["Identity and Session Mapper"] --> Store["Mapping Store"]
Mapper --> Adapter["AgentDuet SDK Adapter"]
Mapper --> Client["Forward Client"]
Client --> Qoder["Qoder Cloud Agents"]
Mapper --> Tokens["Token Manager"]
Mapper --> Admin["Admin Module"]
Admin --> Qoder
Tokens --> Qoder
```

Coupling and cohesion:
- Mapper is cohesive around identity and session resolution.
- It delegates session I/O to Forward Client and telecom I/O to AgentDuet SDK Adapter.
- Admin Module and Token Manager provide administrative and authorization capabilities.

Potential risks:
- Circular dependencies should be avoided between Mapper, Client, and Adapter.
- Mapping Store must be highly available and consistent.
- Token Manager must handle expiration and refresh without blocking session flows.

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

## Performance Considerations
- Use fast in-memory caches for identity and session mappings with TTL-based eviction.
- Batch usage reconciliation calls to minimize overhead.
- Monitor SSE stream latency and adjust consumer concurrency.
- Profile tool handler execution time and optimize business API calls.
- Track session lifecycle metrics: creation time, first reply time, active seconds, and credits consumed.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing identity mapping:
  - Symptom: Cannot resolve external_id to identity_id.
  - Action: Verify Mapping Store entry; trigger registration if missing; check channel authentication.
- Missing session mapping:
  - Symptom: Cannot find session_id for conversation.
  - Action: Create a new session; persist mapping; verify template and identity configuration.
- Token expiration:
  - Symptom: Requests to Qoder fail due to expired Identity SAT.
  - Action: Refresh Identity SAT; ensure Token Manager handles rotation.
- Session stuck in requires_action:
  - Symptom: Agent waits for tool result but no callback arrives.
  - Action: Check tool handler logic; deduplicate tool call event IDs; submit user.custom_tool_result.
- Cleanup failures:
  - Symptom: Orphaned sessions or stale mappings.
  - Action: Run reconciliation jobs; remove or archive stale mappings; terminate orphaned sessions.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:101-203](file://B3Networks Qoder Integration Architecture.html#L101-L203)

## Conclusion
The Identity & Session Mapper is central to secure, scalable multi-user operation in the B3Networks integration with Qoder Cloud Agents. It ensures that external identities are consistently mapped to internal identities, that conversations are reliably associated with sessions, and that data remains isolated per user. By following the workflows, security practices, and performance recommendations outlined here, operators can maintain robust session lifecycles, support concurrent users safely, and keep the system observable and reconcilable.

[No sources needed since this section summarizes without analyzing specific files]
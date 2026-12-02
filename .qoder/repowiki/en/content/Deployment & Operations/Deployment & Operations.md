# Deployment & Operations

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)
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
This document provides operational guidance for deploying and managing the B3Networks Qoder Integration. It focuses on environment setup, configuration management, monitoring and observability, troubleshooting, scaling, disaster recovery, security hardening, compliance, maintenance, and operational runbooks. The integration moves the Agent Runtime to Qoder Cloud Agents in Forward Mode while keeping channels and the AgentDuet telecom layer unchanged. The Backend Server acts as the integration service that creates Sessions from Templates and Identities, handles authentication, relays voice audio, executes custom tools, and manages observability and audit hooks.

The operational model centers on:
- Channels reaching AgentDuet, which forwards traffic to the Backend Server.
- The Backend Server creating and managing Sessions with Qoder Cloud Agents via the Forward API.
- Identity-scoped tokens for session access and administrator tokens for administrative operations.
- Optional voice conversations over a Realtime WebSocket interface.
- Audit hooks and usage aggregation for compliance and cost visibility.

[No sources needed since this section summarizes without analyzing specific files]

## Project Structure
The repository contains an architecture guide describing the target deployment topology, component responsibilities, authentication flows, message flows, voice conversation handling, file binding, API endpoints, pilot scope, and references. Operationally, the Backend Server is the primary deployable component on the B3Networks side. External managed services include Qoder Cloud Agents, the Forward API Gateway, Token Issuance, Admin APIs, MCP Connector, and business systems accessed through MCP or custom tools.

```mermaid
graph TB
Channels["Channels<br/>Telkomsel Network · WhatsApp"] --> AgentDuet["AgentDuet<br/>Telecom Layer"]
AgentDuet --> BackendServer["Backend Server<br/>Integration Service"]
BackendServer --> ForwardAPI["Forward API Gateway<br/>api.qoder.com/api/v1/forward"]
BackendServer --> SecretsStore["Secrets Store<br/>SA Key"]
BackendServer --> BusinessSystems["Business Systems<br/>Orders · CRM · Internal APIs"]
BackendServer --> MappingStore["Mapping Store<br/>external_id → identity_id<br/>conversation → session_id"]
ForwardAPI --> QoderCloudAgents["Qoder Cloud Agents<br/>Fully Managed · Forward Mode"]
QoderCloudAgents --> ModelCatalog["Model Catalog<br/>Includes Qwen series"]
QoderCloudAgents --> Sandbox["Managed Sandbox<br/>Ubuntu 22.04"]
QoderCloudAgents --> UsageAggregation["Usage Aggregation<br/>By Template and Identity"]
QoderCloudAgents --> PoliciesVault["Policies · Vault<br/>Tool permissions · Credentials"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Core Components
Operational components and their responsibilities:
- AgentDuet: Telecom layer providing numbers, voice, messaging, session and connection management.
- Backend Server: Integration service implementing the AgentDuet SDK adapter, identity and session mapping, Forward client, tool handlers, token manager, admin module, and audit hooks.
- Qoder Cloud Agents: Fully managed runtime executing agent loops, planning, tool routing, validation, sandboxed execution, and usage aggregation.
- Forward API Gateway: Entry point for sessions, events, realtime voice, files, usage, and admin operations.
- Secrets Store: Stores the long-lived SA Key used by the Backend Server to issue short-lived tokens.
- Business Systems: Internal APIs and MCP services invoked by custom tools or directly by agents.
- Mapping Store: Persists mappings between external identifiers and internal identities/sessions.

Key operational concerns:
- Authentication uses SA Key to obtain Administrator SAT and Identity SAT.
- Sessions are created per conversation using Template and Identity.
- Voice conversations use a dedicated Realtime API over WebSocket.
- Audit hooks can invoke commands or HTTP endpoints at key lifecycle points.
- Usage is aggregated by Template and Identity for billing and compliance.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Architecture Overview
The target architecture replaces the Host Agent runtime with Qoder Cloud Agents while retaining AgentDuet for telecom access. The Backend Server becomes the integration service responsible for:
- Adapting inbound sessions and text replies through the AgentDuet SDK.
- Relaying call audio between AgentDuet and the Forward Realtime API.
- Managing identity and session mappings.
- Creating and consuming SSE event streams for sessions.
- Executing custom tools against business systems.
- Managing tokens (Administrator SAT and Identity SAT).
- Providing admin capabilities for templates, identities, and usage.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AgentDuet as "AgentDuet"
participant Backend as "Backend Server"
participant Forward as "Forward API Gateway"
participant QCA as "Qoder Cloud Agents"
Channel->>AgentDuet : Inbound message/call
AgentDuet->>Backend : Session/message via SDK
Backend->>Forward : Create session (template_id, identity_id)
Forward-->>Backend : Session ID
Backend->>Forward : Submit user.message
Forward->>QCA : Agent loop processes request
QCA-->>Forward : agent.message / tool_use
Forward-->>Backend : SSE event stream
Backend->>AgentDuet : Deliver reply / relay audio
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Detailed Component Analysis

### Authentication and Token Management
Operational flow:
- Startup: Backend Server reads the SA Key from the configured secrets store.
- Administrator SAT: Backend Server exchanges the SA Key for an Administrator SAT used for admin APIs (templates, identities, usage).
- Identity SAT: For each end user, Backend Server requests an Identity SAT scoped to that identity’s sessions and configuration.
- Token lifetime: Both Administrator SAT and Identity SAT are short-lived, up to 12 hours; Identity SAT TTL can be configured per issuance.
- Storage: Tokens are kept in process memory; SA Key remains in the secrets store.

```mermaid
sequenceDiagram
participant Secrets as "Secrets Store"
participant Backend as "Backend Server"
participant TokenExchange as "Token Exchange"
participant Forward as "Forward API Gateway"
Secrets-->>Backend : SA Key
Backend->>TokenExchange : POST /serviceToken/exchange (Bearer SA Key)
TokenExchange-->>Backend : Administrator SAT
Backend->>Forward : Admin request (Authorization : Bearer Administrator SAT)
Backend->>Forward : POST /identities/{id}/service_account_tokens (Bearer SA Key)
Forward-->>Backend : Identity SAT + auth_token_id
Backend->>Forward : Session request (Authorization : Bearer Identity SAT)
Forward-->>Backend : 200 or SSE event stream
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

Operational notes:
- Rotate or revoke the SA Key in the console when necessary.
- Implement token caching and renewal logic in the Backend Server.
- Use revocation endpoints to invalidate Identity SATs if compromised.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Message Flow and Session Lifecycle
Operational flow:
- Mapping: Map external identifiers to identity_id and conversation to session_id.
- Session creation: Create a session using template_id and identity_id.
- Event submission: Send user.message and other events to the session.
- Event consumption: Consume the SSE event stream for agent.message, tool_use, and outcomes.
- Tool execution: Execute custom tools against business systems or AgentDuet session actions.

```mermaid
flowchart TD
Start(["Inbound Message"]) --> MapIdentity["Map external_id to identity_id"]
MapIdentity --> MapConversation["Map conversation to session_id"]
MapConversation --> CreateSession["Create session (template_id, identity_id)"]
CreateSession --> SubmitEvent["Submit user.message"]
SubmitEvent --> StreamEvents["Consume SSE event stream"]
StreamEvents --> ToolUse{"agent.custom_tool_use?"}
ToolUse --> |Yes| ExecuteTool["Execute custom tool"]
ToolUse --> |No| DeliverReply["Deliver agent.message via AgentDuet"]
ExecuteTool --> SubmitResult["Submit user.custom_tool_result"]
SubmitResult --> StreamEvents
DeliverReply --> End(["End"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

Operational notes:
- Ensure idempotency for write operations using Idempotency-Key headers.
- Handle SSE disconnects with retry backoff and stream recovery.
- Track first response latency from message submission to agent.message.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Voice Conversations
Operational flow:
- Conversation creation: POST /realtime/conversations with identity_id, template_id, and Idempotency-Key.
- WebSocket connection: GET /realtime?conversation_id=… with Authorization: Bearer Identity SAT.
- Audio relay: Backend Server adapts call audio to PCM16 formats (16 kHz input, 24 kHz output).
- Events: Receive transcript.delta/final, work events, audio.delta/done, playback receipts, and connection close.

```mermaid
sequenceDiagram
participant AgentDuet as "AgentDuet"
participant Backend as "Backend Server"
participant Realtime as "Forward Realtime API"
Backend->>Realtime : POST /realtime/conversations
Realtime-->>Backend : 201 conversation_id
Backend->>Realtime : GET /realtime?conversation_id=...
Realtime-->>Backend : voice.ready
AgentDuet->>Backend : Caller speech
Backend->>Realtime : audio.append (PCM16 16kHz Base64)
Realtime-->>Backend : transcript.final
Realtime-->>Backend : work.accepted/running/completed
Realtime-->>Backend : audio.delta/done (PCM16 24kHz Base64)
Backend->>AgentDuet : Play spoken reply
Backend->>Realtime : connection.close
Realtime-->>Backend : connection.closed
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:201-203](file://B3Networks%20Qoder%20Integration%20Architecture.html#L201-L203)

Operational notes:
- Limit connections to 60 minutes; implement reconnection logic.
- Handle interruptions and playback receipts carefully.
- Monitor latency from end of caller speech to first audio.delta.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:201-203](file://B3Networks%20Qoder%20Integration%20Architecture.html#L201-L203)

### File Binding and Knowledge Retrieval
Operational flow:
- Upload documents up to 500 MiB via POST /files.
- Bind files to Template, Identity Config, or Session.
- Agent reads files using the built-in Read tool within the sandbox.
- For multi-document scenarios, connect a retrieval service through a custom tool or MCP.

```mermaid
flowchart TD
Upload["Upload document (POST /files)"] --> Bind["Bind to Template/Identity/Session"]
Bind --> Mount["Mount at /data/workspace/<file-name>"]
Mount --> ReadTool["Agent uses Read tool"]
ReadTool --> Answer["Return answer based on file"]
Answer --> End(["End"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:201-203](file://B3Networks%20Qoder%20Integration%20Architecture.html#L201-L203)

Operational notes:
- Enforce access control per identity and template.
- Use regional storage for enterprise documents.
- Integrate vector stores or Model Studio for advanced retrieval.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:201-203](file://B3Networks%20Qoder%20Integration%20Architecture.html#L201-L203)

### Observability, Audit, and Reconciliation
Operational flow:
- Use Qoder Hooks to trigger audit collection at UserPromptSubmit, PostToolUse, and Stop events.
- Configure hook handlers as command or http types.
- Retrieve prompts and replies by user and session via log platforms.
- Aggregate usage by Template and Identity through usage endpoints.

```mermaid
flowchart TD
HookTrigger["Hook Trigger<br/>UserPromptSubmit / PostToolUse / Stop"] --> AuditCollector["Audit Collector<br/>Command or HTTP Handler"]
AuditCollector --> LogPlatform["Log Platform<br/>Prompts, Replies, Tool Results"]
LogPlatform --> Compliance["Compliance Reporting"]
Compliance --> End(["End"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

Operational notes:
- Pin hook handler versions and ensure availability.
- Implement retries and dead-letter queues for failed audit submissions.
- Correlate audit logs with session IDs and identity IDs.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### API Reference and SDK Configuration
Operational flow:
- Base URL: https://api.qoder.com/api/v1/forward.
- Key endpoints: environments, templates, identities, sessions, events, files, usage, realtime.
- Python SDK: qca-sdk with Forward client and ServiceAccountCredential.
- Environment variables: QODER_SA_KEY for SA Key configuration.

```mermaid
classDiagram
class ForwardClient {
+base_url
+credential
+create_session(template_id, identity_id)
+submit_event(session_id, event)
+consume_events_stream(session_id)
}
class ServiceAccountCredential {
+from_env(region, scopes)
+token_cache
}
class TokenManager {
+get_administrator_sat()
+get_identity_sat(identity_id, ttl_seconds)
+revoke_auth_token(auth_token_id)
}
ForwardClient --> ServiceAccountCredential : "uses"
TokenManager --> ServiceAccountCredential : "uses"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

Operational notes:
- Pin SDK version in dependency files.
- Use Idempotency-Key for write operations.
- Serialize event objects using JSON mode for persistence.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Dependency Analysis
Component dependencies and relationships:
- Backend Server depends on AgentDuet SDK for telecom integration.
- Backend Server depends on Forward API for session management, events, realtime voice, and admin operations.
- Backend Server depends on Secrets Store for SA Key.
- Backend Server depends on Business Systems for custom tool execution.
- Qoder Cloud Agents depend on Model Catalog, Managed Sandbox, and Policies/Vault.
- Audit hooks depend on external command handlers or HTTP endpoints.

```mermaid
graph LR
Backend["Backend Server"] --> AgentDuetSDK["AgentDuet SDK"]
Backend --> ForwardAPI["Forward API"]
Backend --> Secrets["Secrets Store"]
Backend --> Business["Business Systems"]
QCA["Qoder Cloud Agents"] --> Models["Model Catalog"]
QCA --> Sandbox["Managed Sandbox"]
QCA --> Policies["Policies · Vault"]
Audit["Audit Hooks"] --> Handlers["Command/HTTP Handlers"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Performance Considerations
Operational performance factors:
- Concurrency: Run sessions in parallel at target concurrency levels; monitor resource utilization.
- Latency: Measure time from message submission to first agent.message and from end of caller speech to first audio.delta.
- Retry logic: Implement exponential backoff for SSE disconnections and network failures.
- Token caching: Cache Administrator SAT and Identity SAT to reduce token exchange overhead.
- Audio frame sizing: Keep frames under 256 KiB for realtime voice messages.
- Resource isolation: Use separate processes or containers per high-concurrency workload.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Authentication failures:
  - Verify SA Key validity and rotation status.
  - Check Administrator SAT and Identity SAT issuance and revocation.
  - Validate scopes and base URL configuration.
- Message delivery problems:
  - Inspect SSE stream connectivity and retry behavior.
  - Confirm session creation and event submission success.
  - Validate tool execution results and callback idempotency.
- Performance bottlenecks:
  - Monitor CPU, memory, and network utilization.
  - Analyze latency metrics for first response and audio delta.
  - Scale horizontally by adding Backend Server instances.
- Voice conversation issues:
  - Check WebSocket connection stability and reconnection logic.
  - Validate audio format conversion (16 kHz input, 24 kHz output).
  - Review interruption handling and playback receipts.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)
- [B3Networks Qoder Integration Architecture.html:201-203](file://B3Networks%20Qoder%20Integration%20Architecture.html#L201-L203)

## Conclusion
The B3Networks Qoder Integration leverages Qoder Cloud Agents in Forward Mode to provide scalable, secure, and observable AI-powered interactions across telecom channels. Operational success depends on proper authentication management, robust session and event handling, reliable voice audio relay, comprehensive audit logging, and proactive monitoring. By following the deployment topology, scaling considerations, and operational runbooks outlined in this document, teams can maintain high availability, meet compliance requirements, and deliver consistent user experiences.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Environment Setup Requirements
- Infrastructure prerequisites:
  - Container orchestration platform (Kubernetes recommended).
  - Secrets management solution for SA Key storage.
  - Logging and metrics collection infrastructure.
  - Network connectivity to AgentDuet, Forward API Gateway, and business systems.
- Dependency installation:
  - Install qca-sdk and pin version in dependency files.
  - Configure environment variables (QODER_SA_KEY).
  - Set up audit hook handlers (command or HTTP endpoints).
- Configuration management:
  - Define Templates, Identities, and Identity Configs.
  - Configure MCP servers and credentials in Vaults.
  - Set up usage aggregation and reporting.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Monitoring and Observability
- Logging:
  - Capture session lifecycle events, tool executions, and audit hook invocations.
  - Correlate logs with session IDs and identity IDs.
- Metrics collection:
  - Track session count, active time, Credits usage by Template and Identity.
  - Monitor latency metrics for message and voice responses.
  - Alert on error rates, timeout occurrences, and resource exhaustion.
- Alerting strategies:
  - Set alerts for authentication failures, SSE disconnections, and token expiration.
  - Monitor audit hook delivery failures and retry limits.
  - Alert on performance degradation beyond SLA thresholds.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Security Hardening and Compliance
- Security measures:
  - Restrict SA Key access and rotate regularly.
  - Use least-privilege scopes for Administrator SAT and Identity SAT.
  - Encrypt data in transit and at rest.
  - Implement network policies and firewall rules.
- Compliance requirements:
  - Enable audit logging for all sensitive operations.
  - Retain logs according to regulatory requirements.
  - Perform regular access reviews and audits.
- Audit logging:
  - Configure Qoder Hooks for comprehensive audit trails.
  - Integrate with centralized log management platforms.
  - Generate compliance reports from audit data.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Maintenance Tasks and Backup Procedures
- Maintenance tasks:
  - Regularly update SDK versions and security patches.
  - Monitor token expiration and automate renewal.
  - Review and optimize Templates and Identity Configs.
  - Clean up unused files and sessions.
- Backup procedures:
  - Backup mapping store data and configuration.
  - Preserve audit logs and compliance records.
  - Document secrets rotation procedures.
- Upgrade paths:
  - Test upgrades in staging environments.
  - Plan zero-downtime deployments with rolling updates.
  - Validate backward compatibility of API changes.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Disaster Recovery Procedures
- Recovery objectives:
  - RTO (Recovery Time Objective): Minimize downtime for critical services.
  - RPO (Recovery Point Objective): Limit data loss to acceptable thresholds.
- Recovery steps:
  - Restore mapping store from backups.
  - Reinitialize secrets and tokens.
  - Restart Backend Server instances and reconnect to AgentDuet.
  - Validate session continuity and event stream recovery.
- Testing:
  - Conduct regular disaster recovery drills.
  - Simulate network partitions and service outages.
  - Document lessons learned and update procedures.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Operational Runbooks
- Incident response:
  - Authenticate failure: Verify SA Key, check token issuance endpoints, validate scopes.
  - Message delivery failure: Inspect SSE stream, retry logic, and tool execution results.
  - Performance degradation: Monitor resource utilization, scale horizontally, optimize latency.
- System health checks:
  - Health endpoint verification for Backend Server.
  - Connectivity tests to AgentDuet, Forward API, and business systems.
  - Token refresh and expiration monitoring.
  - Audit hook delivery status and error rates.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)
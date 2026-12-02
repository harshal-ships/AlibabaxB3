# Maintenance & Upgrade Procedures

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
This document provides maintenance and upgrade procedures for the B3Networks Qoder Integration. It focuses on routine operational tasks, upgrade strategies, backup and recovery, disaster recovery planning, rollback procedures, compatibility matrices, and operational runbooks. The guidance is grounded in the integration architecture where the Backend Server acts as the integration service between AgentDuet channels and Qoder Cloud Agents in Forward Mode.

The scope includes:
- Routine maintenance: database cleanup, log rotation, certificate renewal, dependency updates.
- Upgrades: system components, SDK versions, configuration migrations.
- Backup and recovery: critical data, configuration files, session state.
- Disaster recovery: failover procedures and data restoration.
- Rollback strategies and version compatibility matrices.
- Maintenance schedules, automation scripts, and operational runbooks.

## Project Structure
The repository contains an architectural guide that defines the runtime components and their interactions. The Backend Server hosts the integration logic, including the AgentDuet SDK adapter, identity and session mapping, forward client, tool handlers, token manager, and admin module. Qoder Cloud Agents provide the managed agent runtime, model catalog, sessions, sandbox, MCP connector, and usage aggregation.

```mermaid
graph TB
subgraph "Channels"
Telco["Telkomsel Network"]
WhatsApp["WhatsApp"]
end
subgraph "AgentDuet and B3 Resources"
AD["AgentDuet<br/>Telecom Layer"]
MapStore["Mapping Store<br/>external_id → identity_id<br/>conversation → session_id"]
B3Sys["B3 Business Systems"]
Secrets["Secrets Store"]
MCP["Business MCP Services"]
end
subgraph "Backend Server"
Adapter["AgentDuet SDK Adapter"]
Mapper["Identity and Session Mapper"]
FC["Forward Client"]
Tools["Tool Handlers"]
TokenMgr["Token Manager"]
Admin["Admin Module"]
end
subgraph "Qoder Cloud Agents"
GW["Forward API Gateway"]
RTAPI["Realtime API (Beta)"]
FL["Forward Layer"]
AL["Agent Loop"]
MC["Model Catalog"]
SS["Sessions and Events"]
SB["Managed Sandbox"]
Files["Files · Memory · Drive"]
Usage["Usage Aggregation"]
Pol["Policies · Vault"]
MCPConn["MCP Connector"]
end
Telco --> AD
WhatsApp --> AD
AD --> Adapter
Adapter --> Mapper
Mapper --> FC
FC --> GW
FC --> RTAPI
Tools --> B3Sys
Tools --> MCP
TokenMgr --> Secrets
Admin --> GW
GW --> FL
FL --> AL
AL --> MC
AL --> SS
AL --> SB
AL --> Files
AL --> Usage
AL --> Pol
AL --> MCPConn
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Core Components
The following components are central to maintenance and upgrades:

- Backend Server
  - AgentDuet SDK Adapter: inbound sessions, text replies, call audio relay.
  - Identity and Session Mapper: maps external identifiers to identity and conversation to session.
  - Forward Client: session creation, event submission, SSE consumption, retry backoff.
  - Tool Handlers: custom tools invoking business APIs and AgentDuet session actions.
  - Token Manager: retrieves SA Key from secrets store, issues Administrator SAT and Identity SATs.
  - Admin Module: templates, identities, usage readout.

- Qoder Cloud Agents
  - Forward API Gateway and Realtime API (Beta).
  - Forward Layer, Agent Loop, Model Catalog.
  - Sessions and Events, Managed Sandbox, Files/Memory/Drive.
  - Usage Aggregation, Policies/Vault, MCP Connector.

Operational implications:
- Token Manager requires secure access to the secrets store and reliable connectivity to the token issuance endpoints.
- Forward Client must handle retries and backoff for SSE streams and REST calls.
- Mapping Store persists identity and session mappings; it requires regular backups and cleanup.
- Admin Module depends on administrator SAT for template and identity management.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Architecture Overview
The integration moves the agent runtime to Qoder Cloud Agents while keeping channels and AgentDuet unchanged. The Backend Server becomes the integration service, handling authentication, session lifecycle, tool execution, and observability.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AD as "AgentDuet"
participant BS as "Backend Server"
participant TM as "Token Manager"
participant GW as "Forward API Gateway"
participant SS as "Sessions and Events"
Channel->>AD : Inbound message or voice call
AD->>BS : Session via SDK Adapter
BS->>TM : Retrieve or refresh SATs
TM-->>BS : Administrator SAT / Identity SAT
BS->>GW : Create session or submit events
GW-->>SS : Event stream or response
SS-->>BS : agent.message / agent.custom_tool_use
BS-->>AD : Reply through AgentDuet
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Detailed Component Analysis

### Authentication and Token Lifecycle
The Backend Server uses an SA Key stored in a secrets store to issue two types of short-lived tokens:
- Administrator SAT: used by the Admin Module for templates, identities, and usage.
- Identity SAT: used for all sessions of one end user.

Both tokens have lifetimes up to 12 hours. Development and testing may use a PAT.

```mermaid
sequenceDiagram
participant Secrets as "Secrets Store"
participant BS as "Backend Server"
participant TM as "Token Manager"
participant TE as "Token Exchange"
participant GW as "Forward API Gateway"
BS->>Secrets : Read SA Key at startup
Secrets-->>BS : SA Key
BS->>TE : POST /api/v1/serviceToken/exchange with SA Key
TE-->>BS : Administrator SAT
BS->>GW : Admin request using Administrator SAT
GW-->>BS : Response
BS->>GW : POST /identities/{id}/service_account_tokens with SA Key
GW-->>BS : Identity SAT + auth_token_id
BS->>GW : Session request using Identity SAT
GW-->>BS : 200 or SSE event stream
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

Maintenance considerations:
- Rotate SA Keys periodically and revoke compromised keys.
- Monitor token expiration and implement automatic refresh before expiry.
- Ensure secrets store availability and least-privilege access.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Message Flow and Voice Conversations
For messaging channels, the Backend Server sends user messages and delivers agent replies through AgentDuet. For voice conversations, the Backend Server relays audio between AgentDuet and the Realtime API (Beta), while Cloud Agents handles speech and background work.

```mermaid
flowchart TD
Start(["Inbound Event"]) --> Type{"Event Type"}
Type --> |Text| SendMsg["Send user.message to Session"]
Type --> |Voice| RelayAudio["Relay PCM16 audio between AgentDuet and Realtime API"]
SendMsg --> ReceiveReply["Receive agent.message"]
RelayAudio --> BackgroundWork["Cloud Agents runs background work"]
ReceiveReply --> Deliver["Deliver reply through AgentDuet"]
BackgroundWork --> Deliver
Deliver --> End(["Complete"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

Operational notes:
- Implement retry backoff for failed deliveries and SSE reconnection.
- Validate audio codecs and sample rates per Realtime API requirements.
- Track background work events for observability and audit.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Tool Handlers and MCP Services
Custom tools execute business APIs and AgentDuet session actions. MCP services are called directly by Cloud Agents via the MCP Connector, with credentials supplied by a Vault.

```mermaid
classDiagram
class ToolHandlers {
+execute_custom_tool(tool_name, params)
+lookup_order(order_id)
+agentduet_session_action(action, payload)
}
class BusinessAPIs {
+orders_api()
+crm_api()
}
class MCPConnector {
+call_mcp_server(server_id, method, params)
+credentials_from_vault()
}
ToolHandlers --> BusinessAPIs : "invokes"
ToolHandlers --> MCPConnector : "delegates MCP calls"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

Maintenance considerations:
- Version business APIs and MCP servers independently; maintain backward compatibility.
- Rotate Vault credentials regularly and monitor access logs.
- Add health checks and circuit breakers for external dependencies.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Identity and Session Mapping
The Mapping Store maintains:
- external_id → identity_id
- conversation → session_id

```mermaid
erDiagram
MAPPING_STORE {
string external_id PK
string identity_id
string conversation_id
string session_id
timestamp created_at
timestamp updated_at
}
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

Maintenance tasks:
- Periodic cleanup of stale mappings beyond retention policies.
- Index optimization for lookups by external_id and conversation_id.
- Backups prior to schema changes or bulk migrations.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Dependency Analysis
Key dependencies include:
- AgentDuet SDK for inbound sessions and text replies.
- Qoder Forward API and Realtime API for session management and voice.
- Secrets store for SA Key and Vault for MCP credentials.
- Business systems and MCP services invoked by tool handlers.

```mermaid
graph LR
BS["Backend Server"] --> ADK["AgentDuet SDK"]
BS --> QG["Qoder Forward API"]
BS --> QR["Qoder Realtime API"]
BS --> SEC["Secrets Store"]
BS --> BUS["Business Systems"]
BS --> MCP["MCP Services"]
QG --> QCA["Qoder Cloud Agents"]
QR --> QCA
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Performance Considerations
- Use connection pooling for database and HTTP clients.
- Cache short-lived tokens near expiry to reduce token exchange overhead.
- Implement exponential backoff and jitter for retries.
- Stream SSE events efficiently and avoid buffering large payloads.
- Monitor CPU, memory, and network utilization across Backend Server and Qoder Cloud Agents.
- Profile tool handler latency and optimize business API calls.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Token issuance failures: verify SA Key validity, network connectivity, and scopes.
- SSE disconnections: implement reconnect logic and validate event ordering.
- Voice audio errors: confirm PCM16 format and sample rate; check firewall and NAT settings.
- Tool handler timeouts: add timeouts, retries, and circuit breakers; review business API health.
- Mapping inconsistencies: reconcile Mapping Store entries with session state and audit logs.

Operational runbook steps:
- Check token manager logs for error codes and refresh cycles.
- Validate secrets store and Vault access permissions.
- Inspect Forward API gateway responses and status codes.
- Review session event streams for missing or duplicate events.
- Correlate logs across Backend Server, AgentDuet, and Qoder Cloud Agents.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Conclusion
The B3Networks Qoder Integration relies on a clear separation of responsibilities: the Backend Server manages integration concerns such as authentication, session lifecycle, tool execution, and observability, while Qoder Cloud Agents provide the managed agent runtime. Robust maintenance and upgrade procedures should focus on token lifecycle management, mapping store hygiene, dependency health, and comprehensive backup and recovery strategies. Automation and monitoring are essential to ensure reliability during routine operations and upgrades.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### A. Routine Maintenance Tasks

- Database Cleanup
  - Purge expired session mappings based on retention policy.
  - Reclaim space and rebuild indexes after bulk deletions.
  - Verify referential integrity and remove orphaned records.

- Log Rotation
  - Configure log rotation by size and age for Backend Server and AgentDuet adapters.
  - Compress rotated logs and archive to long-term storage.
  - Centralize logs for correlation and auditing.

- Certificate Renewal
  - Automate TLS certificate renewal for HTTPS endpoints and internal services.
  - Validate certificate chains and update trust stores.
  - Test SSL/TLS configurations post-renewal.

- Dependency Updates
  - Update AgentDuet SDK and Qoder SDK versions according to compatibility matrix.
  - Patch OS packages and runtime dependencies.
  - Run security scans and regression tests after updates.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### B. Upgrade Procedures

- System Components
  - Plan maintenance windows and notify stakeholders.
  - Deploy Backend Server updates with zero-downtime strategy (blue/green or rolling).
  - Validate health checks and smoke tests post-deployment.

- SDK Versions
  - Review changelogs for breaking changes in AgentDuet SDK and Qoder SDK.
  - Update environment variables and configuration accordingly.
  - Perform integration tests against staging environments.

- Configuration Migrations
  - Migrate templates and identities using Admin Module.
  - Validate token scopes and permissions after migration.
  - Roll back configuration if validation fails.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### C. Backup and Recovery Procedures

- Critical Data
  - Back up Mapping Store daily and incrementally during peak hours.
  - Encrypt backups and store in geographically separate locations.
  - Test restore procedures quarterly.

- Configuration Files
  - Version control templates, identities, and environment configurations.
  - Securely back up secrets references and vault pointers.
  - Validate configuration syntax before applying changes.

- Session State
  - Capture session snapshots for active conversations when required.
  - Preserve event streams for audit and reconciliation.
  - Restore session state only in controlled recovery scenarios.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### D. Disaster Recovery Planning

- Failover Procedures
  - Define RTO and RPO targets for each component.
  - Automate failover to secondary regions or instances.
  - Validate DNS and load balancer routing during failover.

- Data Restoration
  - Restore Mapping Store from latest consistent backup.
  - Reconcile session state with event streams.
  - Verify token issuance and API connectivity post-restoration.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### E. Rollback Strategies and Compatibility Matrices

- Rollback Strategies
  - Maintain previous versions of Backend Server and SDKs.
  - Use feature flags to disable new functionality during rollback.
  - Revert configuration changes and restore previous templates/identities.

- Version Compatibility Matrix
  - Document supported combinations of Backend Server, AgentDuet SDK, Qoder SDK, and Qoder Cloud Agents.
  - Mark deprecated features and planned removal dates.
  - Provide migration guides for each major version jump.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### F. Maintenance Schedules and Automation

- Schedules
  - Daily: log rotation, token refresh checks, health probes.
  - Weekly: dependency vulnerability scans, mapping store cleanup.
  - Monthly: certificate audits, backup restore drills.
  - Quarterly: full disaster recovery test and compatibility review.

- Automated Scripts
  - Cron jobs or scheduled workflows for cleanup and rotation.
  - CI/CD pipelines for automated testing and deployment.
  - Alerting rules for token expiration, SSE disconnects, and tool handler errors.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)
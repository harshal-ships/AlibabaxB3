# Project Overview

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
This document provides the project overview for the B3Networks Qoder Integration, an architectural design that connects B3Networks’ telecom infrastructure with Alibaba Cloud’s Qoder Cloud Agents platform using Forward Mode. The integration enables AgentDuet (the telecom layer) to communicate securely and reliably with Qoder Cloud Agents while preserving multi-user isolation, observability, auditability, and extensibility through tools and voice conversations.

Key goals:
- Move the agent runtime to a fully managed cloud service while keeping AgentDuet as the telecom access plane.
- Provide secure, short-lived authentication per user and per administrative operation.
- Support the in-scope channels: WhatsApp (`WA`) messaging and Virtual Number / Telco Voice (`TELCO`) calls, via the `agentduet==1.1.0b13` Python SDK.
- Enable tool integration via custom tools and MCP services.
- Offer administrative functions for templates, identities, usage, and policy configuration.

**Channel scope**: WhatsApp and Telco voice are in scope. DDUET / BaChat (`DDUET`, `SendDduetMessage` and related SDK APIs) is **out of scope** and excluded from this integration; there is no SMS channel.

Target audience:
- Telecom operators integrating AI agents into existing telecom systems.
- AI agent developers building agent capabilities on top of Qoder Cloud Agents.
- Platform engineers responsible for security, scalability, and operational reliability.

Why this matters:
- Modern telecom-AI applications require secure, scalable, and observable agent runtimes that can integrate with legacy business systems and new model catalogs without exposing long-lived credentials or complex state management at the edge.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-125](file://B3Networks Qoder Integration Architecture.html#L120-L125)

## Project Structure
The repository contains a single architecture guide describing the target system, component responsibilities, flows, and operational considerations. It is organized by solution sections covering overview, scope, authentication, resource model, message flow, tool integration, session states, observability, audit, file handling, voice conversations, API reference, pilot scope, and references.

```mermaid
graph TB
A["Channels<br/>Telkomsel Network<br/>WhatsApp"] --> B["AgentDuet<br/>Telecom Layer"]
B --> C["Backend Server<br/>Integration Service"]
C --> D["Qoder Cloud Agents<br/>Forward Mode"]
C --> E["Business Systems<br/>Orders · CRM · Internal APIs"]
C --> F["Secrets Store<br/>SA Key"]
C --> G["Mapping Store<br/>external_id → identity_id<br/>conversation → session_id"]
D --> H["Model Catalog<br/>Qwen Series"]
D --> I["Managed Sandbox<br/>Ubuntu 22.04"]
D --> J["MCP Connector<br/>Credentials from Vault"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Core Components
- Channels: Telkomsel virtual numbers (voice) and WhatsApp Business Account provide user access points.
- AgentDuet: Telecom layer managing numbers, voice, messaging, sessions, and connections; accessed from the Backend Server through the `agentduet==1.1.0b13` Python SDK (`SessionManager` / `Session` / `Call`).
- Backend Server: Integration service implementing the AgentDuet SDK adapter, identity/session mapping, forward client, tool handlers, token manager, and admin module.
- Qoder Cloud Agents: Fully managed runtime in Forward Mode providing the forward layer, agent loop, model catalog, sessions/events, sandbox, files/memory/drive, usage aggregation, policies, and vault.
- Business Systems: Orders, CRM, and internal APIs accessed via custom tools and MCP services.
- Secrets Store: Stores the SA Key used to issue short-lived tokens.
- Mapping Store: Maps external identifiers to identity IDs and conversation IDs to session IDs.

Component roles:
- AgentDuet SDK Adapter: Inbound sessions, text replies, and call audio relay.
- Identity and Session Mapper: User-to-identity and conversation-to-session mapping.
- Forward Client: Session creation, event submission, SSE consumption, retry backoff.
- Tool Handlers: Custom tool execution against business APIs and AgentDuet session actions.
- Token Manager: Retrieves SA Key, issues Administrator SAT and Identity SAT, caches tokens.
- Admin Module: Template and Identity maintenance, usage readout.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Architecture Overview
The target architecture moves the agent runtime to Qoder Cloud Agents while retaining AgentDuet as the telecom access plane. The Backend Server acts as the integration service, creating Sessions on Cloud Agents for each conversation based on a Template and an Identity. Communication uses HTTPS and SSE for events, with optional Realtime API for voice.

```mermaid
sequenceDiagram
participant U as "User"
participant CH as "Channels"
participant AD as "AgentDuet"
participant BS as "Backend Server"
participant FC as "Forward Client"
participant QA as "Qoder Cloud Agents"
participant MC as "Model Catalog"
participant MS as "Business Systems"
U->>CH : Message/Voice
CH->>AD : Inbound session
AD->>BS : Session callback
BS->>FC : Create session (Template + Identity)
FC->>QA : Session request (Identity SAT)
QA-->>FC : SSE events
FC->>BS : agent.message / agent.custom_tool_use
BS->>MS : Tool handler call
MS-->>BS : Result
BS->>FC : user.custom_tool_result
FC->>QA : Submit result
QA-->>FC : agent.message
FC->>BS : Reply
BS->>AD : Text reply / audio relay
AD->>CH : Deliver response
CH->>U : Response
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Detailed Component Analysis

### Authentication and Security
Authentication relies on a long-lived SA Key stored in a secrets store chosen by B3Networks. The Backend Server issues two types of short-lived tokens:
- Administrator SAT: For templates, identities, and usage operations.
- Identity SAT: For all sessions belonging to one end user.

Token issuance flow:
1. Backend Server reads SA Key from secrets store.
2. Backend Server exchanges SA Key for Administrator SAT via token exchange endpoint.
3. Backend Server uses Administrator SAT for admin requests.
4. Backend Server requests Identity SAT for a specific identity.
5. Backend Server uses Identity SAT for session requests and SSE streams.

Security characteristics:
- Short-lived tokens reduce exposure risk.
- Scoped permissions limit administrative vs. per-user operations.
- Tokens are kept in process memory and not persisted.

```mermaid
flowchart TD
Start(["Startup"]) --> ReadSA["Read SA Key from Secrets Store"]
ReadSA --> AdminSAT["Exchange SA Key for Administrator SAT"]
AdminSAT --> UseAdmin["Use Administrator SAT for Admin APIs"]
AdminSAT --> IdSAT["Request Identity SAT for End User"]
IdSAT --> UseIdSAT["Use Identity SAT for Session Requests"]
UseIdSAT --> SSE["Consume SSE Event Stream"]
UseAdmin --> End(["Operate"])
SSE --> End
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Resource Model and Multi-User Design
- Identity: Represents an end user in Forward; mapped from channel identifiers.
- Template: Defines model, system prompt, tools, MCP, and skills.
- Session: Runtime context per conversation, isolated by Identity.
- Usage Aggregation: Tracks session count, active time, and Credits by Template and Identity.

Multi-user isolation:
- Each end user maps to a unique Identity.
- Sessions are created per conversation and bound to an Identity.
- Files, memory, and drive are isolated by Identity.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Message Flow
Channel patterns:
- Messaging (Direct Conversation): Backend Server sends user.message and delivers agent.message via AgentDuet.
- Voice (Realtime Conversation Beta): Backend Server relays audio between AgentDuet calls and the Realtime API; Cloud Agents handles speech and background work.
- Voice Task Delegation: A real-time voice model handles the call; lookup/transaction tasks go to Cloud Agents via tool calls.
- Agent-Initiated Outreach: Agent calls a custom tool declared in the Template; Backend Server opens a session and sends messages through AgentDuet.

```mermaid
flowchart TD
Inbound["Inbound Channel Event"] --> Map["Map external_id to identity_id<br/>Map conversation to session_id"]
Map --> CreateSession["Create Session with Template + Identity"]
CreateSession --> SendMsg["Send user.message"]
SendMsg --> Events["Consume SSE Events"]
Events --> ToolUse{"agent.custom_tool_use?"}
ToolUse --> |Yes| ExecTool["Execute Tool Handler"]
ExecTool --> SubmitResult["Submit user.custom_tool_result"]
ToolUse --> |No| Reply["Deliver agent.message"]
SubmitResult --> Events
Reply --> Outbound["Deliver via AgentDuet"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Tool Integration
Custom tools:
- Implemented in the Backend Server.
- Call B3Networks internal APIs and AgentDuet session actions.
- Exposed to Cloud Agents via agent.custom_tool_use and user.custom_tool_result events.

MCP services:
- Direct agent calls through mcp_servers to business system MCP endpoints.
- Credentials supplied by a Vault.
- Managed by Qoder Cloud Agents.

```mermaid
classDiagram
class BackendServer {
+AgentDuetSDKAdapter()
+IdentitySessionMapper()
+ForwardClient()
+ToolHandlers()
+TokenManager()
+AdminModule()
}
class QoderCloudAgents {
+ForwardLayer()
+AgentLoop()
+ModelCatalog()
+SessionsEvents()
+ManagedSandbox()
+MCPServices()
}
class BusinessSystems {
+OrdersAPI()
+CRMAPI()
+InternalAPIs()
}
BackendServer --> QoderCloudAgents : "HTTPS/SSE"
BackendServer --> BusinessSystems : "Custom Tools"
QoderCloudAgents --> BusinessSystems : "MCP Services"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Session States
- Sessions represent per-conversation runtime contexts.
- State, trace, and usage are tracked by Qoder Cloud Agents.
- Sessions are isolated by Identity and backed by managed storage.

Operational implications:
- Reliable session lifecycle management is critical for multi-user support.
- Observability and audit hooks enable reconciliation and compliance.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Observability, Audit, and Reconciliation
- Usage aggregation tracks session counts, active time, and Credits by Template and Identity.
- Hooks allow auditing at key lifecycle points such as user prompt submission, post-tool use, and session stop.
- Reconciliation ensures consistency between Backend Server mappings and Cloud Agents sessions.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### File Q&A and Knowledge Retrieval
- Files, memory, and drive are isolated by Identity.
- Templates define knowledge retrieval behavior and tool availability.
- Backend Server manages session-level interactions with these resources.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Voice Conversations
- Realtime API supports PCM16 audio at 16 kHz and 24 kHz.
- Backend Server relays audio between AgentDuet calls and the Realtime API.
- Cloud Agents handles speech processing and background work.

Operational notes:
- Voice mode requires robust streaming and low-latency handling.
- Background tasks can be executed by the agent loop during voice sessions.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Administrative Functions
- Templates: Define model selection, system prompts, tools, MCP, and skills.
- Identities: Manage end-user mappings and per-user configurations.
- Usage: Read out session metrics and credits.
- Policies and Vault: Control tool permissions and credential management.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Dependency Analysis
The integration introduces clear boundaries:
- AgentDuet depends on Channels and exposes telecom capabilities to the Backend Server.
- Backend Server depends on AgentDuet SDK, Mapping Store, Secrets Store, Business Systems, and Qoder Cloud Agents.
- Qoder Cloud Agents depend on Model Catalog, Managed Sandbox, MCP Connector, and Policies/Vault.

```mermaid
graph LR
Channels["Channels"] --> AgentDuet["AgentDuet"]
AgentDuet --> BackendServer["Backend Server"]
BackendServer --> MappingStore["Mapping Store"]
BackendServer --> SecretsStore["Secrets Store"]
BackendServer --> BusinessSystems["Business Systems"]
BackendServer --> QoderCloudAgents["Qoder Cloud Agents"]
QoderCloudAgents --> ModelCatalog["Model Catalog"]
QoderCloudAgents --> ManagedSandbox["Managed Sandbox"]
QoderCloudAgents --> MCPServices["MCP Services"]
QoderCloudAgents --> PoliciesVault["Policies & Vault"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Performance Considerations
- Streaming: SSE and Realtime API require efficient event handling and low-latency audio relay.
- Retry Backoff: Forward Client should implement resilient retry strategies for network failures.
- Token Caching: Minimize token exchange overhead by caching short-lived tokens within their validity window.
- Concurrency: Scale Backend Server instances to handle concurrent sessions and voice streams.
- Isolation: Ensure Identity-based isolation prevents cross-user resource contention.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common areas to investigate:
- Authentication failures: Verify SA Key retrieval and token exchange endpoints; check scopes and lifetimes.
- Session mapping errors: Validate external_id to identity_id and conversation to session_id mappings.
- Tool execution issues: Inspect custom tool handlers and MCP service connectivity; verify Vault credentials.
- Voice stream problems: Check PCM16 format, sample rates, and WSS connectivity; monitor latency and packet loss.
- Observability gaps: Review hooks and usage aggregation to ensure audit trails and reconciliation data are complete.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Conclusion
The B3Networks Qoder Integration leverages Qoder Cloud Agents in Forward Mode to modernize the agent runtime while preserving AgentDuet as the telecom access plane. This architecture delivers secure multi-user isolation, scalable session management, comprehensive observability, and flexible tool integration across messaging and voice channels. By centralizing administration and leveraging short-lived tokens, it meets enterprise requirements for security, compliance, and operational control.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices
- Pilot Scope: Enterprise pilot parameters and rollout criteria.
- References: Links to SDK documentation, API endpoints, and operational guides.

[No sources needed since this section provides general guidance]
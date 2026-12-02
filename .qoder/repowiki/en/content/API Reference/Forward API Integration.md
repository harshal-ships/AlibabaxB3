# Forward API Integration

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

## Introduction
This document explains how to integrate with the Qoder Cloud Agents Forward API from a Backend Server that sits between telecom channels and Qoder Cloud Agents. It covers client initialization, session management, message sending and receiving patterns, tool execution workflows, authentication using SA keys and SAT tokens, error handling strategies, connection lifecycle management, troubleshooting guidance, and performance optimization tips. The content is based on the provided integration architecture documentation for B3Networks.

## Project Structure
The repository contains an integration architecture guide describing:
- Channels (Telkomsel Network, WhatsApp)
- AgentDuet as the telecom layer
- A Backend Server that implements the integration service
- Qoder Cloud Agents in Forward Mode
- Authentication via SA Key and short-lived SAT tokens
- Realtime voice support through a WebSocket-based Realtime API
- Tool integration via custom tools and MCP services

```mermaid
graph TB
subgraph "Channels"
TEL["Telkomsel Network"]
WA["WhatsApp"]
end
subgraph "AgentDuet and B3 Resources"
AD["AgentDuet"]
MAP["Identity and Session Mapper"]
STORE["Secrets Store<br/>SA Key"]
BUS["Business Systems"]
MCP["Business MCP Services"]
end
subgraph "Backend Server"
ADAPTER["AgentDuet SDK Adapter"]
FC["Forward Client"]
TOOLS["Tool Handlers"]
TOKEN["Token Manager"]
ADMIN["Admin Module"]
end
subgraph "Qoder Cloud Agents"
GW["Forward API Gateway<br/>api.qoder.com /api/v1/forward"]
RT["Realtime API (Beta)<br/>WSS /realtime"]
LOOP["Agent Loop"]
MODEL["Model Catalog"]
SESS["Sessions and Events"]
SANDBOX["Managed Sandbox"]
FILES["Files · Memory · Drive"]
USAGE["Usage Aggregation"]
POL["Policies · Vault"]
end
TEL --> AD
WA --> AD
AD --> ADAPTER
ADAPTER --> MAP
MAP --> FC
STORE --> TOKEN
BUS --> TOOLS
MCP --> FC
FC --> GW
TOKEN --> GW
ADMIN --> GW
GW --> LOOP
LOOP --> MODEL
LOOP --> SESS
LOOP --> SANDBOX
LOOP --> FILES
LOOP --> USAGE
LOOP --> POL
ADAPTER -.-> RT
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Core Components
- AgentDuet SDK Adapter: Receives inbound sessions and text replies from AgentDuet; relays call audio to the Realtime API.
- Identity and Session Mapper: Maps external user identifiers to identity_id and conversations to session_id.
- Forward Client: Creates sessions, submits messages/events, consumes SSE event streams, and handles retries/backoff.
- Tool Handlers: Executes business APIs and AgentDuet session actions when agents request custom tools.
- Token Manager: Retrieves the SA Key from the secrets store and issues/caches Administrator SAT and Identity SAT.
- Admin Module: Manages Templates, Identities, and usage readout.
- Qoder Cloud Agents: Provides the Forward API Gateway, Realtime API, Agent Loop, Model Catalog, Sessions and Events, Managed Sandbox, Files/Memory/Drive, Usage Aggregation, and Policies/Vault.

Key responsibilities:
- Authentication: SA Key → Administrator SAT (admin APIs) and Identity SAT (per-end-user sessions).
- Messaging: user.message → agent.message over HTTPS/SSE.
- Voice: PCM16 audio relay between AgentDuet calls and WSS /realtime.
- Tools: agent.custom_tool_use ↔ user.custom_tool_result via Backend Server tool handlers.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Architecture Overview
The Backend Server integrates telecom channels with Qoder Cloud Agents in Forward Mode. It creates a Session per conversation using a Template and an Identity, sends messages, consumes events, executes tools, and manages tokens.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AD as "AgentDuet"
participant Adapter as "AgentDuet SDK Adapter"
participant Mapper as "Identity and Session Mapper"
participant FC as "Forward Client"
participant GW as "Forward API Gateway"
participant Agent as "Agent Loop"
participant Tools as "Tool Handlers"
Channel->>AD : Inbound message
AD->>Adapter : Session created
Adapter->>Mapper : Resolve identity_id, session_id
Mapper-->>Adapter : identity_id, session_id
Adapter->>FC : Deliver inbound message
FC->>GW : POST session/message with Identity SAT
GW->>Agent : Route to agent
Agent-->>FC : agent.message or agent.custom_tool_use
alt Text reply
FC-->>Adapter : agent.message
Adapter-->>AD : Reply to channel
else Tool use
FC->>Tools : Execute custom tool
Tools-->>FC : Tool result
FC->>GW : POST user.custom_tool_result
GW->>Agent : Continue agent loop
Agent-->>FC : agent.message
FC-->>Adapter : Reply to channel
end
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Detailed Component Analysis

### Client Initialization and Configuration
- Use the qca-sdk Python client to initialize a Forward client with ServiceAccountCredential loaded from environment variables.
- Configure base_url to point to the Forward API endpoint.
- Scope includes qca.access and forward.access for token issuance and Forward API access.

Initialization steps:
- Load SA Key from environment variable.
- Create ServiceAccountCredential with region and scopes.
- Instantiate Forward with credential and base_url.

Reference:
- [Client configuration snippet:128-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L128-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:128-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L128-L135)

### Authentication Flow Using SA Keys and SAT Tokens
Two types of short-lived tokens are issued:
- Administrator SAT: For admin operations (Templates, Identities, Usage).
- Identity SAT: For all sessions belonging to one end user.

Flow:
1. Read SA Key from secrets store at startup.
2. Exchange SA Key for Administrator SAT via token exchange endpoint.
3. Use Administrator SAT for admin requests.
4. Issue Identity SAT per end user via identity-specific endpoint.
5. Use Identity SAT for session requests and SSE consumption.

```mermaid
sequenceDiagram
participant Secrets as "Secrets Store"
participant TokenMgr as "Token Manager"
participant Exchange as "Token Exchange"
participant GW as "Forward API Gateway"
Note over Secrets,TokenMgr : Startup
Secrets-->>TokenMgr : SA Key
TokenMgr->>Exchange : POST /api/v1/serviceToken/exchange
Exchange-->>TokenMgr : Administrator SAT
TokenMgr->>GW : Admin requests with Administrator SAT
Note over TokenMgr,GW : Per user
TokenMgr->>GW : POST /identities/{id}/service_account_tokens
GW-->>TokenMgr : Identity SAT + auth_token_id
TokenMgr->>GW : Session requests with Identity SAT
GW-->>TokenMgr : 200 or SSE event stream
```

References:
- [Authentication flow diagram:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Session Management
- Each conversation maps to a Session identified by session_id.
- External user identifiers map to identity_id.
- The Backend Server creates sessions using a Template and Identity configuration.
- Sessions emit events consumed via SSE.

Operational notes:
- Maintain mapping between conversation and session_id.
- Reuse Identity SAT for all sessions of the same end user.
- Handle session lifecycle events (creation, updates, completion).

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Message Sending and Receiving Patterns
Messaging pattern:
- Send user.message to the Session.
- Receive agent.message replies.
- Deliver replies back through AgentDuet to the channel.

Voice pattern:
- Relay PCM16 audio between AgentDuet calls and WSS /realtime.
- Cloud Agents handles speech in both directions and runs background work.

```mermaid
flowchart TD
Start(["Inbound Message"]) --> Map["Map external_id to identity_id<br/>and conversation to session_id"]
Map --> SendMsg["Send user.message to Session"]
SendMsg --> ConsumeSSE["Consume SSE event stream"]
ConsumeSSE --> EventType{"Event Type?"}
EventType --> |agent.message| Reply["Deliver agent.message via AgentDuet"]
EventType --> |agent.custom_tool_use| CallTool["Execute custom tool"]
CallTool --> SubmitResult["POST user.custom_tool_result"]
SubmitResult --> ConsumeSSE
Reply --> End(["Conversation Continues"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Tool Execution Workflows
- Agents may request custom tools declared in the Template.
- The Backend Server executes tool handlers against business APIs or AgentDuet session actions.
- Tool results are submitted back to the agent via user.custom_tool_result.

```mermaid
sequenceDiagram
participant FC as "Forward Client"
participant GW as "Forward API Gateway"
participant Agent as "Agent Loop"
participant Tools as "Tool Handlers"
Agent-->>FC : agent.custom_tool_use
FC->>Tools : Execute tool handler
Tools-->>FC : Tool result
FC->>GW : POST user.custom_tool_result
GW->>Agent : Continue planning/validation
Agent-->>FC : agent.message
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Realtime Voice Integration
- Voice conversations use the Realtime API (Beta) over WebSocket.
- Audio format: PCM16 at 16 kHz or 24 kHz.
- The Backend Server relays audio between AgentDuet calls and the Realtime API.
- Cloud Agents handles speech recognition and synthesis, and can run background tasks.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Error Handling Strategies
- Implement retry with exponential backoff for SSE consumption and HTTP requests.
- Validate incoming events and handle malformed payloads gracefully.
- Rotate tokens proactively before expiration (Administrator SAT and Identity SAT).
- Log and monitor failures in tool execution and network I/O.

[No sources needed since this section provides general guidance]

### Connection Lifecycle Management
- Initialize the Forward client once per process with credentials and base_url.
- Manage token lifetimes and refresh tokens before expiry.
- Maintain persistent SSE connections per session with reconnection logic.
- Close resources cleanly on shutdown.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:128-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L128-L135)

## Dependency Analysis
The Backend Server depends on:
- AgentDuet SDK for inbound sessions and text replies.
- Identity and Session Mapper for resolving identity_id and session_id.
- Token Manager for issuing and caching SATs.
- Forward Client for interacting with the Forward API Gateway.
- Tool Handlers for executing business logic.
- Qoder Cloud Agents for agent runtime, model selection, sandbox, files/memory/drive, and usage aggregation.

```mermaid
graph LR
AD["AgentDuet SDK Adapter"] --> MAP["Identity and Session Mapper"]
MAP --> FC["Forward Client"]
TOKEN["Token Manager"] --> FC
TOOLS["Tool Handlers"] --> FC
FC --> GW["Forward API Gateway"]
GW --> AGENT["Agent Loop"]
AGENT --> MODELS["Model Catalog"]
AGENT --> SANDBOX["Managed Sandbox"]
AGENT --> FILES["Files · Memory · Drive"]
AGENT --> USAGE["Usage Aggregation"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Performance Considerations
- Cache Administrator SAT and Identity SAT to minimize token issuance overhead.
- Batch tool executions where possible and avoid redundant API calls.
- Use efficient SSE consumers with minimal CPU usage and robust reconnection.
- Monitor latency and throughput for tool handlers and adjust concurrency accordingly.
- Prefer streaming responses for long-running operations to reduce memory pressure.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Authentication failures: Verify SA Key retrieval and correct scopes; ensure Administrator SAT and Identity SAT are refreshed before expiry.
- SSE disconnections: Implement retry with backoff; validate event payloads; log connection errors.
- Tool execution errors: Inspect tool handler logs; validate input parameters; handle timeouts and partial results.
- Voice connectivity problems: Confirm PCM16 format and sample rate; check WebSocket handshake and network stability.
- Mapping inconsistencies: Ensure external_id to identity_id and conversation to session_id mappings are accurate and up-to-date.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Conclusion
The Qoder Cloud Agents Forward API integration centers around a Backend Server that bridges telecom channels with managed agent execution. By initializing the client correctly, managing sessions and tokens, handling real-time events, and implementing robust tool execution workflows, you can deliver reliable, scalable AI-powered interactions across messaging and voice channels. Follow the authentication, error handling, and performance recommendations outlined here to ensure a stable integration.

[No sources needed since this section summarizes without analyzing specific files]
# Inbound Message Flow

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
This document explains the inbound message flow for the B3Networks Qoder Integration. It covers how WhatsApp messages and Telco voice calls are routed through AgentDuet to the Backend Server (via the `agentduet==1.1.0b13` Python SDK), then forwarded to Qoder Cloud Agents, processed by the agent loop, and returned back to the originating channel. It also documents identity mapping, conversation context management, voice handling, error handling, and performance considerations. Scope: WhatsApp (`WA`) and Virtual Number / Telco Voice (`TELCO`) only; DDUET / BaChat is out of scope, and there is no SMS channel.

## Project Structure
The repository contains a single architecture guide that defines the target integration design, components, authentication model, channel patterns, and event flows. The inbound message flow is described across the overview, scope, authentication, tool integration, session states, and voice sections.

```mermaid
graph TB
subgraph "Channels"
WA["WhatsApp (WA)"]
TELCO["Virtual Number / Telco Voice (TELCO)"]
end
subgraph "AgentDuet and B3 Resources"
AD["AgentDuet<br/>Telecom Layer"]
MAP["Mapping Store<br/>external_id → identity_id<br/>conversation → session_id"]
BIZ["B3 Business Systems<br/>Orders · CRM · Internal APIs"]
SEC["Secrets Store<br/>SA Key"]
end
subgraph "Backend Server"
SDKA["AgentDuet SDK Adapter<br/>Inbound sessions · Text replies · Audio relay"]
ISSM["Identity and Session Mapper"]
FC["Forward Client<br/>Sessions · SSE consumer · Retry backoff"]
TH["Tool Handlers<br/>Business APIs · AgentDuet session actions"]
TM["Token Manager<br/>Administrator SAT · Identity SAT"]
end
subgraph "Qoder Cloud Agents"
GW["Forward API Gateway<br/>api.qoder.com /api/v1/forward"]
RT["Realtime API (Beta)<br/>WSS /realtime PCM16"]
FL["Forward Layer<br/>Template + Identity Config"]
AL["Agent Loop<br/>Planning · Tools · Validation"]
MC["Model Catalog<br/>Includes Qwen series"]
SE["Sessions and Events<br/>State · Trace · Usage"]
MB["Managed Sandbox<br/>Ubuntu 22.04 · Built-in tools"]
MCP["MCP Connector<br/>Credentials from Vault"]
end
WA --> AD
TELCO --> AD
AD --> SDKA
SDKA --> ISSM
ISSM --> FC
FC --> GW
GW --> FL
FL --> AL
AL --> MC
AL --> SE
AL --> MB
AL --> MCP
AL --> |agent.custom_tool_use| FC
FC --> |user.custom_tool_result| GW
GW --> |SSE event stream| FC
FC --> SDKA
SDKA --> AD
AD --> WA
AD --> TELCO
SDKA -. audio relay .-> RT
RT -. WSS PCM16 .-> SDKA
TM --> SEC
TM --> GW
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Core Components
- Channels: WhatsApp (`Network.WA`) for text; Virtual Number / Telco Voice (`Network.TELCO`) for calls. DDUET / BaChat is out of scope.
- AgentDuet: Telecom layer providing numbers, voice, messaging, and connection/session management.
- AgentDuet SDK Adapter: Holds one `SessionManager` connection (`async with SessionManager(config)`); receives `IncomingMessage` via `@sm.on_incoming_message` and `IncomingCallNotification` via `@sm.on_incoming_call`; sends replies with `session.send_message(SendWAMessage(...))`; relays call audio (`call.caller.audio_stream()` / `call.send_audio()`) for real-time conversations.
- Identity and Session Mapper: Maps external user identifiers to Forward identity_id and maps conversations to session_id.
- Forward Client: Creates sessions, submits events, consumes SSE streams, and implements retry/backoff.
- Tool Handlers: Executes custom tools against B3 internal APIs or AgentDuet session actions.
- Token Manager: Retrieves SA Key from secrets store and issues Administrator SAT and Identity SAT.
- Qoder Cloud Agents: Managed runtime including Forward Layer, Agent Loop, Model Catalog, Sessions and Events, Managed Sandbox, and MCP Connector.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Architecture Overview
The inbound path starts at a channel (WhatsApp text or a Telco voice call), enters AgentDuet, and is delivered over the SDK's persistent SessionManager connection to the Backend Server’s AgentDuet SDK Adapter (no HTTP webhooks are involved). The adapter normalizes the inbound message and uses the Identity and Session Mapper to resolve identity_id and session_id. The Forward Client then sends a user.message event to the appropriate session on Qoder Cloud Agents over HTTPS using an Identity SAT. The agent loop processes the message, may call custom tools or MCP services, and emits events. Responses (agent.message) are streamed back via SSE to the Backend Server, which delivers them to the originating channel through AgentDuet.

```mermaid
sequenceDiagram
participant CH as "Channel<br/>WhatsApp / Telco Voice"
participant AD as "AgentDuet"
participant SDKA as "AgentDuet SDK Adapter"
participant MAP as "Identity and Session Mapper"
participant FC as "Forward Client"
participant GW as "Forward API Gateway"
participant AL as "Agent Loop"
participant TH as "Tool Handlers"
participant BIZ as "B3 Business Systems"
CH->>AD : Inbound message or call
AD->>SDKA : IncomingMessage / IncomingCallNotification
SDKA->>MAP : Resolve identity_id, session_id
MAP-->>SDKA : identity_id, session_id
SDKA->>FC : Prepare user.message
FC->>GW : POST user.message (Identity SAT)
GW->>AL : Process message
AL->>TH : agent.custom_tool_use(order_id)
TH->>BIZ : Query order status
BIZ-->>TH : Order data
TH-->>AL : Tool result
AL-->>GW : agent.message
GW-->>FC : SSE event stream
FC-->>SDKA : agent.message payload
SDKA->>AD : Deliver reply
AD->>CH : Send response
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Detailed Component Analysis

### Inbound Message Processing Pipeline
- Entry point: AgentDuet delivers inbound notifications over the SDK's SessionManager connection: `@sm.on_incoming_message` (WhatsApp) and `@sm.on_incoming_call` (Telco voice). Inbound calls must be claimed with `session.process_call(noti)` within 10 seconds.
- Normalization and routing: The AgentDuet SDK Adapter extracts `subscriber_id`, `from_address` and `payload` from the `IncomingMessage` and delegates identity resolution to the Identity and Session Mapper. Inbound delivery is at-least-once: dedup messages on `IncomingMessage.id` and calls on `call_id`.
- Context binding: The mapper returns identity_id and session_id so the Forward Client can address the correct session on Qoder Cloud Agents.
- Event submission: The Forward Client posts a user.message event to the Forward API Gateway using an Identity SAT scoped to the user’s identity.
- Agent processing: The agent loop plans, reasons, and may invoke custom tools or MCP services.
- Response delivery: The agent emits agent.message events; the Backend Server consumes the SSE stream and routes the reply back through `session.send_message(SendWAMessage(...), conversation=msg.conversation)` to the original channel.

```mermaid
flowchart TD
Start(["Inbound message received"]) --> Normalize["Normalize event in AgentDuet SDK Adapter"]
Normalize --> Resolve["Resolve identity_id and session_id"]
Resolve --> Submit["Submit user.message to Forward API"]
Submit --> AgentProcess["Agent Loop processes message"]
AgentProcess --> ToolCheck{"Custom tool needed?"}
ToolCheck --> |Yes| ExecuteTool["Execute custom tool via Tool Handlers"]
ToolCheck --> |No| GenerateReply["Generate agent.message"]
ExecuteTool --> GenerateReply
GenerateReply --> Stream["Stream agent.message via SSE"]
Stream --> Deliver["Deliver reply through AgentDuet SDK"]
Deliver --> End(["Response sent to channel"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Identity Mapping and Conversation Context
- External identifier mapping: The Mapping Store maintains mappings from external_id (channel-level identifiers) to identity_id (Forward identities).
- Conversation-to-session mapping: Each conversation is associated with a session_id so that multi-turn context is preserved per user.
- Multi-user isolation: Identities isolate state, files, memory, drive, and usage aggregation per end user.

```mermaid
classDiagram
class Channel {
+string external_id
+string type
}
class Identity {
+string identity_id
+string name
}
class Conversation {
+string conversation_id
+string channel_type
}
class Session {
+string session_id
+string identity_id
+string template_id
}
Channel --> Identity : "maps external_id to identity_id"
Conversation --> Session : "maps conversation to session_id"
Session --> Identity : "belongs to"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Authentication and Tokens
- SA Key: Stored in a secrets store chosen by B3Networks.
- Administrator SAT: Used for admin operations (templates, identities, usage).
- Identity SAT: Short-lived token used for all session requests of a specific end user.
- Token lifecycle: Both tokens are valid up to 12 hours; the Backend Server caches them in process memory.

```mermaid
sequenceDiagram
participant SEC as "Secrets Store"
participant TM as "Token Manager"
participant TE as "Token Exchange"
participant GW as "Forward API Gateway"
TM->>SEC : Read SA Key
SEC-->>TM : SA Key
TM->>TE : POST serviceToken/exchange (Admin SAT)
TE-->>TM : Administrator SAT
TM->>GW : Admin request with Administrator SAT
TM->>GW : POST service_account_tokens (Identity SAT)
GW-->>TM : Identity SAT
TM->>GW : Session requests with Identity SAT
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Voice Conversations
- Realtime Conversation (Beta): The Backend Server relays audio between AgentDuet calls and the Forward Realtime API. Cloud Agents handles speech in both directions and runs background work from the Template.
- Task Delegation: A real-time voice model handles the call while lookup and transaction tasks go to Cloud Agents via tool calls; the voice model speaks results.

```mermaid
sequenceDiagram
participant AD as "AgentDuet Call"
participant SDKA as "Audio Relay"
participant RT as "Realtime API"
participant AL as "Agent Loop"
AD->>SDKA : PCM16 audio frames
SDKA->>RT : Stream audio via WSS
RT->>AL : Speech input
AL-->>RT : Spoken replies and background events
RT-->>SDKA : PCM16 audio frames
SDKA-->>AD : Audio output
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Tool Integration and Custom Tools
- Custom tools declared in the Template are executed by the Backend Server’s Tool Handlers when the agent loop emits agent.custom_tool_use events.
- Tool results are returned to the agent loop via user.custom_tool_result events.
- Business systems (orders, CRM, internal APIs) are accessed either through custom tools or directly via MCP services configured in the Template.

```mermaid
sequenceDiagram
participant AL as "Agent Loop"
participant FC as "Forward Client"
participant TH as "Tool Handlers"
participant BIZ as "B3 Business Systems"
AL->>FC : agent.custom_tool_use(name, input)
FC->>TH : Dispatch tool
TH->>BIZ : Call business API
BIZ-->>TH : Result
TH-->>FC : user.custom_tool_result
FC-->>AL : Emit result event
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### State Transitions and Session Management
- Sessions represent per-conversation state, trace, and usage within Qoder Cloud Agents.
- The Backend Server manages session creation, event submission, and SSE consumption.
- Identity-scoped resources ensure isolation of files, memory, drive, and usage aggregation.

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Active : "Create session"
Active --> Processing : "Receive user.message"
Processing --> WaitingTool : "agent.custom_tool_use"
WaitingTool --> Processing : "user.custom_tool_result"
Processing --> Responding : "agent.message"
Responding --> Active : "Continue conversation"
Active --> Idle : "Close session"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Dependency Analysis
- Channel dependencies: WhatsApp and Telco voice depend on AgentDuet for telecom access; the Backend Server pins `agentduet==1.1.0b13` (Python 3.12+).
- Backend Server dependencies: AgentDuet SDK Adapter depends on AgentDuet SDK; Identity and Session Mapper depends on Mapping Store; Forward Client depends on Forward API Gateway and Token Manager; Tool Handlers depend on B3 Business Systems.
- Qoder Cloud Agents dependencies: Forward Layer depends on Template and Identity configuration; Agent Loop depends on Model Catalog, Sessions and Events, Managed Sandbox, and MCP Connector.

```mermaid
graph LR
WA["WhatsApp"] --> AD["AgentDuet"]
TELCO["Telco Voice"] --> AD
AD --> SDKA["AgentDuet SDK Adapter"]
SDKA --> MAP["Mapping Store"]
SDKA --> ISSM["Identity and Session Mapper"]
ISSM --> FC["Forward Client"]
FC --> GW["Forward API Gateway"]
FC --> TM["Token Manager"]
TM --> SEC["Secrets Store"]
FC --> TH["Tool Handlers"]
TH --> BIZ["B3 Business Systems"]
GW --> FL["Forward Layer"]
FL --> AL["Agent Loop"]
AL --> MC["Model Catalog"]
AL --> SE["Sessions and Events"]
AL --> MB["Managed Sandbox"]
AL --> MCP["MCP Connector"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Performance Considerations
- SSE consumption and retry backoff: The Forward Client should implement robust retry logic with exponential backoff to handle transient network failures and server-side throttling.
- Token caching: Cache Administrator SAT and Identity SAT in process memory to reduce token exchange overhead; refresh before expiration.
- Connection pooling: Use HTTP connection pooling for REST calls and maintain persistent WebSocket connections for realtime audio where applicable.
- Concurrency control: Limit concurrent tool executions and SSE consumers to avoid overwhelming backend systems.
- Observability: Leverage Sessions and Events for tracing and usage metrics; monitor latency and error rates per channel and identity.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Identity mapping failures: Verify Mapping Store entries for external_id to identity_id and conversation to session_id. Ensure the channel authenticates the end user correctly.
- Authentication errors: Confirm SA Key availability, Administrator SAT issuance, and Identity SAT scoping. Check token lifetimes and cache validity.
- SSE stream interruptions: Implement reconnection with backoff; verify network connectivity to api.qoder.com and /realtime endpoints.
- Tool execution timeouts: Inspect Tool Handlers and B3 Business Systems for latency or outages; add circuit breakers and fallback responses.
- Voice relay problems: Validate PCM16 format, sample rate (`CallAudioConfig.sample_rate` is 8000/16000/24000), and WebSocket stability; check audio relay between AgentDuet and Realtime API. `CallClosedError` on `send_audio()` is the normal stop signal after hangup.
- Unclaimed incoming calls: A call nobody claims within 10 seconds follows the connector's `call_fallback` policy (connect without agent or drop); a late claim raises `CallNotFoundError`.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Conclusion
The inbound message flow integrates channels, AgentDuet, the Backend Server, and Qoder Cloud Agents into a cohesive pipeline. Identity mapping and session management ensure context isolation and continuity. Authentication via short-lived tokens secures interactions. Tool handlers and MCP connectors enable deep integration with business systems. Robust error handling, observability, and performance tuning are essential for reliable operation across messaging and voice channels.

[No sources needed since this section summarizes without analyzing specific files]
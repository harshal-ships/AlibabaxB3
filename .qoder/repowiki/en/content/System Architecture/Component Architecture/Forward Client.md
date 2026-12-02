# Forward Client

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
The Forward Client is the Backend Server component that connects B3Networks to the Qoder Cloud Agents platform in Forward Mode. It is the primary interface for agent lifecycle management, message forwarding, and real-time communication. Its responsibilities include:
- Creating Sessions from a Template and an Identity.
- Submitting user events such as messages and custom tool results.
- Consuming the SSE event stream for agent replies, tool calls, status changes, and usage.
- Managing authentication tokens through the Token Manager.
- Handling retry logic, backoff, idempotency, and stream recovery.
- Supporting text conversations and voice conversations via the Realtime API.

The Forward Client can be implemented using the official Python SDK or direct REST calls. The architecture places it inside the Backend Server alongside the AgentDuet SDK adapter, identity and session mapper, tool handlers, token manager, and admin module.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

## Project Structure
The repository contains a single architectural guide document describing the integration. The Forward Client is documented as part of the Backend Server’s integration layer. There are no separate source code files in this workspace; all implementation details are described conceptually in the architecture document.

```mermaid
graph TB
subgraph "Backend Server"
AD["AgentDuet SDK Adapter"]
Mapper["Identity and Session Mapper"]
FC["Forward Client"]
Tools["Tool Handlers"]
Tokens["Token Manager"]
Admin["Admin Module"]
end
subgraph "Qoder Cloud Agents"
Gateway["Forward API Gateway<br/>api.qoder.com/api/v1/forward"]
RT["Realtime API (Beta)<br/>WSS /realtime"]
Loop["Agent Loop"]
end
AD --> FC
Mapper --> FC
Tools --> FC
Tokens --> FC
Admin --> FC
FC --> Gateway
FC --> RT
Gateway --> Loop
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Core Components
The Forward Client coordinates several operations across the Backend Server and Qoder Cloud Agents:

- **Session Management**: Creates and updates Sessions per conversation, binds them to a Template and Identity, and manages budgets and metadata.
- **Event Submission**: Sends `user.message`, `user.custom_tool_result`, `user.tool_confirmation`, and `user.define_outcome` events.
- **SSE Consumption**: Subscribes to `/sessions/{id}/events/stream`, processes deltas such as `agent.message`, tool use and result events, status transitions, model request spans, and usage snapshots.
- **Authentication**: Uses Administrator SAT for admin operations and Identity SAT for session operations. The Token Manager handles issuance, caching, renewal, and revocation.
- **Voice Conversations**: Creates Realtime conversations, opens WebSocket connections, relays PCM audio, and handles transcripts, background work, interruptions, and playback receipts.
- **Resilience**: Implements retry with exponential backoff for transient errors, idempotent writes, and SSE resume using the last event ID.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Architecture Overview
The Forward Client sits between the Backend Server and the Qoder Cloud Agents platform. It abstracts HTTP and SSE interactions, while the Backend Server provides identity mapping, tool execution, and channel integration.

```mermaid
sequenceDiagram
participant Channel as "AgentDuet Channel"
participant Backend as "Backend Server"
participant FC as "Forward Client"
participant GW as "Forward API Gateway"
participant CA as "Cloud Agents"
Channel->>Backend : Inbound message
Backend->>FC : Prepare identity_id and session_id
FC->>GW : POST /sessions/{id}/events<br/>user.message
GW-->>FC : 200 with event id
FC->>GW : GET /sessions/{id}/events/stream<br/>Last-Event-ID
GW-->>FC : SSE events<br/>status_running, tool_use, agent.message, usage
FC->>Backend : Deliver agent.message reply
Backend->>Channel : Send reply through AgentDuet
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

## Detailed Component Analysis

### Authentication and Token Lifecycle
The Forward Client relies on two types of short-lived tokens:
- **Administrator SAT**: Used for admin APIs such as templates, identities, and usage.
- **Identity SAT**: Used for session operations under a specific end user.

The Token Manager reads the SA Key from the secrets store at startup, exchanges it for an Administrator SAT, and issues Identity SATs per Identity. The Backend Server caches these tokens and renews them before expiry. Revocation uses the returned `auth_token_id`.

```mermaid
flowchart TD
Start(["Startup"]) --> ReadSA["Read SA Key from Secrets Store"]
ReadSA --> AdminSAT["Exchange for Administrator SAT"]
AdminSAT --> CacheAdmin["Cache Administrator SAT"]
CacheAdmin --> IdentitySAT["Issue Identity SAT per Identity"]
IdentitySAT --> CacheIdentity["Cache Identity SAT"]
CacheIdentity --> UseSAT["Use SAT for Session Requests"]
UseSAT --> Renew{"Near Expiry?"}
Renew --> |Yes| Reissue["Reissue Identity SAT"]
Renew --> |No| Continue["Continue Using SAT"]
Reissue --> Continue
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Session Creation and Message Flow
A new conversation starts by creating a Session from a Template and an Identity. Each inbound message maps to two requests:
1. Submit the user event.
2. Subscribe to the SSE stream to receive agent responses and related events.

```mermaid
sequenceDiagram
participant Mapper as "Identity and Session Mapper"
participant FC as "Forward Client"
participant GW as "Forward API Gateway"
participant CA as "Cloud Agents"
Mapper->>FC : identity_id, template_id
FC->>GW : POST /sessions
GW-->>FC : session_id
FC->>GW : POST /sessions/{id}/events<br/>user.message
GW-->>FC : 200 with data[0].id
FC->>GW : GET /sessions/{id}/events/stream<br/>Last-Event-ID
GW-->>FC : session.status_running
GW-->>FC : agent.tool_use / agent.mcp_tool_use
GW-->>FC : agent.message
GW-->>FC : span.model_request_end
GW-->>FC : session.usage
GW-->>FC : session.status_idle
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

### SSE Event Processing and Retry Backoff
The Forward Client consumes the SSE event stream and processes:
- Status events: `session.status_running`, `session.status_idle`.
- Tool events: `agent.tool_use`, `agent.tool_result`, `agent.mcp_tool_use`, `agent.mcp_tool_result`.
- Custom tool events: `agent.custom_tool_use`, which triggers backend-side tool handlers.
- Usage events: `span.model_request_end`, `session.usage`.
- Reply events: `agent.message`.

Retry behavior:
- Retries 429 and 5xx responses with backoff of 1, 2, and 4 seconds, up to 3 times.
- Retried write requests reuse the same `Idempotency-Key`.
- Stream recovery uses the last SSE frame `id` as `Last-Event-ID`; missing events are fetched via the event list endpoint.

```mermaid
flowchart TD
Start(["Receive SSE Frame"]) --> Parse["Parse Event Type"]
Parse --> Status{"Status Event?"}
Status --> |Yes| UpdateState["Update Session State"]
Status --> |No| Tool{"Tool Event?"}
Tool --> |Yes| DispatchTool["Dispatch Tool Handler"]
Tool --> |No| Reply{"Reply Event?"}
Reply --> |Yes| DeliverReply["Deliver agent.message"]
Reply --> |No| Usage{"Usage Event?"}
Usage --> |Yes| AccumulateUsage["Accumulate Credits"]
Usage --> |No| Ignore["Ignore Unknown Event"]
UpdateState --> NextFrame["Next Frame"]
DispatchTool --> NextFrame
DeliverReply --> NextFrame
AccumulateUsage --> NextFrame
Ignore --> NextFrame
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

### Voice Conversation Handling
For voice conversations, the Forward Client interacts with the Realtime API:
- Create a Realtime conversation with `identity_id`, `template_id`, and `Idempotency-Key`.
- Open a WebSocket connection to `/realtime?conversation_id=...`.
- Relay PCM16 audio frames: input at 16 kHz, output at 24 kHz.
- Handle transcripts, background work events, interruptions, and playback receipts.
- Close the connection and process the final outcome.

```mermaid
sequenceDiagram
participant Backend as "Backend Server"
participant FC as "Forward Client"
participant RT as "Realtime API"
participant Call as "AgentDuet Call"
Backend->>FC : Create Realtime conversation
FC->>RT : POST /realtime/conversations
RT-->>FC : 201 conversation_id
FC->>RT : GET /realtime?conversation_id=...
RT-->>FC : voice.ready
Call->>FC : Caller speech
FC->>RT : audio.append PCM16 16 kHz
RT-->>FC : transcript.final
RT-->>FC : work.accepted / work.running / work.completed
RT-->>FC : audio.delta PCM16 24 kHz
FC->>Call : Play spoken reply
FC->>RT : connection.close
RT-->>FC : connection.closed
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Tool Execution and Custom Tools
Tools are executed in three locations:
- Built-in tools run in the Qoder sandbox.
- MCP services are called directly by Cloud Agents.
- Custom tools execute in the Backend Server.

When the agent invokes a custom tool, the Forward Client receives `agent.custom_tool_use`, dispatches the corresponding handler, and returns `user.custom_tool_result`.

```mermaid
flowchart TD
SSE["SSE Event: agent.custom_tool_use"] --> Route["Route to Tool Handler"]
Route --> Validate["Validate Parameters"]
Validate --> CallAPI["Call Business API or AgentDuet Action"]
CallAPI --> Result{"Success?"}
Result --> |Yes| SubmitResult["Submit user.custom_tool_result"]
Result --> |No| SubmitError["Submit error result"]
SubmitResult --> Resume["Resume SSE Processing"]
SubmitError --> Resume
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Client Initialization Patterns
Initialization can follow either the SDK approach or REST-based configuration:
- **SDK initialization**: Import the Forward client, configure credentials, set the base URL, and open the client context.
- **REST configuration**: Use the base URL `https://api.qoder.com/api/v1/forward` and manage headers, retries, and streaming manually.

The documentation shows SDK-style initialization and lists the base URL and endpoints for reference.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

### Message Sending and Receiving Patterns
- **Sending**: Submit `user.message` to `/sessions/{id}/events`.
- **Receiving**: Subscribe to `/sessions/{id}/events/stream` with `Last-Event-ID` and filter deltas such as `event_deltas[]=agent.message`.
- **Ordering**: Maintain one serial queue per Session; concurrent messages return 409 until the previous turn completes.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

### Event Subscription Patterns
The Forward Client subscribes to:
- Session status changes.
- Tool use and results.
- Model request spans.
- Agent messages.
- Usage snapshots.

It deduplicates usage by event ID and tracks cumulative credits.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

## Dependency Analysis
The Forward Client depends on:
- **Token Manager**: For Administrator SAT and Identity SAT issuance and caching.
- **Identity and Session Mapper**: For mapping external identifiers to `identity_id` and conversation routing to `session_id`.
- **Tool Handlers**: For executing custom tools and returning results.
- **AgentDuet SDK Adapter**: For delivering replies and relaying call audio.
- **Forward API Gateway**: For HTTP and SSE communication.
- **Realtime API**: For voice conversations over WebSocket.

```mermaid
graph LR
Tokens["Token Manager"] --> FC["Forward Client"]
Mapper["Identity and Session Mapper"] --> FC
Tools["Tool Handlers"] --> FC
AD["AgentDuet SDK Adapter"] --> FC
FC --> GW["Forward API Gateway"]
FC --> RT["Realtime API"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Performance Considerations
To support high-throughput scenarios:
- **Concurrency**: Run Sessions in parallel at the target concurrency level.
- **Streaming**: Keep SSE streams alive and recover quickly using `Last-Event-ID`.
- **Backoff**: Apply exponential backoff for transient errors without overwhelming the server.
- **Idempotency**: Reuse `Idempotency-Key` for retried writes to avoid duplicate actions.
- **Request Size**: Keep request bodies under 4 MB; upload larger content via the file endpoint.
- **Usage Accounting**: Deduplicate model credit increments by event ID and rely on the latest `session.usage` snapshot.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)

## Troubleshooting Guide
Common issues and resolutions:
- **Stream Disconnects**: Reconnect using the last SSE frame `id` as `Last-Event-ID`; fetch missing events from the event list endpoint.
- **Duplicate Callbacks**: Ensure business actions are idempotent; use `Idempotency-Key` for retries.
- **Rate Limiting**: Handle 429 responses with backoff of 1, 2, and 4 seconds, up to 3 times.
- **Server Errors**: Handle 5xx responses with the same retry strategy.
- **Message Ordering**: If a new `user.message` returns 409, wait for the Session to return to `session.status_idle` before sending the next message.
- **Token Issues**: Verify Administrator SAT and Identity SAT scopes, lifetimes, and revocation state.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L135)
- [B3Networks Qoder Integration Architecture.html:120-135](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L135)

## Conclusion
The Forward Client is the central integration point between B3Networks and Qoder Cloud Agents. It manages Sessions, forwards messages, consumes SSE events, executes custom tools, and supports real-time voice conversations. With robust authentication, retry mechanisms, idempotency, and stream recovery, it enables reliable, scalable, and observable agent interactions across text and voice channels.
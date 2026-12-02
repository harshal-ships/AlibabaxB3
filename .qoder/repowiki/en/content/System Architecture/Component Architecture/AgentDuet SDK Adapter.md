# AgentDuet SDK Adapter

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
This document explains the AgentDuet SDK Adapter component within the B3Networks integration architecture. The adapter is the Backend Server’s telecom integration layer that connects AgentDuet (the telecom access provider for phone numbers, messaging, and voice) to Qoder Cloud Agents in Forward Mode. It uses the `agentduet==1.1.0b13` Python SDK (Python 3.12+), processes inbound and outbound WhatsApp messages, and relays call audio between AgentDuet Telco voice calls and the Qoder Realtime API.

**Channel scope**: WhatsApp (`Network.WA`) and Virtual Number / Telco Voice (`Network.TELCO`) are in scope. DDUET / BaChat (`Network.DDUET`, `SendDduetMessage`, DDUET media/function-call/handover APIs) exists in the SDK but is **out of scope** and must not be used by this integration.

The scope covers:
- Role of the AgentDuet SDK Adapter as the integration bridge
- Channel handling patterns for messaging and voice
- Message routing from channels to sessions and back
- Connection management and audio relay responsibilities
- Configuration and authentication flows relevant to the adapter
- Troubleshooting guidance for connectivity and session issues

## Project Structure
The repository contains a single architectural guide describing how the Backend Server integrates with AgentDuet and Qoder Cloud Agents. The AgentDuet SDK Adapter is part of the Backend Server and interacts with:
- AgentDuet for telecom access and session/connection management
- Identity and Session Mapper for mapping end-user identifiers and conversations
- Forward Client for creating sessions, submitting events, consuming SSE streams, and retrying
- Tool Handlers for executing business logic and AgentDuet session actions
- Token Manager for obtaining Administrator and Identity tokens used by the Forward Client

```mermaid
graph TB
Channels["Channels<br/>Telkomsel Network · WhatsApp"] --> AgentDuet["AgentDuet<br/>Telecom Layer"]
AgentDuet --> Adapter["AgentDuet SDK Adapter<br/>Backend Server"]
Adapter --> Mapper["Identity and Session Mapper"]
Adapter --> ForwardClient["Forward Client"]
ForwardClient --> Qoder["Qoder Cloud Agents<br/>Forward API"]
Adapter --> Tools["Tool Handlers"]
Adapter --> Tokens["Token Manager"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Core Components
The AgentDuet SDK Adapter is responsible for:
- Handling inbound sessions from AgentDuet
- Delivering text replies through the AgentDuet SDK
- Relaying call audio between AgentDuet calls and the Qoder Realtime API
- Coordinating with the Identity and Session Mapper to resolve identity_id and session_id
- Working with the Forward Client to create sessions, submit events, consume SSE streams, and implement retry backoff
- Executing custom tool handlers for business APIs and AgentDuet session actions
- Using the Token Manager to obtain short-lived tokens for authenticated requests

Key responsibilities mapped to components:
- Inbound sessions and text reply delivery: AgentDuet SDK Adapter
- Call audio relay: AgentDuet SDK Adapter
- User-to-identity and conversation-to-session mapping: Identity and Session Mapper
- Session lifecycle and event streaming: Forward Client
- Business logic and session actions: Tool Handlers
- Authentication token issuance and caching: Token Manager

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Architecture Overview
The target architecture positions the Backend Server as the integration service. AgentDuet remains the telecom layer providing numbers, voice, messaging, and session/connection management. The Backend Server creates a Qoder Cloud Agents Session per conversation using a Template and an Identity. The AgentDuet SDK Adapter handles inbound sessions and text replies via the AgentDuet SDK and relays call audio for voice conversations.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AgentDuet as "AgentDuet"
participant Adapter as "AgentDuet SDK Adapter"
participant Mapper as "Identity and Session Mapper"
participant Forward as "Forward Client"
participant Qoder as "Qoder Cloud Agents"
Channel->>AgentDuet : "Inbound message or call"
AgentDuet->>Adapter : "Inbound session/event"
Adapter->>Mapper : "Resolve identity_id and session_id"
Mapper-->>Adapter : "identity_id · session_id"
Adapter->>Forward : "Create/attach session and submit user.message"
Forward->>Qoder : "Session request with Identity SAT"
Qoder-->>Forward : "agent.message or agent.custom_tool_use"
Forward-->>Adapter : "Event stream (SSE)"
Adapter->>AgentDuet : "Deliver text reply or continue audio relay"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Detailed Component Analysis

### AgentDuet SDK Adapter Responsibilities
The adapter encapsulates communication with AgentDuet and orchestrates:
- Inbound session handling: receiving events from AgentDuet and translating them into backend operations
- Text reply delivery: sending responses back through the AgentDuet SDK
- Audio relay: bridging call audio between AgentDuet and the Qoder Realtime API for voice conversations
- Coordination with other Backend Server components: mapper, forward client, tool handlers, and token manager

Implementation characteristics:
- Holds one `SessionManager` for the life of the process: `async with SessionManager(config) as sm:` connects (`__aenter__`), then `await sm.run_forever()` starts delivery and runs until shutdown. `start()` alone only begins delivery — it does not connect.
- Config via `SessionManagerConfig.create(api_key=..., connector_uuid=..., call_audio=CallAudioConfig(sample_rate=...))` from `AGENTDUET_API_KEY` / `AGENTDUET_CONNECTOR_UUID`
- Registers `@sm.on_incoming_message` (WhatsApp) and `@sm.on_incoming_call` (Telco voice) before starting delivery; notifications arriving in between are buffered, not dropped
- Opens per-subscriber sessions with `await sm.open_session(msg.session_id or new_session_id(), msg.subscriber_id)`; claims calls with `session.process_call(noti)` within the 10-second claim window
- Sends replies with `session.send_message(SendWAMessage(...), conversation=msg.conversation)`; checks `SendMessageResult.success` and owns retries with a stable `client_msg_id`
- Relays call audio: `call.caller.audio_stream()` → Qoder Realtime `audio.append`; Realtime `audio.delta` → `call.send_audio()`; `call.clear_send_audio_buffer()` on interruption; `CallClosedError` is the normal stop signal
- Delegates session creation and event streaming to the Forward Client
- Executes business logic and AgentDuet session actions via Tool Handlers
- Relies on the Token Manager for secure, short-lived authentication to Qoder (the AgentDuet leg authenticates with its own API key)

```mermaid
classDiagram
class AgentDuetSDKAdapter {
+handle_inbound_session()
+deliver_text_reply()
+relay_call_audio()
+resolve_identity_and_session()
+execute_tool_handlers()
}
class IdentitySessionMapper {
+map_user_to_identity()
+map_conversation_to_session()
}
class ForwardClient {
+create_session()
+submit_event()
+consume_sse_stream()
+retry_backoff()
}
class ToolHandlers {
+execute_business_api()
+execute_agentduet_session_action()
}
class TokenManager {
+get_administrator_sat()
+get_identity_sat()
}
AgentDuetSDKAdapter --> IdentitySessionMapper : "resolves identity/session"
AgentDuetSDKAdapter --> ForwardClient : "session lifecycle and events"
AgentDuetSDKAdapter --> ToolHandlers : "executes tools"
AgentDuetSDKAdapter --> TokenManager : "uses tokens"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Messaging Flow (WhatsApp)
Messaging follows a direct conversation pattern:
- The Backend Server sends message text as user.message to the Session
- The agent responds with agent.message
- The Backend Server delivers the agent.message reply through `session.send_message(SendWAMessage(...))`, echoing the inbound `conversation`

```mermaid
flowchart TD
Start(["Inbound Message"]) --> Resolve["Resolve identity_id and session_id"]
Resolve --> Submit["Submit user.message to Session"]
Submit --> Stream["Consume SSE event stream"]
Stream --> Decision{"Event type?"}
Decision --> |agent.message| Reply["Deliver reply through AgentDuet"]
Decision --> |agent.custom_tool_use| Execute["Execute Tool Handler"]
Execute --> Result["Submit user.custom_tool_result"]
Result --> Stream
Reply --> End(["Outbound Delivered"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Voice Flow (Realtime Conversation Beta)
Voice uses the Realtime API beta path:
- The Backend Server relays audio between the AgentDuet call and the Qoder Realtime API
- Cloud Agents handles speech in both directions and runs background work from the Template
- The AgentDuet leg carries PCM16 at a `CallAudioConfig.sample_rate` of 8000/16000/24000 Hz; the Qoder Realtime leg expects 16 kHz input and emits 24 kHz output, so the adapter resamples where rates differ

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant AgentDuet as "AgentDuet"
participant Adapter as "AgentDuet SDK Adapter"
participant Realtime as "Qoder Realtime API"
Caller->>AgentDuet : "Incoming voice call"
AgentDuet->>Adapter : "Call session established"
Adapter->>Realtime : "Open WSS /realtime with PCM16"
Realtime-->>Adapter : "Audio frames and events"
Adapter->>AgentDuet : "Relay audio frames"
Note over Adapter,Realtime : "Bidirectional PCM16 audio relay"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Tool Integration Flow
When the agent decides to perform a task:
- The Forward Client emits an agent.custom_tool_use event
- The Tool Handler executes the corresponding business API or AgentDuet session action
- The result is submitted as user.custom_tool_result

```mermaid
sequenceDiagram
participant Qoder as "Qoder Cloud Agents"
participant Forward as "Forward Client"
participant Adapter as "AgentDuet SDK Adapter"
participant Tools as "Tool Handlers"
Qoder-->>Forward : "agent.custom_tool_use"
Forward-->>Adapter : "Tool invocation"
Adapter->>Tools : "Execute business API or session action"
Tools-->>Adapter : "Result payload"
Adapter->>Forward : "Submit user.custom_tool_result"
Forward-->>Qoder : "Continue session processing"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Channel Patterns Summary
- Messaging (WhatsApp): Direct Conversation pattern where the Backend Server sends user.message and delivers agent.message through the AgentDuet SDK
- Voice: Realtime Conversation (Beta) pattern where the Backend Server relays audio between AgentDuet and the Forward Realtime API
- Voice (real-time voice model of choice): Task Delegation pattern where a real-time voice model handles the call and delegates lookup/transaction tasks to Cloud Agents via tool calls
- Agent-Initiated Outreach: Custom Tool pattern where the agent calls a template-declared custom tool and the Backend Server opens a session and sends the message through the AgentDuet SDK

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Dependency Analysis
The AgentDuet SDK Adapter depends on several Backend Server components and external services:
- AgentDuet SDK for inbound sessions and text replies
- Identity and Session Mapper for resolving identity_id and session_id
- Forward Client for session creation, event submission, SSE consumption, and retry backoff
- Tool Handlers for executing business APIs and AgentDuet session actions
- Token Manager for obtaining Administrator and Identity SATs
- Qoder Cloud Agents Forward API for session management and event streaming
- Qoder Realtime API for voice audio relay

```mermaid
graph LR
Adapter["AgentDuet SDK Adapter"] --> SDK["AgentDuet SDK"]
Adapter --> Mapper["Identity and Session Mapper"]
Adapter --> Forward["Forward Client"]
Adapter --> Tools["Tool Handlers"]
Adapter --> Tokens["Token Manager"]
Forward --> QoderAPI["Qoder Forward API"]
Adapter --> Realtime["Qoder Realtime API"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Performance Considerations
- Audio relay latency: Minimizing delay in PCM16 audio transport between AgentDuet and the Realtime API is critical for natural voice conversations
- Event stream throughput: Efficiently consuming SSE events and batching tool executions can reduce latency in messaging flows
- Retry backoff: Implementing exponential backoff for network failures improves resilience without overwhelming downstream services
- Token refresh: Caching short-lived Administrator and Identity SATs reduces authentication overhead while maintaining security

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common connectivity and operational issues:
- Inbound session not received: Verify the `SessionManager` is connected (`async with` entered) and delivery started (`run_forever()` / `start()`), handlers are registered, and `AGENTDUET_API_KEY` / `AGENTDUET_CONNECTOR_UUID` are correct. There are no webhooks — inbound arrives over the SDK's persistent connection.
- Text reply not delivered: Check `SendMessageResult.error_code` (`REMOTE_ERROR`, `QUOTA_EXCEEDED`, `SEND_IN_PROGRESS`, …); confirm the session was opened for `msg.subscriber_id` and the reply reuses a stable `client_msg_id` on retries
- Voice call drops: Check WebSocket stability to the Realtime API and PCM16 frame handling; on the AgentDuet side a lost voice link surfaces as `CallClosedError` and `on_hangup` — treat as the stop signal. Unclaimed calls follow the connector's `call_fallback` policy
- Tool execution failures: Inspect Tool Handler logs and business API responses; ensure correct input schemas and error propagation
- Authentication errors: Validate SA Key retrieval and token issuance; confirm Administrator SAT and Identity SAT scopes are correct

Operational checks:
- Ensure the Token Manager successfully obtains Administrator and Identity SATs
- Confirm the Forward Client is connected to the Forward API and consuming SSE streams
- Validate that the Identity and Session Mapper maps external identifiers to identity_id and conversation to session_id consistently

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Conclusion
The AgentDuet SDK Adapter serves as the central integration point between AgentDuet’s telecom capabilities and Qoder Cloud Agents’ managed runtime. It abstracts SDK interactions, manages channel connections for messaging and voice, routes messages across sessions, and relays call audio for real-time conversations. By coordinating with the Identity and Session Mapper, Forward Client, Tool Handlers, and Token Manager, it provides a robust foundation for multi-channel, multi-user agent experiences. Proper configuration, authentication, and observability are essential to maintain reliable connectivity and performance across channels.

[No sources needed since this section summarizes without analyzing specific files]
# Voice Communication Flow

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
This document explains the end-to-end voice communication flow from a phone call through audio relay, real-time API transport, and speech processing within the B3Networks integration with Qoder Cloud Agents. It focuses on:
- Real-time audio streaming architecture
- WebSocket connections for low-latency media transport
- Speech-to-text and spoken reply handling
- Audio format handling (PCM16), latency optimization, and quality assurance
- Telephony integration via AgentDuet, call routing logic, and concurrent call management
- Monitoring strategies for voice quality, error handling for network issues, and performance tuning

The content is derived from the provided integration architecture documentation.

## Project Structure
The repository contains a single architectural guide that describes the target system, including voice conversation patterns, component responsibilities, authentication flows, and event streams. The voice path is implemented by relaying audio between the telecom layer and the cloud agent runtime.

```mermaid
graph TB
subgraph "Channels"
TEL["Telkomsel Network<br/>Voice Call"]
WA["WhatsApp<br/>(Text Channel)"]
end
subgraph "AgentDuet and B3 Resources"
AD["AgentDuet<br/>Telecom Layer"]
MAP["Mapping Store<br/>external_id → identity_id<br/>conversation → session_id"]
BS["Backend Server<br/>Integration Service"]
end
subgraph "Qoder Cloud Agents"
RT["Realtime API (Beta)<br/>WSS /realtime<br/>PCM16 16 kHz · 24 kHz"]
FAPI["Forward API Gateway<br/>api.qoder.com<br/>/api/v1/forward"]
LOOP["Agent Loop<br/>Planning · Tools · Validation"]
end
TEL --> AD
WA --> AD
AD --> BS
BS --> RT
RT --> FAPI
FAPI --> LOOP
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Core Components
- AgentDuet: Telecom access layer providing numbers, voice, messaging, and session/connection management.
- Backend Server: Integration service that adapts to AgentDuet SDK, relays call audio, maps identities and sessions, manages tokens, and executes custom tools.
- Identity and Session Mapper: Maps external identifiers to Forward identity IDs and conversations to session IDs.
- Forward Client: Creates sessions, submits events, consumes SSE event streams, and implements retry/backoff.
- Realtime API (Beta): Low-latency voice channel over WebSocket carrying PCM16 audio at 16 kHz or 24 kHz; also returns transcripts and background work events.
- Forward API Gateway: Entry point for HTTP/SSE control plane traffic.
- Agent Loop: Orchestrates planning, tool use, and validation within the managed sandbox.

Key responsibilities relevant to voice:
- Audio relay between AgentDuet calls and the Realtime API
- Session lifecycle tied to an identity and template
- Event-driven orchestration using SSE for non-audio events

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Architecture Overview
The voice conversation uses a hybrid transport model:
- Control plane: HTTPS and SSE for session creation, configuration, and event consumption.
- Media plane: WebSocket for bidirectional PCM16 audio streaming between the Backend Server and the Realtime API.

```mermaid
sequenceDiagram
participant User as "Caller"
participant Telco as "Telkomsel Network"
participant AD as "AgentDuet"
participant BS as "Backend Server"
participant RT as "Realtime API (WSS)"
participant GW as "Forward API Gateway"
participant AL as "Agent Loop"
User->>Telco : Place call
Telco->>AD : Inbound voice session
AD->>BS : Inbound session via SDK
BS->>GW : Create session (HTTPS + Identity SAT)
GW-->>BS : Session established
BS->>RT : Open WSS /realtime (PCM16)
loop Real-time audio stream
AD-->>BS : Call audio frames
BS->>RT : Stream PCM16 audio
RT-->>BS : Spoken replies / transcripts / events
BS-->>AD : Play audio / deliver text
end
RT-->>BS : Background work events (SSE)
BS-->>AD : Text replies or actions
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Detailed Component Analysis

### Voice Conversation Flow
This sequence shows how a phone call becomes a real-time voice conversation with speech processing and optional background tasks.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant Telco as "Telkomsel Network"
participant AD as "AgentDuet"
participant BS as "Backend Server"
participant RT as "Realtime API (WSS)"
participant GW as "Forward API Gateway"
participant AL as "Agent Loop"
Caller->>Telco : Dial number
Telco->>AD : Voice session created
AD->>BS : Notify inbound session
BS->>GW : Authenticate and create session (Identity SAT)
GW-->>BS : Session ready
BS->>RT : Connect WSS /realtime with PCM16
loop Audio streaming
AD-->>BS : PCM16 frames (16/24 kHz)
BS->>RT : Send audio chunks
RT-->>BS : Spoken response audio / transcript / events
BS-->>AD : Render audio / send text
end
RT-->>BS : SSE events (tool use, results)
BS-->>AD : Deliver text or trigger actions
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Audio Format Handling and Streaming
- Transport: two WebSocket legs — the AgentDuet SDK's per-call media connection (raw PCM bytes) and WSS to the Qoder Realtime API (Base64 JSON frames).
- Codec and sampling: PCM16. The AgentDuet leg runs at `CallAudioConfig.sample_rate` (8000/16000/24000 Hz); the Realtime leg expects 16 kHz input and emits 24 kHz output.
- Directionality:
  - Upstream: `call.caller.audio_stream()` chunks forwarded to the Realtime API as `audio.append`.
  - Downstream: `audio.delta` spoken replies sent back via `call.send_audio()` for playback.
- Non-audio data: transcripts (`transcript.delta`/`transcript.final`) and background work events arrive on the same Realtime WebSocket; Qoder Forward Session events (text/tool trace) are consumed separately via SSE.

Optimization considerations:
- Keep audio payload size small and consistent to minimize jitter.
- Use adaptive buffering to absorb network variance while preserving conversational latency.
- Avoid unnecessary transcoding; pass PCM16 directly where rates match, and resample only where the AgentDuet and Realtime rates differ.
- On barge-in, `await call.clear_send_audio_buffer()` drops queued outgoing audio instantly; throttle the producer on `BufferFullError`.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Telephony Integration and Call Routing Logic
- AgentDuet provides the telecom surface: numbers, voice, messaging, and connection/session management, consumed through `agentduet==1.1.0b13` (WhatsApp `WA` and Telco voice `TELCO` in scope; DDUET out of scope).
- The Backend Server acts as the integration adapter:
  - Claims inbound calls from `@sm.on_incoming_call` via `session.process_call(noti)` (10-second claim window; unclaimed calls follow the connector's `call_fallback` policy)
  - Maps external user identifiers to Forward identity IDs
  - Maps conversations to session IDs
  - Relays audio between the call and the Realtime API
- Call routing:
  - Voice channel pattern: Realtime Conversation (Beta) where the Backend Server relays audio and Cloud Agents handles speech in both directions.
  - Alternative pattern: Task Delegation where a real-time voice model handles the call and delegates lookup/transaction tasks to Cloud Agents via tool calls.

Concurrent call management:
- Each call corresponds to a session bound to an identity.
- Mapping store maintains conversation-to-session bindings to ensure correct routing and state isolation.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Authentication and Security for Voice Sessions
- SA Key stored in a secrets store is used by the Backend Server’s Token Manager.
- Two token types:
  - Administrator SAT: For admin operations (templates, identities, usage).
  - Identity SAT: Scoped to a single end-user identity for all sessions.
- Session requests use the Identity SAT; SSE event streams are consumed by the Forward Client.

Security implications for voice:
- Ensure WSS endpoints are protected by proper authorization and token validation.
- Rotate SA Keys and short-lived tokens per policy.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Speech Processing Pipeline
- The Realtime API handles speech in both directions:
  - Inbound: Converts caller audio to text/transcript.
  - Outbound: Produces spoken replies based on agent decisions.
- Background work:
  - Tool use events and results are surfaced via SSE to the Backend Server.
  - Custom tools can interact with business systems (orders, CRM, internal APIs).

Quality assurance measures:
- Monitor transcript accuracy and spoken reply latency.
- Track tool execution success rates and durations.
- Correlate audio quality metrics with network conditions.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Error Handling and Resilience
- Retry and backoff:
  - The Forward Client implements retry with backoff for SSE consumption and session operations.
- Network resilience:
  - Reconnect WSS for audio streaming upon transient failures.
  - On the AgentDuet leg, a lost voice connection ends the call: `on_hangup` fires and in-flight commands raise `CallClosedError` — clean up rather than retry on the same call. The SessionManager control link auto-reconnects independently (backoff ≤1–8 s).
  - Graceful degradation: fall back to text-based interactions if audio path fails.
- Observability:
  - Emit logs and metrics for connection states, retries, and error codes.
  - Alert on prolonged reconnection attempts or elevated error rates.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

### Monitoring Strategies for Voice Quality
- Latency:
  - Measure round-trip time for audio frames and spoken replies.
  - Track time-to-first-speech and time-to-transcript.
- Reliability:
  - Track WSS uptime, reconnect frequency, and packet loss indicators.
- Content quality:
  - Monitor transcript confidence scores and error rates.
  - Evaluate spoken reply intelligibility and naturalness.
- Operational:
  - Track per-identity and per-template usage and active sessions.
  - Correlate errors with specific identities or templates.

[No sources needed since this section provides general guidance]

### Performance Tuning for Real-Time Communication
- Audio pipeline:
  - Prefer direct PCM16 passthrough to avoid transcoding.
  - Tune buffer sizes to balance latency and stability.
- Concurrency:
  - Scale Backend Server instances horizontally to handle concurrent calls.
  - Use connection pooling for SSE consumers.
- Network:
  - Deploy close to edge points to reduce RTT.
  - Enable TCP optimizations and consider UDP alternatives if supported.
- Resource allocation:
  - Isolate audio processing threads to prevent contention.
  - Monitor CPU and memory usage under load.

[No sources needed since this section provides general guidance]

## Dependency Analysis
The voice path depends on several components and their relationships:

```mermaid
graph LR
AD["AgentDuet"] --> BS["Backend Server"]
BS --> MAP["Identity and Session Mapper"]
BS --> TM["Token Manager"]
BS --> FC["Forward Client"]
BS --> TH["Tool Handlers"]
BS --> RT["Realtime API (WSS)"]
RT --> GW["Forward API Gateway"]
GW --> AL["Agent Loop"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Performance Considerations
- Minimize hops between AgentDuet and Backend Server to reduce latency.
- Keep audio payloads small and consistent to maintain stable streaming.
- Use exponential backoff with jitter for retries to avoid thundering herds.
- Monitor and alert on latency spikes and error bursts.
- Right-size infrastructure for peak concurrent call volume.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- WSS connectivity failures:
  - Verify token validity and scopes.
  - Check firewall/NAT rules for WebSocket traffic.
  - Implement automatic reconnect with backoff.
- High latency or choppy audio:
  - Inspect network jitter and packet loss.
  - Adjust buffer sizes and reduce transcoding steps.
- Transcript inaccuracies:
  - Validate audio quality and noise levels.
  - Review model selection and template prompts.
- Tool execution failures:
  - Inspect custom tool handlers and business system integrations.
  - Add detailed logging around tool invocation and result parsing.

Operational checks:
- Confirm mapping store entries for identity and session bindings.
- Validate token rotation and expiration handling.
- Review SSE consumer health and retry behavior.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-203](file://B3Networks Qoder Integration Architecture.html#L120-L203)

## Conclusion
The voice communication flow integrates telephony access via AgentDuet with Qoder Cloud Agents through a Backend Server that relays PCM16 audio over WebSocket and consumes SSE events for control and background tasks. Proper authentication, robust retry/backoff, and careful monitoring of latency and quality are essential for reliable real-time conversations. Scaling and performance tuning should focus on minimizing latency, ensuring resilient networking, and isolating resources for concurrent calls.

[No sources needed since this section summarizes without analyzing specific files]
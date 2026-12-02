# WebSocket Real-time APIs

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
This document specifies the real-time communication features exposed by the Forward Realtime API (Beta), focusing on voice conversations and event streaming over WebSockets. It covers connection establishment, message formats, event types, state management patterns, audio stream handling, speech-to-text processing, text conversation streaming, client implementation guidance, security considerations, reconnection strategies, and debugging techniques.

The content is derived from the integration architecture documentation for B3Networks’ Qoder Cloud Agents integration.

## Project Structure
The repository contains a single architectural guide that describes:
- The Forward API base URL and endpoints
- Voice conversation lifecycle over a single WebSocket
- Event types for audio, transcripts, background work, playback receipts, and connection control
- Session-based event streaming via Server-Sent Events (SSE)

```mermaid
graph TB
Client["Client / AgentDuet"] --> Backend["Backend Server<br/>Audio Relay"]
Backend --> Realtime["Forward Realtime (Beta)<br/>/api/v1/forward/realtime"]
Realtime --> SSE["Session Event Stream<br/>GET /sessions/{id}/events/stream"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

## Core Components
- Base API: https://api.qoder.com/api/v1/forward
- Realtime endpoints:
  - POST /realtime/conversations
  - GET /realtime?conversation_id=… (WebSocket upgrade)
- Session events:
  - POST /sessions/{id}/events
  - GET /sessions/{id}/events/stream (SSE)
  - GET /sessions/{id}/events (history)

Key capabilities:
- Voice conversations over a single WebSocket with JSON frames
- Text input and transcript streaming
- Background work lifecycle events
- Playback receipts and interruption handling
- Connection lifecycle with explicit close handshake

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

## Architecture Overview
The voice conversation flow uses three participants:
- AgentDuet (caller audio source)
- Backend Server (audio relay and protocol adaptation)
- Forward Realtime (Beta) (voice processing, transcription, agent orchestration)

```mermaid
sequenceDiagram
participant Caller as "AgentDuet"
participant Backend as "Backend Server"
participant RT as "Forward Realtime (Beta)"
Caller->>Backend : "Call audio"
Backend->>RT : "POST /realtime/conversations<br/>identity_id · template_id · Idempotency-Key"
RT-->>Backend : "201 · conv_…<br/>status = ready"
Backend->>RT : "GET /realtime?conversation_id=conv_…"
Note over Backend,RT : "WebSocket upgrade with Authorization : Bearer <Identity SAT>"
RT-->>Backend : "voice.ready<br/>input_audio · output_audio"
Caller->>Backend : "Caller speech"
Backend->>RT : "audio.append<br/>PCM16 · 16 kHz · mono · Base64"
RT-->>Backend : "transcript.final<br/>role · text"
RT-->>Backend : "work.accepted → work.running → work.completed<br/>work_id · result"
RT-->>Backend : "audio.delta → audio.done<br/>PCM16 · 24 kHz · mono · Base64"
Backend-->>Caller : "Spoken reply played"
RT-->>Backend : "playback.started → playback.ended<br/>work_id · announcement_id"
Backend->>RT : "connection.close<br/>request_id"
RT-->>Backend : "connection.closed<br/>outcome"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

## Detailed Component Analysis

### Connection Establishment Protocol
- Create a conversation:
  - Method: POST /realtime/conversations
  - Required fields: identity_id, template_id
  - Header: Idempotency-Key
  - Optional: config.audio.output.voice
- Establish WebSocket:
  - Method: GET /realtime?conversation_id=conv_…
  - Authentication: Authorization: Bearer <Identity SAT>
  - Lifecycle: up to 60 minutes
- Initial server event:
  - voice.ready indicates input_audio and output_audio are available

Implementation notes:
- Use HTTPS/WSS for secure transport
- Validate identity and template before creating the conversation
- Store conversation_id for subsequent WebSocket operations

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

### Message Formats and Event Types
All frames are UTF-8 JSON text. Client messages are limited to 256 KiB per frame.

- Input audio:
  - Event: audio.append
  - Format: PCM16, 16 kHz, mono, Base64-encoded
  - Purpose: send caller speech; server performs voice activity detection
- Output audio:
  - Events: audio.delta, audio.done
  - Format: PCM16, 24 kHz, mono, Base64-encoded
  - Purpose: streamed spoken replies; audio.done closes the audio segment
- Text input:
  - Event: text.message
  - Size limit: up to 16 KiB
- Transcripts:
  - Events: transcript.delta, transcript.final
  - Fields: role, text
  - Purpose: incremental and final transcriptions for caller speech and assistant replies
- Background work:
  - Events: work.accepted, work.running, work.progress, work.milestone, work.completed, work.failed
  - Fields: work_id, result (as applicable)
- Interruption:
  - Client sends interrupt or receives playback.interrupt
  - Action: stop playback and clear queue
- Playback receipts:
  - Events: playback.started, playback.ended, playback.cancelled
  - Fields: work_id, announcement_id
- Connection lifecycle:
  - Client sends connection.close with request_id
  - Server responds with connection.closed with the same ID and outcome

```mermaid
flowchart TD
Start(["WebSocket Open"]) --> Ready["Receive voice.ready"]
Ready --> SendInput{"Send input?"}
SendInput --> |Audio| Append["Send audio.append<br/>PCM16 16kHz mono Base64"]
SendInput --> |Text| TextMsg["Send text.message<br/>≤16 KiB"]
Append --> Transcript["Receive transcript.delta/final<br/>role + text"]
TextMsg --> Transcript
Transcript --> Work["Receive work.* events<br/>accepted → running → completed"]
Work --> Output["Receive audio.delta → audio.done<br/>PCM16 24kHz mono Base64"]
Output --> Playback["Receive playback.started/ended/cancelled"]
Playback --> Close["Send connection.close<br/>request_id"]
Close --> Closed["Receive connection.closed<br/>outcome"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

### Audio Stream Handling
- Input path:
  - Capture PCM16 at 16 kHz mono
  - Encode each frame as Base64
  - Send via audio.append
  - Server detects voice activity automatically
- Output path:
  - Consume audio.delta chunks
  - Decode Base64 to PCM16 at 24 kHz mono
  - Play through device audio pipeline
  - Stop when audio.done arrives

Best practices:
- Buffer incoming audio.delta to avoid under-runs
- Apply jitter buffer for smooth playback
- Handle interruptions promptly upon receiving playback.interrupt

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

### Speech-to-Text Processing
- Incremental results arrive via transcript.delta
- Finalized text arrives via transcript.final
- Each transcript includes role and text
- Use transcript.final to commit user-facing captions or logs

Operational tips:
- Render transcript.delta incrementally for low-latency UI feedback
- Commit only transcript.final to persistent storage
- Correlate transcripts with work_id where relevant

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

### Text Conversation Streaming
- Send text.input via text.message (≤16 KiB)
- Receive corresponding transcripts and work events
- Combine with audio flows if using mixed media

Constraints:
- Frame size limit: 256 KiB per client message
- Ensure text payloads remain within limits

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

### State Management Patterns
- Conversation states:
  - Created (after POST /realtime/conversations)
  - Ready (after voice.ready)
  - Active (while sending/receiving audio/text and work events)
  - Closing (after connection.close)
  - Closed (after connection.closed)
- Playback states:
  - Started (playback.started)
  - Ended (playback.ended)
  - Cancelled (playback.cancelled)
- Work states:
  - Accepted → Running → Completed/Failed
  - Progress/Milestone events provide intermediate updates

State machine:

```mermaid
stateDiagram-v2
[*] --> Created
Created --> Ready : "voice.ready"
Ready --> Active : "audio.append / text.message"
Active --> Active : "work.* / transcript.* / audio.delta"
Active --> Closing : "connection.close"
Closing --> Closed : "connection.closed"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

### Client Implementation Examples
Guidance for building clients:
- Connect to the base URL: https://api.qoder.com/api/v1/forward
- Create a conversation with POST /realtime/conversations including identity_id, template_id, and Idempotency-Key
- Upgrade to WebSocket using GET /realtime?conversation_id=… with Authorization: Bearer <Identity SAT>
- After voice.ready:
  - Send audio.append frames (PCM16, 16 kHz, mono, Base64)
  - Optionally send text.message (≤16 KiB)
- Process server events:
  - transcript.delta/final for captions
  - work.* for background tasks
  - audio.delta/done for playback
  - playback.started/ended/cancelled for playback lifecycle
- Close gracefully:
  - Send connection.close with request_id
  - Wait for connection.closed with outcome

Reference paths:
- Base URL and endpoints: [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)
- Voice conversation sequence: [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

### Security Considerations
- Transport security:
  - Use WSS for WebSocket connections
- Authentication:
  - Use Identity SAT in Authorization header for WebSocket upgrade
- Idempotency:
  - Provide Idempotency-Key on POST /realtime/conversations to prevent duplicate creation
- Payload limits:
  - Enforce 256 KiB per client message
  - Respect 16 KiB limit for text.message

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

### Reconnection Strategies
- Detect disconnects early via heartbeat or idle timeouts
- On reconnect:
  - Re-create conversation if necessary
  - Re-establish WebSocket with valid Identity SAT
  - Resume audio/text streams after voice.ready
- Backoff:
  - Implement exponential backoff with jitter
- Deduplication:
  - Use Idempotency-Key to avoid duplicate conversations

[No sources needed since this section provides general guidance]

### Debugging Techniques
- Log all events:
  - Record voice.ready, audio.append, transcript.*, work.*, audio.delta/done, playback.*, connection.*
- Measure latency:
  - Time from end of caller speech to first audio.delta
- Validate formats:
  - Confirm PCM16, correct sample rates (16 kHz input, 24 kHz output), mono channel, Base64 encoding
- Inspect interruptions:
  - Verify interrupt handling clears playback queue and stops playback

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

## Dependency Analysis
The real-time features depend on:
- Identity and Template configuration for access control and routing
- Backend Server for audio relay and protocol adaptation
- Session event stream (SSE) for asynchronous event consumption outside voice calls

```mermaid
graph LR
Identity["Identity SAT"] --> WS["WebSocket /realtime"]
Template["Template Config"] --> WS
WS --> Events["Work & Transcript Events"]
WS --> AudioOut["Output Audio Streams"]
SSE["SSE /sessions/{id}/events/stream"] --> Audit["Audit & Observability"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

## Performance Considerations
- Audio throughput:
  - Keep frames small enough to meet 256 KiB limit while minimizing latency
- Latency targets:
  - Optimize for minimal delay between transcript.final and first audio.delta
- CPU and memory:
  - Avoid excessive buffering; use streaming decoders for PCM16
- Network resilience:
  - Prefer stable networks; implement reconnection with backoff

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- No voice.ready:
  - Verify conversation creation succeeded and WebSocket authenticated with a valid Identity SAT
- Stuttering playback:
  - Increase jitter buffer; ensure timely consumption of audio.delta
- Missing transcripts:
  - Check transcript.delta vs transcript.final usage; confirm role and text fields
- Unexpected interruptions:
  - Ensure client handles playback.interrupt and clears playback queue
- Connection drops:
  - Implement reconnection logic; verify Idempotency-Key usage

**Section sources**
- [B3Networks Qoder Integration Architecture.html:200-203](file://B3Networks Qoder Integration Architecture.html#L200-L203)

## Conclusion
The Forward Realtime API (Beta) provides a robust foundation for real-time voice conversations and event streaming. By following the connection protocols, adhering to message format constraints, and implementing resilient state management and reconnection strategies, clients can deliver high-quality interactive experiences. The documented event model supports both audio and text workflows, while playback receipts and interruption handling enable precise control over user interactions.

[No sources needed since this section summarizes without analyzing specific files]
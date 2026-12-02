# Voice Conversations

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
This document explains voice conversation support for the B3Networks integration with Qoder Cloud Agents. It focuses on real-time audio relay, speech processing, call lifecycle management, WebSocket connections, speech-to-text and text-to-speech integration, call state management, audio format handling, latency optimization, quality considerations, phone number integration, call routing logic, background processing, implementation examples, and error recovery mechanisms.

The voice conversation path uses AgentDuet as the telecom access layer, a Backend Server that relays audio, and the Qoder Forward Realtime API (Beta) that handles speech recognition, synthesis, transcripts, and background work events.

## Project Structure
The repository contains an integration architecture guide that describes the full system, including the voice conversation flow. The relevant information is contained within the HTML documentation file.

```mermaid
graph TB
Telco["Telkomsel Network<br/>NGage Number"] --> AgentDuet["AgentDuet<br/>Telecom Layer"]
WhatsApp["WhatsApp<br/>Business Account"] --> AgentDuet
AgentDuet --> Backend["Backend Server<br/>Audio Relay"]
Backend --> Realtime["Forward Realtime API<br/>/realtime"]
Realtime --> CloudAgents["Qoder Cloud Agents<br/>Speech Processing"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-125](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L125)
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-125](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L125)

## Core Components
- AgentDuet: Telecom layer providing numbers, voice, messaging, session, and connection management.
- Backend Server: Integration service that adapts call audio to the Realtime API formats, manages WebSocket connections, and coordinates call lifecycle.
- Forward Realtime API: Beta voice interface over WebSocket that accepts PCM16 input, returns spoken replies, transcripts, and background work events.
- Qoder Cloud Agents: Managed runtime that performs speech processing, planning, tool execution, and background work.

Key responsibilities:
- Audio relay between AgentDuet calls and the Realtime API.
- Authentication using Identity SAT for voice sessions.
- Conversation creation and WebSocket connection management.
- Handling of audio.append, audio.delta, audio.done, transcript events, work events, playback receipts, interruption, and connection close.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-125](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L125)
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

## Architecture Overview
The voice conversation architecture follows a clear relay pattern:
- Inbound or outbound calls arrive via AgentDuet.
- The Backend Server creates a Realtime conversation and opens a WebSocket connection.
- Caller audio is streamed as PCM16 16 kHz mono Base64 frames.
- Cloud Agents processes speech, generates transcripts, and produces spoken replies as PCM16 24 kHz mono Base64 frames.
- Background work events are emitted during agent operations.

```mermaid
sequenceDiagram
participant Telco as "AgentDuet"
participant Backend as "Backend Server"
participant Realtime as "Forward Realtime API"
participant Cloud as "Qoder Cloud Agents"
Telco->>Backend : Call audio stream
Backend->>Realtime : POST /realtime/conversations
Realtime-->>Backend : 201 ready
Backend->>Realtime : GET /realtime?conversation_id=...
Realtime-->>Backend : voice.ready
Backend->>Realtime : audio.append (PCM16 16kHz)
Realtime-->>Backend : transcript.final
Realtime-->>Backend : work.accepted/running/completed
Realtime-->>Backend : audio.delta/done (PCM16 24kHz)
Backend->>Telco : Spoken reply
Backend->>Realtime : connection.close
Realtime-->>Backend : connection.closed
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

## Detailed Component Analysis

### Realtime Voice Conversation Lifecycle
The voice conversation lifecycle includes conversation creation, WebSocket connection, audio streaming, transcription, background work, playback, interruption, and closing.

```mermaid
flowchart TD
Start(["Call starts"]) --> CreateConv["Create conversation<br/>POST /realtime/conversations"]
CreateConv --> Ready{"Status ready?"}
Ready --> |Yes| ConnectWS["Connect WebSocket<br/>GET /realtime?conversation_id=..."]
Ready --> |No| Retry["Retry backoff"]
Retry --> ConnectWS
ConnectWS --> VoiceReady["Receive voice.ready"]
VoiceReady --> StreamInput["Stream audio.append<br/>PCM16 16kHz mono Base64"]
StreamInput --> Transcribe["Receive transcript.delta/final"]
Transcribe --> WorkEvents["Handle work.accepted/running/completed"]
WorkEvents --> OutputAudio["Receive audio.delta/done<br/>PCM16 24kHz mono Base64"]
OutputAudio --> Playback["Playback receipts<br/>started/ended/cancelled"]
Playback --> Interruption{"Interrupt received?"}
Interruption --> |Yes| StopPlayback["Stop playback and clear queue"]
Interruption --> |No| Continue["Continue streaming"]
Continue --> CloseConn["Send connection.close"]
StopPlayback --> CloseConn
CloseConn --> Closed["Receive connection.closed"]
Closed --> End(["Call ends"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

### WebSocket Connections for Audio Streaming
- Connection endpoint: GET /realtime?conversation_id=...
- Authorization: Bearer <Identity SAT>
- Message framing: UTF-8 JSON text frames; client message size up to 256 KiB
- Input audio: PCM16, 16 kHz, mono, Base64-encoded in audio.append
- Output audio: PCM16, 24 kHz, mono, delivered in audio.delta and closed by audio.done
- Text input: text.message up to 16 KiB
- Connection lifetime: up to 60 minutes

Implementation example outline:
- Establish WebSocket after receiving voice.ready.
- Continuously send audio.append frames from AgentDuet call audio.
- Process transcript.delta and transcript.final for caller speech.
- Play output audio from audio.delta frames until audio.done.
- Handle interruptions and playback receipts.
- Close connection with connection.close and handle connection.closed.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

### Speech Processing Pipeline
- Speech-to-text: Server detects voice activity and emits transcript.delta and transcript.final with role and text.
- Text-to-speech: Server synthesizes spoken replies and streams PCM16 24 kHz mono Base64 audio via audio.delta/audio.done.
- Background work: work.accepted/work.running/work.progress/work.milestone/work.completed/work.failed events indicate agent tasks such as tool calls or external API operations.

Pipeline steps:
- Receive audio.append frames.
- Perform VAD and STT to produce transcript events.
- Generate assistant response and TTS audio.
- Emit work events for long-running tasks.
- Stream output audio and playback receipts.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

### Call State Management
States and transitions:
- Creating conversation: POST /realtime/conversations with identity_id, template_id, Idempotency-Key; optional config.audio.output.voice selection.
- Ready: Server responds with status = ready and conversation ID.
- Connected: WebSocket established after GET /realtime.
- Streaming: audio.append sent; transcript events received; work events processed; audio.delta/audio.done received.
- Interrupted: Backend sends interrupt or receives playback.interrupt; stops playback and clears queue.
- Closed: Backend sends connection.close; server responds with connection.closed containing outcome.

State diagram:

```mermaid
stateDiagram-v2
[*] --> Creating
Creating --> Ready : "201 ready"
Ready --> Connected : "WebSocket open"
Connected --> Streaming : "voice.ready"
Streaming --> Interrupted : "interrupt/playback.interrupt"
Interrupted --> Streaming : "resume"
Streaming --> Closing : "connection.close"
Closing --> Closed : "connection.closed"
Closed --> [*]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

### Audio Format Handling and Quality Considerations
- Qoder Realtime input format: PCM16, 16 kHz, mono, Base64-encoded (`audio.append`).
- Qoder Realtime output format: PCM16, 24 kHz, mono, Base64-encoded (`audio.delta`).
- AgentDuet call leg (agentduet==1.1.0b13): raw PCM bytes (no Base64) at `CallAudioConfig.sample_rate` — one of 8000, 16000 or 24000 Hz; per-party isolated streams via `call.caller.audio_stream()` / `call.callee.audio_stream()`, outbound via `call.send_audio()`.
- Frame size: Realtime client messages up to 256 KiB.
- Latency targets: Time from end of caller speech to first audio.delta should be measured and optimized.
- Quality considerations:
  - Maintain consistent frame sizes to reduce jitter.
  - Avoid excessive buffering; process frames promptly. The SDK's inbound queue (`inbound_queue_maxsize`, default 1000 chunks) drops the oldest chunk when a consumer is slow.
  - Resample between the AgentDuet call rate and the Realtime rates where they differ (e.g. SDK leg at 16 kHz for input; upsample 24 kHz output only if the call leg runs below 24 kHz).
  - On interruption (`playback.interrupt` from Realtime), call `await call.clear_send_audio_buffer()` so the agent stops talking immediately; `send_audio()` raises `BufferFullError` when the outgoing ring buffer is full.
  - Monitor network conditions and implement retry/backoff for reconnections. A lost AgentDuet voice link raises `CallClosedError` and fires `on_hangup` — the normal stop signal.

Optimization techniques:
- Stream small, frequent frames to minimize latency.
- Implement adaptive buffering based on network throughput.
- Use efficient Base64 encoding/decoding.
- Prioritize audio delta delivery over non-critical logs.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

### Phone Numbers and Call Routing Logic
- Channels include Telkomsel virtual numbers (Telco voice, `Network.TELCO`) and WhatsApp (`Network.WA`). DDUET / BaChat is out of scope.
- AgentDuet provides telecom access and session/connection management; the Backend Server claims inbound calls with `session.process_call(noti)` within 10 seconds and answers with `await call.answer()`.
- Voice conversations use the same Template and Identity as messaging channels.
- Call routing:
  - Inbound/outbound calls are handled by AgentDuet.
  - Backend Server relays audio to the Realtime API.
  - Cloud Agents handles speech processing and background work.

Routing considerations:
- Map channel identifiers to identity_id and template_id.
- Ensure idempotent conversation creation using Idempotency-Key.
- Support both direct voice model handling and task delegation patterns.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-125](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L125)
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

### Background Processing Capabilities
- Work events: work.accepted, work.running, work.progress, work.milestone, work.completed, work.failed.
- Use cases: Tool calls, external API queries, data retrieval, and other asynchronous tasks during a voice conversation.
- Integration: Backend Server observes work events and can update callers or adjust behavior accordingly.

Implementation example outline:
- Subscribe to work events on the WebSocket.
- Update UI or logging with progress milestones.
- Handle completion or failure and adapt conversation flow.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

### Implementation Examples

#### Audio Stream Handling
- Establish WebSocket after voice.ready.
- Send audio.append frames continuously while caller speaks.
- Decode Base64 PCM16 frames and play output audio from audio.delta.
- Stop playback on interruption and resume when appropriate.

Reference paths:
- WebSocket connection and event sequence: [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

#### Speech Processing Pipeline
- Receive transcript.delta and transcript.final for STT.
- Generate TTS audio and stream via audio.delta/audio.done.
- Observe work events for background tasks.

Reference paths:
- Transcript and work events: [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

#### Error Recovery Mechanisms
- Retry backoff for failed conversation creation or WebSocket connection.
- Handle interruptions gracefully by stopping playback and clearing queues.
- Reconnect on connection loss and resume streaming.
- Validate Idempotency-Key to avoid duplicate conversations.

Reference paths:
- Interruption and close handling: [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

## Dependency Analysis
The voice conversation system depends on:
- AgentDuet for telecom access and call signaling.
- Backend Server for audio adaptation and WebSocket management.
- Forward Realtime API for speech processing and event streaming.
- Qoder Cloud Agents for reasoning, tools, and background work.

```mermaid
graph LR
AgentDuet["AgentDuet"] --> Backend["Backend Server"]
Backend --> Realtime["Forward Realtime API"]
Realtime --> CloudAgents["Qoder Cloud Agents"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-125](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L125)
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-125](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L125)
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

## Performance Considerations
- Latency: Measure time from end of caller speech to first audio.delta; optimize frame processing and network transmission.
- Throughput: Tune frame sizes and buffer strategies to balance latency and stability.
- Reliability: Implement retry/backoff for connection failures and handle interruptions without dropping audio.
- Resource usage: Efficiently manage memory for Base64 decoding and PCM16 frame handling.
- Scalability: Support concurrent voice conversations with proper resource isolation per identity and template.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Connection failures:
  - Verify Identity SAT validity and scope.
  - Check network connectivity and firewall rules.
  - Implement exponential backoff for retries.
- Audio quality problems:
  - Confirm PCM16 format and correct sample rates (16 kHz input, 24 kHz output).
  - Reduce buffering and ensure timely frame processing.
- Interruption handling:
  - Ensure playback is stopped and queue cleared on interrupt events.
  - Resume streaming appropriately after interruption.
- Event ordering:
  - Process transcript events before generating responses.
  - Handle work events to reflect background task status accurately.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1200-1400](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1200-L1400)

## Conclusion
Voice conversations in the B3Networks integration rely on a robust relay architecture connecting AgentDuet, the Backend Server, and the Qoder Forward Realtime API. The system supports real-time audio streaming, speech-to-text and text-to-speech processing, background work events, and comprehensive call lifecycle management. Proper audio format handling, latency optimization, and error recovery are essential for high-quality, reliable voice interactions.

[No sources needed since this section summarizes without analyzing specific files]
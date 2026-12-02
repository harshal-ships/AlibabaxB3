# WhatsApp Integration (Telecom Adapter)

<cite>
**Referenced Files in This Document**
- [adapter.py](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [call_relay.py](file://b3-qoder-backend/src/b3_backend/voice/call_relay.py)
- [test_whatsapp_adapter.py](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py)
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
This document explains the WhatsApp integration implemented by the `TelecomAdapter` component. It covers how the adapter integrates with the AgentDuet SDK, manages connections and sessions, processes incoming messages, delivers outgoing replies with retry logic, handles webhook events, deduplicates work, and orchestrates conversations through the turn service. It also documents voice call handling for the TELCO channel and provides practical examples, error recovery patterns, and performance guidance.

## Project Structure
The WhatsApp integration lives under the telecom layer and collaborates with the forward/turn subsystem, persistence repositories, and optional voice relay:

```mermaid
graph TB
WA["AgentDuet SDK<br/>IncomingMessage / SessionManager"] --> TA["TelecomAdapter"]
TA --> TS["TurnService"]
TA --> DR["DedupRepo"]
TA --> SM["SessionManager / Session"]
TS --> FC["ForwardClient"]
TS --> MC["MappingRepo"]
TS --> CR["CursorRepo"]
TA --> VCS["VoiceCallService"]
DR --> DB[("Database")]
MC --> DB
CR --> DB
```

**Diagram sources**
- [adapter.py:25-43](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L25-L43)
- [turn.py:25-33](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L25-L33)
- [repos.py:8-8](file://b3-qoder-backend/src/b3_backend/store/repos.py#L8-L8)

**Section sources**
- [adapter.py:1-45](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L1-L45)
- [turn.py:1-35](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L35)
- [repos.py:1-10](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L10)

## Core Components
- `TelecomAdapter`: Entry point for WhatsApp inbound dispatch and reply delivery; also supports TELCO voice calls.
- `TurnService`: Orchestrates a single conversation turn: resolves identity/session, submits user message, consumes SSE until idle/end_turn, and returns collected agent text.
- `DedupRepo`: Exactly-once processing guard with processing leases, stale lease recovery, and crash-safe reset.
- `MappingRepo`, `CursorRepo`: Conversation-to-session mapping and monotonic SSE cursor advancement.
- `VoiceCallService`: Optional TELCO audio relay bridging AgentDuet calls to the realtime audio pipeline.

Key responsibilities:
- Connection management via `SessionManagerConfig` and `SessionManager`.
- Per-conversation serialization using per-key locks.
- At-least-once delivery with `DedupRepo` and stable `client_msg_id`.
- Retryable outbound sends with exponential backoff for specific errors.
- Turn lifecycle inside `session.keep_alive()` to keep sessions alive during long-running turns.

**Section sources**
- [adapter.py:59-101](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L59-L101)
- [turn.py:59-118](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L118)
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)

## Architecture Overview
The WhatsApp flow is an event-driven pipeline:

```mermaid
sequenceDiagram
participant SDK as "AgentDuet SDK"
participant SM as "SessionManager"
participant TA as "TelecomAdapter"
participant TS as "TurnService"
participant S as "Session"
participant DB as "DedupRepo"
SDK->>SM : on_incoming_message(IncomingMessage)
SM->>TA : handler(msg)
TA->>DB : claim("wa_msg", msg.id)
alt not claimed
TA-->>SM : ignore duplicate
else claimed
TA->>S : open_session(session_id or new, subscriber_id, participant=from_address)
TA->>S : keep_alive()
TA->>TS : run_turn(external_id, conversation, text, message_id, outreach)
TS-->>TA : reply_text
TA->>S : send_message(SendWAMessage, client_msg_id="wa-reply-msg.id")
S-->>TA : result
opt retryable
TA->>S : send_message(retry same client_msg_id)
end
TA->>DB : mark_done("wa_msg", msg.id)
end
```

**Diagram sources**
- [adapter.py:103-185](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L103-L185)
- [turn.py:119-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L119-L187)
- [repos.py:54-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L54-L106)

## Detailed Component Analysis

### TelecomAdapter: Connection Management and Lifecycle
`TelecomAdapter` constructs an AgentDuet `SessionManagerConfig` from application settings and owns a `SessionManager` instance. Its lifecycle is structured:
- `run(tg)` opens the session manager, registers handlers, and runs forever without installing signal handlers so the app controls shutdown.
- `shutdown()` disconnects the session manager, waking any pending `run_forever`.
- `register_handlers(sm, tg)` wires incoming message and call handlers into the SDK’s `SessionManager`, dispatching work to a shared `TaskGroup`.

Connection and session behavior:
- Incoming WhatsApp messages are filtered by network type.
- A per-conversation lock ensures serial turns per conversation while allowing concurrency across conversations.
- Sessions are opened with either the provided `msg.session_id` or a newly minted ID, adopting the caller as participant.
- Turns run inside `session.keep_alive()` to extend session TTL during active processing.

```mermaid
classDiagram
class TelecomAdapter {
-Settings _settings
-SessionManagerConfig _config
-SessionManager _sm
-TurnService _turn
-DedupRepo _dedup
-VoiceCallService _voice
-tuple send_retry_delays
-dict _locks
+__init__(settings, turn, dedup, voice, send_retry_delays)
+run(tg)
+shutdown()
+register_handlers(sm, tg)
-_handle_wa(sm, msg, conversation, lock)
-_handle_call(sm, noti)
-_send_reply(session, msg, text, client_msg_id)
}
```

**Diagram sources**
- [adapter.py:59-101](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L59-L101)
- [adapter.py:103-225](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L103-L225)

**Section sources**
- [adapter.py:67-101](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L67-L101)
- [adapter.py:103-130](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L103-L130)

### Incoming Message Handling Flow
For each WhatsApp inbound message:
1. Filter non-WA networks.
2. Compute conversation key from `msg.conversation` or a composite of subscriber and sender.
3. Acquire per-conversation lock and dispatch `_handle_wa` in a task.
4. Claim dedup entry for `msg.id`; if already processed, skip.
5. Extract text payload; skip non-text payloads.
6. Open session with participant set to the caller.
7. Run turn inside `keep_alive()`, passing an outreach callback bound to this caller’s conversation.
8. If turn returns a reply, send it via `_send_reply`.
9. Mark dedup as done; on exception, release the lease.

```mermaid
flowchart TD
Start(["on_incoming_message"]) --> Filter{"Network == WA?"}
Filter --> |No| Ignore["Ignore and return"]
Filter --> |Yes| Key["Compute conversation key"]
Key --> Lock["Acquire per-conversation lock"]
Lock --> Claim["Claim dedup('wa_msg', msg.id)"]
Claim --> |False| DoneSkip["Return (duplicate/in-flight)"]
Claim --> |True| Text["Extract text body"]
Text --> HasText{"Has text?"}
HasText --> |No| LogSkip["Log and skip"]
HasText --> |Yes| Open["open_session(session_id or new, subscriber_id, participant=from_address)"]
Open --> KeepAlive["session.keep_alive()"]
KeepAlive --> Turn["TurnService.run_turn(...)"]
Turn --> Reply{"Reply returned?"}
Reply --> |Yes| Send["_send_reply(session, msg, reply)"]
Reply --> |No| MarkDone["mark_done('wa_msg', msg.id)"]
Send --> MarkDone
MarkDone --> End(["Exit"])
LogSkip --> End
DoneSkip --> End
```

**Diagram sources**
- [adapter.py:108-185](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L108-L185)

**Section sources**
- [adapter.py:108-185](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L108-L185)

### Outgoing Message Delivery and Retry Logic
Outbound replies use `SendWAMessage` with:
- `api_version` from settings.
- Payload targeting `msg.from_address`.
- Stable `client_msg_id` derived from `msg.id` to enable server-side deduplication across retries.
- Echoed `conversation` value from the incoming message.

Retry strategy:
- Retries on `OutboundOverflowError`, `RequestTimeoutError`, and `SendMessageResult` failures where `error_code` is `OUTBOUND_MSG_OVERFLOW`.
- Uses configured delays (`send_retry_delays`) between attempts.
- Reuses the same `client_msg_id` so the server deduplicates re-sends.
- Non-retryable errors raise immediately after exhausting retries.

```mermaid
flowchart TD
Enter(["_send_reply"]) --> Build["Build SendWAMessage<br/>client_msg_id='wa-reply-msg.id'"]
Build --> Attempt["session.send_message(outbound, client_msg_id, conversation)"]
Attempt --> Result{"Success?"}
Result --> |Yes| ExitOK["Return"]
Result --> |No| CheckErr{"Retryable?"}
CheckErr --> |Yes| Backoff["Sleep delay[attempt]"]
Backoff --> Inc["attempt += 1"]
Inc --> Attempt
CheckErr --> |No| Raise["Raise RuntimeError"]
```

**Diagram sources**
- [adapter.py:187-225](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L187-L225)

**Section sources**
- [adapter.py:187-225](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L187-L225)

### Webhook Event Processing and Deduplication
Webhook events arrive via AgentDuet’s `SessionManager.on_incoming_message`. The adapter:
- Filters by network type.
- Dispatches tasks to avoid head-of-line blocking due to SDK’s FIFO handler drain.
- Uses `DedupRepo.claim` to ensure at-least-once semantics with exactly-once processing.
- Marks entries as done after successful handling; releases leases on failure to allow immediate retry.

Dedup model:
- `kind` distinguishes message vs call vs SSE events.
- `key` is the unique identifier (`msg.id`, `noti.call_id`, etc.).
- `status` transitions from `processing` to `done`.
- Stale leases can be reclaimed based on `updated_at` threshold.

```mermaid
erDiagram
DEDUP {
string kind PK
string key PK
string status
datetime seen_at
datetime updated_at
}
```

**Diagram sources**
- [models.py:67-79](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L79)

**Section sources**
- [adapter.py:103-185](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L103-L185)
- [repos.py:32-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L106)
- [models.py:67-79](file://b3-qoder-backend/src/b3_backend/store/models.py#L67-L79)

### Integration with Turn Service for Conversation Orchestration
`TurnService.run_turn` performs:
- Identity resolution and active session lookup with silence window rollover.
- Submission of user message with idempotency key derived from `message_id`.
- SSE consumption until idle/end_turn, collecting agent text blocks.
- Optional tool execution context including an outreach callback constrained to the current caller’s conversation.

```mermaid
sequenceDiagram
participant TA as "TelecomAdapter"
participant TS as "TurnService"
participant FC as "ForwardClient"
participant SC as "SseConsumer"
TA->>TS : run_turn(external_id, conversation, text, message_id, outreach)
TS->>TS : _resolve(external_id, conversation)
TS->>FC : submit_event(USER_MESSAGE, content, idempotency_key)
TS->>SC : run(identity_id, session_id, handler)
SC-->>TS : events until idle/end_turn
TS-->>TA : collected agent.message text
```

**Diagram sources**
- [turn.py:99-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L99-L187)

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

### Voice Call Handling (TELCO Channel)
For TELCO calls:
- Incoming call notifications are filtered by network type.
- Dedup claims prevent duplicate processing of call notifications.
- A session is opened and the call is processed; audio relay runs inside `keep_alive()`.
- On failure, the dedup lease is released; on success, it is marked done.

```mermaid
sequenceDiagram
participant SDK as "AgentDuet SDK"
participant TA as "TelecomAdapter"
participant S as "Session"
participant V as "VoiceCallService"
participant DB as "DedupRepo"
SDK->>TA : on_incoming_call(noti)
TA->>DB : claim("telco_call", noti.call_id)
alt claimed
TA->>S : open_session(session_id or new, subscriber_id, participant=from_address)
TA->>S : process_call(noti)
TA->>S : keep_alive()
TA->>V : run_call(call, external_id)
V-->>TA : completed
TA->>DB : mark_done("telco_call", noti.call_id)
else not claimed
TA-->>SDK : ignore duplicate
end
```

**Diagram sources**
- [adapter.py:121-148](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L121-L148)
- [call_relay.py:1-19](file://b3-qoder-backend/src/b3_backend/voice/call_relay.py#L1-L19)

**Section sources**
- [adapter.py:121-148](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L121-L148)
- [call_relay.py:1-19](file://b3-qoder-backend/src/b3_backend/voice/call_relay.py#L1-L19)

### Practical Examples and Patterns

#### Message Routing Example
- Incoming WhatsApp text is routed to the turn service with:
  - `external_id` = caller address.
  - `conversation` = echoed from incoming message.
  - `text` = extracted body.
  - `message_id` = original message ID used for idempotent submission.
- Outbound reply uses:
  - `to` = original sender.
  - `client_msg_id` = stable key for server-side dedup.
  - `conversation` = echoed from incoming message.

Validation references:
- [adapter.py:150-185](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L150-L185)
- [adapter.py:187-225](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L187-L225)
- [test_whatsapp_adapter.py:167-188](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L167-L188)

#### Error Handling Patterns
- Non-text payloads and non-WA networks are ignored without claiming dedup.
- Dedup lease is released on exceptions to allow immediate retry.
- Terminal send failures raise after exhausting retries; retryable errors back off and reuse `client_msg_id`.

Validation references:
- [adapter.py:150-185](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L150-L185)
- [adapter.py:187-225](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L187-L225)
- [test_whatsapp_adapter.py:230-261](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L230-L261)

#### Performance Optimization Techniques
- Per-conversation locks serialize turns for one user while allowing concurrent processing across users.
- Task dispatch avoids head-of-line blocking caused by SDK’s FIFO handler drain.
- Session reuse via `msg.session_id` and participant adoption reduces overhead.
- Keep-alive context maintains session liveness during long turns.
- Stable `client_msg_id` enables server-side deduplication of retries.

Validation references:
- [adapter.py:88-90](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L88-L90)
- [adapter.py:108-120](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L108-L120)
- [test_whatsapp_adapter.py:132-164](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L132-L164)

## Dependency Analysis
Component relationships and coupling:
- `TelecomAdapter` depends on:
  - AgentDuet SDK types for messaging and sessions.
  - `TurnService` for conversation orchestration.
  - `DedupRepo` for exactly-once processing.
  - Optional `VoiceCallService` for TELCO calls.
- `TurnService` depends on:
  - `ForwardClient` for event submission and SSE consumption.
  - `MappingRepo` for identity and session mapping.
  - `CursorRepo` for monotonic cursor advancement.
  - `DedupRepo` for event-level deduplication.
- Persistence layer:
  - `DedupRepo`, `MappingRepo`, `CursorRepo` operate over SQLAlchemy models.

```mermaid
graph LR
TA["TelecomAdapter"] --> SDK["AgentDuet SDK"]
TA --> TS["TurnService"]
TA --> DR["DedupRepo"]
TA --> VCS["VoiceCallService"]
TS --> FC["ForwardClient"]
TS --> MC["MappingRepo"]
TS --> CR["CursorRepo"]
DR --> DB[("Database")]
MC --> DB
CR --> DB
```

**Diagram sources**
- [adapter.py:25-43](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L25-L43)
- [turn.py:25-33](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L25-L33)
- [repos.py:8-8](file://b3-qoder-backend/src/b3_backend/store/repos.py#L8-L8)

**Section sources**
- [adapter.py:25-43](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L25-L43)
- [turn.py:25-33](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L25-L33)
- [repos.py:8-8](file://b3-qoder-backend/src/b3_backend/store/repos.py#L8-L8)

## Performance Considerations
- Concurrency control:
  - Per-conversation locks prevent race conditions and enforce Forward 409 semantics within a conversation.
  - TaskGroup-based dispatch prevents slow turns from blocking other conversations.
- Session management:
  - Reuse existing `session_id` when available; otherwise generate a new one.
  - Keep-alive context extends session lifetime during long operations.
- Outbound reliability:
  - Retryable errors trigger backoff with configurable delays.
  - Stable `client_msg_id` ensures server-side deduplication of retries.
- Dedup efficiency:
  - Lease-based dedup avoids unnecessary database writes for duplicates.
  - Stale lease recovery allows prompt replay after crashes.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Non-WA messages ignored:
  - Ensure incoming messages have `network == Network.WA`; otherwise they are skipped.
- Non-text payloads skipped:
  - Only text bodies are processed; image or other media payloads are ignored.
- Duplicate processing:
  - Verify `DedupRepo.claim` returns true; duplicates are skipped.
- Long-running turns:
  - Confirm `session.keep_alive()` is active; long turns should remain within keep-alive scope.
- Retry loops:
  - Check retryable error codes and delays; terminal errors will raise after retries.
- Voice call handling:
  - Ensure TELCO-only filtering; non-TELCO calls are ignored.
  - Verify dedup lease release on failures to allow retries.

Validation references:
- [adapter.py:108-185](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L108-L185)
- [adapter.py:187-225](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L187-L225)
- [test_whatsapp_adapter.py:276-286](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L276-L286)

**Section sources**
- [adapter.py:108-225](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L108-L225)
- [test_whatsapp_adapter.py:276-286](file://b3-qoder-backend/tests/unit/test_whatsapp_adapter.py#L276-L286)

## Conclusion
The WhatsApp integration built around `TelecomAdapter` provides robust connection management, reliable message processing, and resilient delivery with retry logic. It integrates tightly with the turn service for conversation orchestration and leverages deduplication strategies to ensure exactly-once processing. With per-conversation serialization, session keep-alive, and careful error handling, the system scales efficiently while maintaining correctness under at-least-once delivery guarantees.

[No sources needed since this section summarizes without analyzing specific files]
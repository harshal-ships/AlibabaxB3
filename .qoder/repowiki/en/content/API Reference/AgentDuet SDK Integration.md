# AgentDuet SDK Integration

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

**External Sources**
- [AgentDuet SDK 1.1.0b13 on PyPI](https://pypi.org/project/agentduet/1.1.0b13/)
- [agentduet-adapters (model adapters)](https://github.com/AgentDuet/agentduet-adapters)
</cite>

## Table of Contents
1. [Introduction and Scope](#introduction-and-scope)
2. [Installation and Requirements](#installation-and-requirements)
3. [Core Objects](#core-objects)
4. [Authentication](#authentication)
5. [WhatsApp Messaging](#whatsapp-messaging)
6. [Telco Voice Calls](#telco-voice-calls)
7. [Audio Configuration and Interruption](#audio-configuration-and-interruption)
8. [VoiceAgent and Model Adapters](#voiceagent-and-model-adapters)
9. [Trigger Conditions and Call Fallback](#trigger-conditions-and-call-fallback)
10. [Error Handling](#error-handling)
11. [Delivery Semantics and Failure Modes](#delivery-semantics-and-failure-modes)
12. [Integration with Qoder Cloud Agents](#integration-with-qoder-cloud-agents)

## Introduction and Scope

The AgentDuet Python SDK (`agentduet`, imported as `agentduet`) connects the Backend Server to B3Networks' telecom access layer: incoming and outgoing phone calls with real-time bidirectional PCM audio, and WhatsApp messaging. One `SessionManager` connection delivers both call and message notifications, and a single `Session` can carry a call and messages with the same customer.

**Integration scope for this project:**

| Channel | Network enum | Status |
|---|---|---|
| WhatsApp messaging | `Network.WA` | **In scope** — inbound and outbound text via `SendWAMessage` |
| Virtual Number / Telco Voice | `Network.TELCO` | **In scope** — inbound and outbound calls with PCM audio relay |
| DDUET / BaChat (Nexus chat relay) | `Network.DDUET` | **Out of scope** — the SDK supports it (`SendDduetMessage`, `msg.dduet`, DDUET media/function-call/handover APIs), but this integration must not use it. Ignore all DDUET-specific SDK surface. |

There is no SMS channel, no webhook subscription, and no phone-number provisioning API in this SDK. Numbers, WhatsApp Business Accounts and connector configuration are managed at [agentduet.com](https://agentduet.com); the SDK only consumes them through a connector identified by `AGENTDUET_CONNECTOR_UUID`.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README](https://pypi.org/project/agentduet/1.1.0b13/)
- [B3Networks Qoder Integration Architecture.html — Integration Scope](file://B3Networks%20Qoder%20Integration%20Architecture.html)

## Installation and Requirements

```bash
pip install agentduet==1.1.0b13
```

- Requires **Python 3.12+**.
- Runtime dependencies: `websockets>=15.0,<16`, `httpx>=0.27,<1`, `abxbus>=2.4,<3` (plus `tzdata` on Windows).
- Optional model adapters for `VoiceAgent` live in the separate Apache-2.0 package `agentduet-adapters` (Gemini Live, xAI Grok Voice, Alibaba Qwen-Omni, Amazon Nova Sonic):

```bash
pip install "agentduet[adapters]"               # experimentation: every adapter
pip install --pre "agentduet-adapters[gemini]"  # production: only the provider you call
```

Credentials come from the environment: `AGENTDUET_API_KEY` and `AGENTDUET_CONNECTOR_UUID` (optionally `AGENTDUET_BASE_URL` to point at a non-production server).

**Section sources**
- [AgentDuet SDK 1.1.0b13 on PyPI](https://pypi.org/project/agentduet/1.1.0b13/)

## Core Objects

The SDK has three moving parts, driven through three objects:

1. **`SessionManager`** — one persistent control connection per process. Authenticates, keeps a heartbeat, reconnects automatically, and delivers incoming call/message notifications at the **connector** level.
2. **`Session`** — an ephemeral, per-subscriber handle opened with `await sm.open_session(session_id, subscriber_id)`. Carries calls (`process_call` / `make_call`) and outbound messages (`send_message`). `session_id` is any unique string you choose; reusing it continues a conversation.
3. **`Call`** — a voice call with its own lazily-opened media connection. Two parties (`caller`, `callee`) plus the agent (your code); the agent listens via per-party `audio_stream()` and speaks via `send_audio()`.

```mermaid
graph TB
subgraph "Backend Server process"
SM["SessionManager<br/>one control connection"]
S1["Session (subscriber A)"]
S2["Session (subscriber B)"]
C1["Call<br/>voice media connection"]
end
AD["AgentDuet server"]
SM --> AD
SM --> S1
SM --> S2
S1 --> C1
```

Lifecycle: hold the manager inside `async with SessionManager(config) as sm:` — `__aenter__` connects; `start()` only begins notification delivery (idempotent, called for you by `run_forever()`). Register `@sm.on_incoming_call` / `@sm.on_incoming_message` handlers before `run_forever()` (or `start()`); notifications arriving in between are buffered (1000 frames), not dropped.

Key `SessionManager` members:

| Member | Description |
|---|---|
| `@on_incoming_call` | Receives `IncomingCallNotification` per incoming call |
| `@on_outgoing_call` | Receives `OutgoingCallNotification` for calls the subscriber places outside the SDK (requires `outbound_call` trigger) |
| `@on_incoming_message` | Receives `IncomingMessage` per inbound message (WA in scope) |
| `await open_session(session_id, subscriber_id, *, participant=None)` | Returns a `Session`; `participant` adopts that party's slot immediately |
| `await list_sessions(...)` | Active sessions for observability (`list[SessionInfo]`) |
| `await setup_trigger_conditions(config)` | Absolute replacement of server-side routing configuration |
| `await run_forever(install_signal_handlers=True)` | Start delivery and run until interrupted; pass `False` if the app owns SIGINT/SIGTERM |
| `await disconnect()` | Idempotent shutdown; called automatically on `async with` exit |

Key `Session` members (in-scope surface):

| Member | Description |
|---|---|
| `await process_call(noti)` | Claim a notified call; returns a ready `Call`. **Claim within 10 seconds** of the notification |
| `await make_call(dest, *, conversation=None)` | Create an outbound `Call` to an `Address` in `CallState.NEW`; then `dial()` |
| `await send_message(msg, *, client_msg_id=None, conversation=None)` | Send a `SendWAMessage`; returns `SendMessageResult`. `client_msg_id` is the idempotency key |
| `async with keep_alive(interval=20.0)` | Keeps an adopted session slot alive past the server's idle TTL |

`Address` is a frozen network+value pair: `Address.telco("+15551234567")` or `Address.whatsapp(value)`. (`Address.dduet(...)` exists in the SDK but is out of scope.)

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Architecture, API Reference](https://pypi.org/project/agentduet/1.1.0b13/)

## Authentication

All three modes go through `SessionManagerConfig.create()`:

| Mode | Arguments | Notes |
|---|---|---|
| API key | `api_key=`, `connector_uuid=` | The mode used by the Backend Server |
| mTLS | `cert_path=`, `key_path=` | Client certificate; credential never leaves TLS |
| Access token | `token_provider=` | Zero-arg sync/async callable returning a bearer token; called fresh before every connect and authenticated HTTP request; never cached by the SDK |

```python
from agentduet import SessionManagerConfig, CallAudioConfig
import os

config = SessionManagerConfig.create(
    api_key=os.getenv("AGENTDUET_API_KEY"),
    connector_uuid=os.getenv("AGENTDUET_CONNECTOR_UUID"),
    call_audio=CallAudioConfig(sample_rate=16000),
)
```

`base_url=` (or `AGENTDUET_BASE_URL`) overrides the production endpoint; explicit argument wins over the environment variable. The SDK warns when an API key or bearer token is paired with a non-loopback `ws://` URL. A `token_provider` failure raises `TokenProviderError` (subclass of `AuthenticationError`) at the operation that asked for the token: `async with` entry on first connect, `run_forever()` on a terminal reconnect failure, or the individual HTTP call.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Authentication](https://pypi.org/project/agentduet/1.1.0b13/)

## WhatsApp Messaging

Inbound WhatsApp messages arrive via `@sm.on_incoming_message` as `IncomingMessage`:

| Field | Description |
|---|---|
| `id` | Server-generated message id — **dedup inbound on this** |
| `subscriber_id` | Your business identity; pass to `open_session()` |
| `from_address` | The customer (`Address` on `Network.WA`); your reply target |
| `to_address` | You (same value as `subscriber_id`) |
| `network` | `Network.WA` for WhatsApp; unknown channels parse to `Network.UNKNOWN` — branch with an explicit `else` |
| `payload` | The raw WhatsApp webhook `content` node as a dict; shape depends on message type (text, button, image, …) |
| `session_id` | The session the server bound the message to, or `None` while the sender is anonymous |
| `conversation` | Opaque per-customer id derived by the server, stable forever. **Echo it back, never construct one** |

Outbound reply — open a session for the subscriber and send a `SendWAMessage` whose `data` is a WhatsApp Cloud API send payload:

```python
from agentduet import IncomingMessage, SendWAMessage, new_session_id

@sm.on_incoming_message
async def on_message(msg: IncomingMessage):
    session = await sm.open_session(msg.session_id or new_session_id(), msg.subscriber_id)
    result = await session.send_message(
        SendWAMessage(
            api_version="v23.0",
            data={
                "messaging_product": "whatsapp",
                "type": "text",
                "to": msg.from_address.value,
                "text": {"body": "Thanks, we got your message!"},
            },
        ),
        conversation=msg.conversation,  # echo it back; never build one yourself
    )
    if not result.success:
        logger.error("Send failed: %s (%s)", result.error_code, result.error_content)
```

Outbound retry is **application-owned** (the SDK never auto-retries sends):

- Reuse the same `client_msg_id` on every re-send of one logical message; the server dedups by it (a completed send replays its original result).
- On `SEND_IN_PROGRESS`, back off and retry with the same `client_msg_id`.
- On `TransportError`, retry after the connection re-establishes, same `client_msg_id`.
- A re-send after an ambiguous failure may duplicate downstream — size retries accordingly.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Reply to a WhatsApp message, Outbound retry](https://pypi.org/project/agentduet/1.1.0b13/)

## Telco Voice Calls

### Answering an incoming call

```python
from agentduet import IncomingCallNotification, new_session_id, CallClosedError

@sm.on_incoming_call
async def on_call(noti: IncomingCallNotification):
    session = await sm.open_session(new_session_id(), noti.subscriber_id)
    call = await session.process_call(noti)   # claim within the 10-second window

    @call.on_hangup
    def on_hangup(evt):
        logger.info("Call %s hung up", call.id)

    if not await call.answer():
        return
    try:
        async for chunk in call.caller.audio_stream():
            await call.send_audio(chunk)      # replace with the AI/Realtime bridge
    except CallClosedError:
        pass                                  # caller hung up mid-send: normal end
```

`IncomingCallNotification` carries `call_id`, `subscriber_id`, `from_address` (external caller), `to_address` (you), `network`, `created_at` (unix seconds), `session_id` and `conversation`. For inbound calls `caller` = the external participant, `callee` = your subscriber. An unclaimed call triggers the connector's `call_fallback` policy; a late or second claim raises `CallNotFoundError`.

### Placing an outbound call

```python
from agentduet import Address, new_session_id

session = await sm.open_session(new_session_id(), "your-subscriber-id")
call = await session.make_call(Address.telco("+15551234567"))
if await call.dial(ring_time_seconds=30):
    async for chunk in call.callee.audio_stream():
        await call.send_audio(chunk)
```

`call.origin` decides the verb: `CallOrigin.AGENT` (built by `make_call`) → `dial()`; `CallOrigin.SUBSCRIBER` / `CallOrigin.PARTICIPANT` (claimed notifications) → `answer()`. `dial()` raises `CallStateError` on the wrong origin.

### Call commands

All command methods return a truthy-on-success `CommandResult` (`success`, `error_code`, `error_message`, `payload`) — check the return value rather than catching exceptions for operational failures:

| Command | Effect |
|---|---|
| `answer()` | Answer an incoming call |
| `dial(ring_time_seconds=60)` | Ring an outbound call; falsy with `CALL_UNANSWERED` / `TIMEOUT` if unanswered |
| `connect(ring_time_seconds=60)` | 3-way conference (caller + callee + agent); agent starts in spy mode |
| `whisper()` / `barge()` / `spy()` | After `connect()`: speak to subscriber only / everyone / no one |
| `disconnect()` | End the call for all parties |
| `close()` | Release the agent; after `connect()` the two parties stay connected |
| `send_audio(pcm)` / `clear_send_audio_buffer()` | Queue outgoing audio / drop it instantly on interruption |
| `to_json()` / `Call.from_json(...)` | Cross-node call handoff, valid only in `CallState.NEW` |

Events: `@call.on_hangup` (payload `None`) and `@call.on_call_event(CallEvent.ERROR)` (dict with `error_code`, optional `error_message`). Sync handlers run on a worker thread.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Quick Start, Common Call Flows, API Reference](https://pypi.org/project/agentduet/1.1.0b13/)

## Audio Configuration and Interruption

`CallAudioConfig` is passed as `call_audio=` to `SessionManagerConfig.create()`:

| Field | Default | Notes |
|---|---|---|
| `sample_rate` | 16000 (when `call_audio=` omitted) | One of 8000 / 16000 / 24000 (`SampleRate`). Required when constructing `CallAudioConfig` yourself. `VoiceAgent.from_env()` defaults to 24000 |
| `buffer_size` | 1 MB | Outgoing ring buffer, power of two |
| `inbound_queue_maxsize` | 1000 | Per-track inbound chunk queue; oldest dropped when full; 0 = unbounded |

Audio is isolated per party: `call.caller.audio_stream()` and `call.callee.audio_stream()` each carry only that party. Sending is pull-based flow control: `send_audio()` fills the ring buffer and the server pulls as it plays. On a barge-in interruption signal, `await call.clear_send_audio_buffer()` drops queued audio immediately so the agent stops talking. `send_audio()` raises `BufferFullError` when the buffer is full (throttle the producer) and `CallClosedError` after hangup (treat as the stop signal).

For the Qoder Realtime bridge: Qoder Realtime expects PCM16 **16 kHz** input and emits PCM16 **24 kHz** output, so configure the SDK call leg accordingly and resample in the Backend Server where the rates differ (see [Voice Conversations](../Message%20Processing%20%26%20Communication/Voice%20Conversations.md)).

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Audio Configuration, Audio Buffering and Interruption](https://pypi.org/project/agentduet/1.1.0b13/)
- [B3Networks Qoder Integration Architecture.html — Voice Conversations](file://B3Networks%20Qoder%20Integration%20Architecture.html)

## VoiceAgent and Model Adapters

`VoiceAgent` is a model-agnostic runner for the Task Delegation voice pattern: it answers calls, opens a model session per call, streams audio both ways, handles barge-in, dispatches tool calls and cleans up on hangup.

```python
from agentduet import VoiceAgent
from agentduet_adapters.gemini import GeminiLive

VoiceAgent.from_env().run(
    GeminiLive(instruction="You are a warm phone concierge. Keep replies short.")
)
```

| Method | Description |
|---|---|
| `VoiceAgent(config, *, tools=None, on_transcript=None, on_usage=None, inbound=InboundCallMode.ALL)` | Direct construction |
| `VoiceAgent.from_env(*, sample_rate=24000, ...)` | From `AGENTDUET_API_KEY` / `AGENTDUET_CONNECTOR_UUID` / `AGENTDUET_BASE_URL` |
| `run(model)` / `await serve(model)` | Serve inbound calls until interrupted |
| `call_out(dest, model, *, subscriber, ...)` / `await dial(...)` | One-shot outbound call on its own client |
| `await place_call(dest, model, *, subscriber, ...)` | Outbound call sharing the running `serve()` client |

Caution: `inbound=` rewrites the connector's trigger conditions absolutely on startup (message toggles reset to defaults); pass `inbound=None` to leave the server-side configuration untouched.

Custom models implement two protocols (no base class): `VoiceModel.open()` → `ModelSession` with `push_audio(pcm)`, `events()` (yields `AudioOut` / `Interrupted` / `ToolCall` / `TranscriptDelta` / `Usage`), `send_tool_result(call_id, result)` and `close()`. This is the seam where a B3-chosen realtime voice model delegates lookup/transaction tasks to Qoder Cloud Agents through the `tools=` handler.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — VoiceAgent, The adapter seam](https://pypi.org/project/agentduet/1.1.0b13/)

## Trigger Conditions and Call Fallback

By default the server delivers inbound calls (`InboundCallMode.ALL`) and inbound messages. `TriggerConditionsBuilder` changes routing; the built config **fully replaces** the server-side configuration and persists across reconnects — send it once, and set every flow you want:

```python
from agentduet import InboundCallMode, TriggerConditionsBuilder, CallFallback

trigger_config = (
    TriggerConditionsBuilder()
    .inbound_call(InboundCallMode.ALL)     # ALL | MISSED_ONLY | NO
    .outbound_call(False)                  # notify subscriber calls placed outside the SDK
    .inbound_message(True)                 # inbound WhatsApp messages
    .call_fallback(CallFallback.CONNECT_TO_DESTINATION)  # or DROP
    .build()
)
await sm.setup_trigger_conditions(trigger_config)
```

`call_fallback` governs calls nobody claims (offline connector, expired 10-second claim window, session cap): `CONNECT_TO_DESTINATION` connects without the agent, `DROP` hangs up (optionally after a `drop_message()` of 1–500 characters spoken in a fixed English voice). `fallback_recording(True)` records fallback-connected calls; retrieve them via `@sm.on_call_recording` + `sm.download_recording()` (Ogg Opus stereo) — acknowledging deletes them server-side; unacknowledged recordings expire after 30 days.

Trigger conditions route notifications only; `make_call()`/`dial()` work regardless.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Trigger Conditions](https://pypi.org/project/agentduet/1.1.0b13/)

## Error Handling

Operational failures (server `success=false`, timeouts) come back as `CommandResult` / `SendMessageResult` — **not exceptions**. Exceptions signal connection loss, programmer errors, and auth/session problems. Catch `AgentDuetError` for any SDK error:

| Exception | Meaning |
|---|---|
| `TransportError` | Session-manager link failed/lost (a lost *voice* link surfaces as `CallClosedError` instead) |
| `RequestTimeoutError` | Server did not answer in time; **deliberately not a subclass of `TransportError`** |
| `AuthenticationError` / `TokenProviderError` | Auth failures; provider raised or returned a blank/non-string token |
| `CallClosedError` | Call over or media link lost mid-operation — the stop signal |
| `CallStateError` | Operation in an incompatible call state (e.g. `dial()` on an inbound call) |
| `CallInProgressError` | `make_call` to a destination with a live call on this session |
| `CallNotFoundError` | No pending call for the id (expired claim window or already taken) |
| `SessionAlreadyExistsError` / `SessionNotFoundError` / `SubscriberMismatchError` / `ParticipantsFullError` | Session problems (`SessionError` subclasses) |
| `ChannelNotConfiguredError` | Channel (e.g. WhatsApp) not configured on the server |
| `QuotaExceededError` / `OutboundOverflowError` / `ForbiddenError` / `InvalidRequestError` | Request-level rejections |
| `BufferFullError` | Outgoing audio ring buffer full |
| `MessageError` | Unsupported message type passed to `send_message()` |

In-scope `MessageErrorCode` values on a falsy `SendMessageResult`:

| Code | Meaning / action |
|---|---|
| `QUOTA_EXCEEDED` | Connector session cap full; back off |
| `SESSION_BUSY` / `SESSION_NOT_FOUND` / `SESSION_CLOSED` / `SESSION_ALREADY_EXISTS` | Session state problems |
| `SUBSCRIBER_MISMATCH` / `PARTICIPANTS_FULL` | Session ownership/capacity |
| `INVALID_REQUEST` | Payload format invalid |
| `REMOTE_ERROR` | Provider (Meta/WhatsApp) rejected the message |
| `SEND_IN_PROGRESS` | Same `client_msg_id` still in flight; back off and re-send it |
| `OUTBOUND_MSG_OVERFLOW` | Server outbound queue full; back off and re-send |
| `SERVER_DRAINING` | Node shutting down; reconnect and re-send |
| `UNKNOWN` | Forward-compatible fallback |

(`SESSION_EXPIRED`, `FORBIDDEN`, `AMBIGUOUS_BA` are DDUET-specific and out of scope.)

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Error Handling, Message errors](https://pypi.org/project/agentduet/1.1.0b13/)

## Delivery Semantics and Failure Modes

What the SDK handles, and what the Backend Server owns:

- **At-least-once inbound delivery**: notifications can be redelivered after reconnect/reclaim. Dedup messages on `IncomingMessage.id` and calls on `IncomingCallNotification.call_id`.
- **No ordering guarantee**: connector-wide competing-consumer delivery; correlate by `(subscriber_id, from_address)` yourself.
- **Session idle eviction**: server sessions have a sliding idle TTL (default 60 s). The next `process_call` / `make_call` / `send_message` transparently re-opens and retries once.
- **Reconnects**: full-jitter exponential backoff (first retry ≤1 s, capped 8 s); dead link detected within 20 s. Established calls are unaffected (independent voice WebSocket); a dropped voice transport fires `on_hangup` and raises `CallClosedError` on in-flight commands.
- **Backpressure**: bounded inbound queues drop the oldest chunk when full; `send_audio()` raises `BufferFullError` when the outbound buffer is full.
- **Shutdown**: leaving `async with` (or a signal in `run_forever()`) cancels running handler tasks — put `await call.close()` in `try`/`finally`.
- **Concurrency**: each incoming call runs in its own asyncio task; handlers are ordinary `async`/`await` code.
- **Logging**: standard `logging` under the `agentduet` hierarchy with a `NullHandler`; the app configures levels. Secrets are never logged.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Failure Modes and Delivery Semantics, Logging](https://pypi.org/project/agentduet/1.1.0b13/)

## Integration with Qoder Cloud Agents

In the target architecture the AgentDuet SDK Adapter inside the Backend Server uses this SDK as follows:

- **WhatsApp text (Direct Conversation)**: `@sm.on_incoming_message` → Identity/Session Mapper resolves `identity_id`/`sess_…` → Forward Client posts `user.message` → `agent.message` from the SSE stream → `session.send_message(SendWAMessage(...), conversation=msg.conversation)`.
- **Voice (Realtime Conversation, Beta)**: `@sm.on_incoming_call` → `process_call` + `answer()` → relay `call.caller.audio_stream()` into Qoder Realtime `audio.append` (PCM16 16 kHz) and Realtime `audio.delta` (PCM16 24 kHz) back into `call.send_audio()`; on `playback.interrupt` call `clear_send_audio_buffer()`.
- **Voice (Task Delegation)**: a `VoiceAgent` custom model handles the call; its `tools=` handler forwards lookup/transaction tasks to a Qoder Forward Session and speaks the result.
- **Agent-Initiated Outreach (Custom Tool)**: a `type: custom` tool declared in the Template pauses the Qoder Session at `requires_action`; the Backend Server opens an AgentDuet session and sends the WhatsApp message, then posts `user.custom_tool_result`.

Note the two distinct "session" concepts: the AgentDuet `Session` (ephemeral telecom handle, `session_id` chosen by the Backend Server) and the Qoder Forward Session (`sess_…`, one conversation). The Identity/Session Mapper owns the mapping between them.

**Section sources**
- [B3Networks Qoder Integration Architecture.html — Solution Overview, Channel Patterns, Message Flow, Voice Conversations](file://B3Networks%20Qoder%20Integration%20Architecture.html)
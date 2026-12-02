---
kind: external_dependency
name: AgentDuet — B3Networks telecom access layer
slug: agentduet
category: external_dependency
category_hints:
    - vendor_identity
    - framework_behavior
    - sdk_real_api
scope:
    - '**'
source_files:
    - B3Networks Qoder Integration Architecture.html
---

### Identity
B3Networks' telecom access layer providing virtual numbers (Telkomsel), voice and WhatsApp messaging. Consumed from the Backend Server through the **`agentduet==1.1.0b13` Python SDK** (PyPI package `agentduet`, imported as `agentduet`, Python 3.12+, deps `websockets>=15,<16` / `httpx>=0.27,<1` / `abxbus>=2.4,<3`). Docs: https://pypi.org/project/agentduet/1.1.0b13/. Credentials (`AGENTDUET_API_KEY`, `AGENTDUET_CONNECTOR_UUID`) come from agentduet.com; optional `AGENTDUET_BASE_URL` overrides the endpoint.

### Channel scope (project rule)
- **In scope**: WhatsApp (`Network.WA`, `SendWAMessage`) and Virtual Number / Telco Voice (`Network.TELCO`, `Address.telco(...)`).
- **Out of scope**: DDUET / BaChat (`Network.DDUET`, `SendDduetMessage`, `msg.dduet`, DDUET media upload/download, function calls, handover). The SDK supports it but this integration must not use it. There is no SMS channel and no webhook/number-provisioning API in the SDK.

### Real SDK shape (verified against 1.1.0b13 README)
- Three objects: `SessionManager` (one persistent control connection per process; `async with SessionManager(config)` connects via `__aenter__`, `start()` only begins delivery, `run_forever()` runs until shutdown), `Session` (ephemeral per-subscriber handle from `await sm.open_session(session_id, subscriber_id)`), `Call` (per-call media connection, lazily opened).
- Inbound: `@sm.on_incoming_call` (`IncomingCallNotification`) and `@sm.on_incoming_message` (`IncomingMessage` with `id`, `subscriber_id`, `from_address`, `payload`, `session_id`, `conversation`). Claim calls with `session.process_call(noti)` within **10 seconds**; unclaimed calls follow the connector's `call_fallback` (connect or drop).
- WhatsApp reply: `session.send_message(SendWAMessage(api_version=..., data={...WhatsApp Cloud API payload...}), conversation=msg.conversation)` — `conversation` is echoed, never built; recipient is the payload `to`. Returns `SendMessageResult` (check `.success`, `.error_code`); retry is application-owned with a stable `client_msg_id` (server dedups).
- Voice: `call.answer()` / `make_call(Address.telco(...))` + `dial()`; per-party audio via `call.caller.audio_stream()` / `call.callee.audio_stream()`; outbound `call.send_audio()`; barge-in via `call.clear_send_audio_buffer()`; `CallClosedError` is the normal stop signal. `CallAudioConfig.sample_rate` ∈ {8000, 16000, 24000}. `connect()`/`whisper()`/`barge()`/`spy()` for 3-way assist; `to_json()`/`from_json()` for cross-node handoff (only `CallState.NEW`).
- `VoiceAgent` + separate `agentduet-adapters` package (Gemini Live, Grok Voice, Qwen-Omni, Nova Sonic) implement the Task Delegation pattern; custom models implement the `VoiceModel`/`ModelSession` protocols.
- Delivery: at-least-once inbound (dedup on `IncomingMessage.id` / `call_id`), no ordering guarantee, session idle TTL ~60 s with transparent re-open, auto-reconnect with 1–8 s full-jitter backoff.
- Errors: operational failures return `CommandResult`/`SendMessageResult`; exceptions (`AgentDuetError` hierarchy) signal connection/auth/state problems. `RequestTimeoutError` is **not** a `TransportError` subclass.

### Integration shape
- Inbound WhatsApp → Backend Server maps channel conversation to a Qoder Forward Session (`user.message`), delivers `agent.message` back via `SendWAMessage`.
- Voice calls bridged: PCM16 relayed between the AgentDuet call leg and Qoder Realtime WSS (16 kHz in / 24 kHz out; resample where the SDK leg rate differs).
- AgentDuet session actions (message delivery, session start, call end) exposed as Qoder custom tools executed in the Backend Server.
- Existing stdio MCP servers can be kept as custom tools or republished as Streamable HTTP endpoints consumed via Qoder's MCP Connector.
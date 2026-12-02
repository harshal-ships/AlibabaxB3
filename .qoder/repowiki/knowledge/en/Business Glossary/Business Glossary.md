---
kind: business_term
name: Business Glossary
category: business_term
scope:
    - '**'
---

### Backend Server
- Definition：The B3Networks-side integration service that replaces the old Host Agent. It owns the AgentDuet SDK Adapter, Identity/Session Mapper, Forward Client, Tool Handlers, Token Manager and Admin Module, and bridges AgentDuet channels to Qoder Cloud Agents in Forward Mode.
- Aliases：B3 Backend Server

### Forward Mode
- Definition：The Qoder Cloud Agents deployment pattern used here: the Backend Server creates and owns Sessions and Events, while Qoder hosts the Agent Loop, sandbox and model catalog. Contrasts with a fully self-hosted agent runtime.

### SA Key
- Definition：Long-lived credential generated in the Qoder console and stored in B3Networks' secrets store. Used only by the Backend Server's Token Manager to exchange for short-lived Administrator SAT and per-Identity SATs; rotation/revocation happens in the console.
- Aliases：Service Account Key

### Administrator SAT
- Definition：Short-lived token (≤12h) obtained by exchanging the SA Key at `POST /api/v1/serviceToken/exchange`. Grants access to Forward admin APIs (templates, identities, usage) of the account; cached in process memory.
- Aliases：Admin SAT

### Identity SAT
- Definition：Per-end-user short-lived token (1s–12h) issued at `POST /identities/{id}/service_account_tokens`. Scoped to sessions, configuration and Vaults of that Identity only; cached per Identity and renewed before expiry. Revocable immediately via `auth_token_id`.
- Aliases：User SAT

### Template
- Definition：Shared assistant baseline (`tmpl_…`) defining the model, system prompt, tools (up to 128), MCP servers (up to 20), Skills, files and default Environment. Compiled together with an Identity Config into a Session's effective config.

### Identity
- Definition：One end user in Qoder (`idn_…`); created by the Backend Server on first contact from a phone number. `external_id` holds the B3Networks identifier and must be unique (a duplicate `external_id` returns 409 conflict). `identity_disabled` (409) is a different condition: session/execution requests for a disabled Identity are rejected. Lifecycle supports disable/enable, clear, delete.

### Identity Config
- Definition：Per-Identity override of a Template's settings (system prompt, model, tools/toolsets, mcp_servers, skills, files, vaults, environment_variables). Omitted fields keep current value; setting a field to `null` restores Template inheritance. Applies to new Sessions and the next turn of existing Sessions.

### Session
- Definition：One text conversation (`sess_…`) under an Identity and Template pair, with a Credits budget. Reused across turns until a silence window triggers a new Session; archived Sessions keep history but accept no new messages.

### Memory Store
- Definition：Cross-session persistence scoped to an Identity+Template pair. A default Memory Store is created on Session creation and injected into each new Session; the agent reads/writes by path, up to 100 KiB per memory.

### Vault
- Definition：Credential store for MCP services. Two scopes: Workspace Vault (shared by all users, created with Administrator SAT) and Identity Vault (per-user, created with that Identity's SAT). Supports `static_bearer`, `mcp_oauth` (with refresh), and `environment_variable` credential types; secret fields are write-only.

### Built-in toolset
- Definition：Qoder's sandbox toolset (`agent_toolset_20260401`) including Files and Commands (Bash, Read, Write) executed inside the managed Ubuntu 22.04 sandbox.

### Custom tool
- Definition：A tool declared as `type: custom` in a Template. Execution runs in the Backend Server (not Qoder's sandbox); the Backend Server calls internal APIs or AgentDuet session actions and posts `user.custom_tool_result` keyed by the tool-call event ID, giving exactly-once business action semantics.

### MCP over Streamable HTTP
- Definition：Business systems exposing an HTTPS MCP endpoint are connected via `mcp_servers` with `type: http`. Cloud Agents calls them directly, pulling credentials from a Vault matched by `mcp_server_url`. Existing stdio MCP servers can be republished as Streamable HTTP or kept as custom tools.
- Aliases：HTTP MCP

### Tool permission policy
- Definition：Controls when a tool may execute: `always_allow`, `always_ask`, or `always_deny`. For `always_ask`, the agent pauses before execution and records the decision as a `user.tool_confirmation` event (`allow` or `deny`).

### Requires-action pause
- Definition：When the agent needs a custom tool result, the session transitions to `idle · requires_action` with `stop_reason.event_ids` listing pending tool calls. The Backend Server must execute the tool and post `user.custom_tool_result` to resume the session.

### Credits
- Definition：Usage accounting unit tracked per model request (`span.model_request_end.model_usage.credits`), per session (`session.usage.total_credits`), and aggregated hourly by Identity and Template. Each Service Account has a dedicated Credits pool and a per-Account quota.

### Reconciliation ladder
- Definition：Three-level usage audit: (1) per-request credit increment from `span.model_request_end`, summed after deduplication by event ID; (2) latest `session.usage.total_credits` per session; (3) hourly Identity/Template aggregates via `GET /usage/identities|templates` (Beijing-time hours, up to 744h window). Compared against a B3-side ledger storing `external_id`, `identity_id`, `session_id`, `total_credits`.

### Qoder Hooks
- Definition：Device-side hooks for the Qoder CLI/IDE that invoke a local program on `SessionStart`, `UserPromptSubmit`, `PostToolUse`, `Stop` lifecycle events, passing JSON on stdin. Used to ship prompts, tool activity and replies to an enterprise log platform (SLS/AgentLoop). Registered in `~/.qoder/settings.json` or `.qoder/settings.json`.
- Aliases：Hooks

### AgentDuet SDK
- Definition：The B3Networks telecom access SDK, pinned to `agentduet==1.1.0b13` (Python 3.12+; deps `websockets>=15,<16`, `httpx>=0.27,<1`, `abxbus>=2.4,<3`). The Backend Server holds one persistent `SessionManager` connection per connector to receive inbound WhatsApp messages and Telco calls and to send replies/audio. There are no HTTP webhooks, no SMS channel, and no number-provisioning API in the SDK.
- Aliases：agentduet

### Channel scope (project rule)
- Definition：In scope for this integration: WhatsApp (`Network.WA`, text via `SendWAMessage`) and Virtual Number / Telco Voice (`Network.TELCO`, calls via `Address.telco(...)`). Out of scope: DDUET / BaChat (`Network.DDUET`, `SendDduetMessage`, DDUET media/function-call/handover APIs) — present in the SDK but must not be used here.
- Aliases：WA, TELCO

### SessionManager
- Definition：The SDK's single persistent control connection to AgentDuet. Created via `SessionManagerConfig.create(api_key=, connector_uuid=, call_audio=, ...)`; `async with SessionManager(config)` connects in `__aenter__`; `start()` only begins delivery (it does not connect); `run_forever()` runs until shutdown. Inbound handlers are registered with `@sm.on_incoming_message` / `@sm.on_incoming_call`; notifications arriving before delivery starts are buffered. Auto-reconnects with 1–8 s full-jitter backoff; dead link detected ≤20 s.

### Session (AgentDuet)
- Definition：A telecom session opened with `await sm.open_session(session_id, subscriber_id)`; carries messaging and calls for one subscriber. Distinct from a Qoder Forward Session (`sess_…`). Server sessions have a sliding idle TTL (~60 s default) and are transparently re-opened on the next operation. `send_message()` returns a `SendMessageResult` (check `success`; retry with a stable `client_msg_id`); inbound messages/calls are at-least-once — dedup on `IncomingMessage.id` / `call_id`.
- Aliases：AgentDuet Session

### Call
- Definition：A Telco voice call object claimed with `session.process_call(noti)` within the 10-second claim window (an unclaimed call follows the connector's `call_fallback` policy; a late claim raises `CallNotFoundError`). Operations: `answer/dial/connect/whisper/barge/spy/disconnect/close`, `send_audio()`, `clear_send_audio_buffer()`; per-party audio via `call.caller.audio_stream()` / `call.callee.audio_stream()`. `CallClosedError` is the normal stop signal once the call ends or the voice link drops.

### Connector
- Definition：The AgentDuet-side business connection identified by `connector_uuid` in `SessionManagerConfig`. Trigger conditions (`TriggerConditionsBuilder`: `inbound_call`, `outbound_call`, `inbound_message`, `call_fallback`, `drop_message`, `fallback_recording`) are configured per connector, not in application code.

### subscriber_id
- Definition：The AgentDuet identifier of the end user (customer) a Session belongs to. The Identity/Session Mapper maps it (with channel identifiers) to a Qoder `identity_id`.

### SendWAMessage
- Definition：The SDK's WhatsApp send message type: `SendWAMessage(api_version=..., data={raw WhatsApp send payload})`, passed to `session.send_message(..., conversation=msg.conversation)` — the inbound `conversation` must be echoed back, never constructed. Failures return a falsy `SendMessageResult` with a `MessageErrorCode`, not an exception.

### CallAudioConfig
- Definition：SDK audio configuration for the Telco leg: `sample_rate` ∈ {8000, 16000, 24000} Hz PCM16 mono, `buffer_size`, `inbound_queue_maxsize`. Qoder Realtime expects 16 kHz input and emits 24 kHz output, so the adapter resamples where rates differ.

### Enterprise Pilot
- Definition：Nine-item pilot scope validating token lifecycle, multi-user isolation, MCP + dual vaults, hooks audit, stream recovery/idempotency, latency, voice (Indonesian + English), concurrency, and multi-doc Q&A with permission-aware citations.

---
trigger: always_on
---

# Integration Scope — B3Networks × Qoder Cloud Agents

## In scope

- **WhatsApp (`WA`)**: text messaging via `Network.WA` / `SendWAMessage` in the AgentDuet SDK.
- **Virtual Number / Telco Voice (`TELCO`)**: voice calls via `Network.TELCO` / `Address.telco(...)`, with audio relayed to the Qoder Realtime API.
- Both channels are accessed exclusively through the **`agentduet==1.1.0b13` Python SDK** (Python 3.12+). Do not invent alternative transports.

## Out of scope — do not use or generate

- **DDUET / BaChat**: everything related to `Network.DDUET`, `SendDduetMessage`, `msg.dduet`, DDUET media / function-call / handover APIs, `NotSubscribedError`, and DDUET-only `MessageErrorCode`s (`SESSION_EXPIRED`, `FORBIDDEN`, `AMBIGUOUS_BA`). These exist in the SDK but must never be used by this integration.
- **SMS**: the SDK has no SMS channel. Do not add SMS handling, SMPP, sender IDs, or SMS gateways.
- **Webhooks**: inbound traffic arrives over the SDK's persistent `SessionManager` connection (`@sm.on_incoming_message`, `@sm.on_incoming_call`). There are no HTTP webhooks, webhook signatures, or number-provisioning APIs in the SDK.

## SDK facts that must not be assumed away

- `SessionManagerConfig.create(api_key=..., connector_uuid=..., call_audio=CallAudioConfig(...))`; connect with `async with SessionManager(config) as sm:` — `start()` alone only begins delivery, it does **not** connect. Run with `await sm.run_forever()`.
- Claim inbound calls with `session.process_call(noti)` within **10 seconds**; a late claim raises `CallNotFoundError`.
- Replies: `session.send_message(SendWAMessage(...), conversation=msg.conversation)` — echo the inbound `conversation`, never construct one. Check `SendMessageResult.success`; retries are application-owned with a stable `client_msg_id`.
- Inbound delivery is at-least-once: dedup on `IncomingMessage.id` / `call_id`; no ordering guarantee.
- Operational failures return `CommandResult` / `SendMessageResult`; exceptions (`AgentDuetError` hierarchy) cover connection/auth/session problems. `RequestTimeoutError` is deliberately **not** a subclass of `TransportError`. `CallClosedError` is the normal call-stop signal.
- Telco audio: PCM16 at `CallAudioConfig.sample_rate` ∈ {8000, 16000, 24000} Hz. Qoder Realtime expects 16 kHz input / 24 kHz output — resample where rates differ.

## Authoritative references

- Architecture spec: `B3Networks Qoder Integration Architecture.html` (workspace root).
- SDK truth: https://pypi.org/project/agentduet/1.1.0b13 (README; use `https://pypi.org/pypi/agentduet/1.1.0b13/json` if the HTML page is JS-blocked).
- Qoder API truth: https://docs.qoder.com/cloud-agents (forward overview, authentication, templates/identities/sessions create, usage, realtime, tools, vaults).
- Verified summaries: `.qoder/repowiki/knowledge/en/` cards and `.qoder/repowiki/en/content/API Reference/AgentDuet SDK Integration.md`.
# Text Message Handling

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

**External Sources**
- [AgentDuet SDK 1.1.0b13 on PyPI](https://pypi.org/project/agentduet/1.1.0b13/)
- [Qoder Forward — Create a session](https://docs.qoder.com/cloud-agents/api/forward/sessions/create)
</cite>

## Table of Contents
1. [Introduction and Scope](#introduction-and-scope)
2. [Inbound WhatsApp Messages](#inbound-whatsapp-messages)
3. [Mapping to Qoder Sessions](#mapping-to-qoder-sessions)
4. [Outbound Replies via SendWAMessage](#outbound-replies-via-sendwamessage)
5. [Idempotency and Retry](#idempotency-and-retry)
6. [Error Handling](#error-handling)
7. [Agent-Initiated Outreach](#agent-initiated-outreach)
8. [Performance and Ordering](#performance-and-ordering)

## Introduction and Scope

Text messaging in this integration is **WhatsApp only** (`Network.WA`), carried by the `agentduet==1.1.0b13` Python SDK. There is no SMS channel: earlier assumptions about SMPP, sender IDs, segmentation and provider webhooks do not apply — the SDK delivers inbound messages over its persistent `SessionManager` WebSocket connection, not HTTP webhooks. DDUET / BaChat (`Network.DDUET`, `SendDduetMessage`) exists in the SDK but is **out of scope** for this integration.

The end-to-end pattern is the architecture's **Direct Conversation**: the Backend Server sends the customer's message text as `user.message` to a Qoder Forward Session and delivers the `agent.message` reply back through the AgentDuet SDK.

```mermaid
sequenceDiagram
participant Cust as "Customer (WhatsApp)"
participant AD as "AgentDuet"
participant SM as "SessionManager<br/>(Backend Server)"
participant MAP as "Identity & Session Mapper"
participant FC as "Forward Client"
participant QA as "Qoder Cloud Agents"
Cust->>AD : WhatsApp message
AD->>SM : IncomingMessage (@sm.on_incoming_message)
SM->>MAP : resolve external_id → identity_id, conversation → sess_…
SM->>FC : user.message text
FC->>QA : POST /sessions/{id}/events (Identity SAT)
QA-->>FC : SSE agent.message
FC->>SM : reply text
SM->>AD : session.send_message(SendWAMessage, conversation=msg.conversation)
AD->>Cust : WhatsApp reply
```

**Section sources**
- [B3Networks Qoder Integration Architecture.html — Channel Patterns, Message Flow](file://B3Networks%20Qoder%20Integration%20Architecture.html)
- [AgentDuet SDK 1.1.0b13 README — Reply to a WhatsApp message](https://pypi.org/project/agentduet/1.1.0b13/)

## Inbound WhatsApp Messages

Register one handler on the `SessionManager`; every inbound message on every channel arrives there, so branch on `msg.network` with an explicit `else` (unknown channels parse to `Network.UNKNOWN` rather than raising):

```python
from agentduet import IncomingMessage, Network

@sm.on_incoming_message
async def on_message(msg: IncomingMessage):
    if msg.network is not Network.WA:
        return  # only WhatsApp is in scope
    ...
```

`IncomingMessage` fields used by the Backend Server:

| Field | Use |
|---|---|
| `id` | Server-generated unique id — the inbound dedup key (delivery is at-least-once) |
| `subscriber_id` | The B3 business identity (the WhatsApp Business number); pass to `open_session()` |
| `from_address` | The customer's `Address`; `from_address.value` is the reply target and the `external_id` basis for the Qoder Identity |
| `payload` | The raw WhatsApp webhook `content` node as a dict; its shape depends on the message type (text, button, image, …) — inspect it to extract text or decide how to reply |
| `session_id` | The AgentDuet session the server bound the message to, or `None` while the sender is anonymous |
| `conversation` | Opaque per-customer conversation id derived by the server, stable forever — **echo it on sends, never construct one** |

Text extraction reads the WhatsApp payload shape, e.g. `msg.payload["text"]["body"]` for a text message. Media and interactive types carry different nodes; handle or politely decline them per business rules.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — IncomingMessage, Reply to a WhatsApp message](https://pypi.org/project/agentduet/1.1.0b13/)

## Mapping to Qoder Sessions

Two distinct session concepts must not be conflated:

- **AgentDuet session** — ephemeral telecom handle. Open with `await sm.open_session(msg.session_id or new_session_id(), msg.subscriber_id)`; reusing the notification's `session_id` keeps the customer on one session and one concurrency slot. Server sessions idle-evict after ~60 s and are transparently re-opened on the next send.
- **Qoder Forward Session** (`sess_…`) — one conversation under an Identity (`idn_…`) and Template (`tmpl_…`). The Identity/Session Mapper creates the Identity from the customer's phone number on first contact (`POST /api/v1/forward/identities` with `external_id`), creates a Session per conversation window (`POST /api/v1/forward/sessions` with `identity_id` + `template_id`), and reuses it across turns until a silence window triggers a new Session.

The mapper's store keys the Qoder side on `(external_id, conversation)` so follow-ups land on the same `sess_…`, while the AgentDuet side is keyed by the notification's `session_id` / `subscriber_id`.

**Section sources**
- [B3Networks Qoder Integration Architecture.html — Resource Model and Multi-User Design](file://B3Networks%20Qoder%20Integration%20Architecture.html)
- [Qoder Forward — Create an identity](https://docs.qoder.com/cloud-agents/api/forward/identities/create)
- [Qoder Forward — Create a session](https://docs.qoder.com/cloud-agents/api/forward/sessions/create)

## Outbound Replies via SendWAMessage

`session.send_message()` takes a `SendWAMessage` whose `data` is a WhatsApp Cloud API send payload; the recipient is the payload's `to` field:

```python
from agentduet import SendWAMessage, new_session_id

session = await sm.open_session(msg.session_id or new_session_id(), msg.subscriber_id)
result = await session.send_message(
    SendWAMessage(
        api_version="v23.0",
        data={
            "messaging_product": "whatsapp",
            "type": "text",
            "to": msg.from_address.value,
            "text": {"body": reply_text},   # from the Qoder agent.message event
        },
    ),
    conversation=msg.conversation,          # echoed, never built
)
if not result.success:
    logger.error("Send failed: %s (%s)", result.error_code, result.error_content)
```

`SendMessageResult` fields: `success`, `response_content` (provider response), `error_code` (a `MessageErrorCode`), `error_content` (human-readable detail). Operational send failures are **returned, not raised** — always check `result.success`.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Reply to a WhatsApp message, SendMessageResult](https://pypi.org/project/agentduet/1.1.0b13/)

## Idempotency and Retry

The SDK does not auto-retry outbound sends; delivery is at-least-once and retry is the application's responsibility:

- Pass a stable `client_msg_id` and **reuse the same value** on every re-send of one logical message. The server dedups by it: a completed send replays its original result (no duplicate); an interrupted send re-POSTs. Omit it and the SDK mints one.
- On `SEND_IN_PROGRESS`, back off and retry with the same `client_msg_id`.
- On `TransportError` (connection lost mid-send), retry after the connection re-establishes, again with the same `client_msg_id`.
- A re-send after an ambiguous failure may duplicate downstream — size retries accordingly.

On the Qoder side, the Forward Client applies the architecture's retry policy independently: 429/5xx retried at 1/2/4 s up to 3 times, reusing the same `Idempotency-Key` on write requests.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Outbound retry (application-owned)](https://pypi.org/project/agentduet/1.1.0b13/)
- [B3Networks Qoder Integration Architecture.html — Integration Practices](file://B3Networks%20Qoder%20Integration%20Architecture.html)

## Error Handling

In-scope `MessageErrorCode` values on a falsy `SendMessageResult`:

| Code | Meaning | Backend Server action |
|---|---|---|
| `QUOTA_EXCEEDED` | Connector session cap full | Back off; reuse an existing session instead of minting new ids |
| `SESSION_BUSY` | Session bound to another live connection | Serialize per-session work |
| `SESSION_NOT_FOUND` / `SESSION_CLOSED` | Session evicted/closed | Normally transparently re-opened by the SDK; re-send if surfaced |
| `SESSION_ALREADY_EXISTS` | Id collision | Choose a fresh session id |
| `SUBSCRIBER_MISMATCH` | Wrong subscriber for the session | Fix mapping; open the session for `msg.subscriber_id` |
| `PARTICIPANTS_FULL` | Session at participant capacity | Open a new session |
| `INVALID_REQUEST` | Payload format invalid | Fix the WhatsApp payload structure |
| `REMOTE_ERROR` | Meta/WhatsApp rejected the message | Inspect `error_content`; not blindly retryable |
| `SEND_IN_PROGRESS` | Same `client_msg_id` in flight | Back off, re-send same id |
| `OUTBOUND_MSG_OVERFLOW` | Server outbound queue full | Back off, re-send |
| `SERVER_DRAINING` | Node shutting down | Reconnect, re-send |
| `UNKNOWN` | Unrecognized code | Log and alert |

Exceptions (as opposed to result codes): `TransportError` for a lost manager link, `AuthenticationError` for credential problems, `ChannelNotConfiguredError` when WhatsApp is not configured on the server, `MessageError` for an unsupported message type. `RequestTimeoutError` is deliberately **not** a `TransportError` subclass. DDUET-only codes (`SESSION_EXPIRED`, `FORBIDDEN`, `AMBIGUOUS_BA`) are out of scope.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Error Handling, Message errors](https://pypi.org/project/agentduet/1.1.0b13/)

## Agent-Initiated Outreach

For proactive messages the flow reverses: the Qoder agent calls a `type: custom` tool declared in the Template (e.g. `send_whatsapp_message`), the Session pauses at `requires_action`, and the Backend Server's Tool Handler:

1. Opens an AgentDuet session for the business subscriber: `await sm.open_session(new_session_id(), subscriber_id)`.
2. Sends the message with `session.send_message(SendWAMessage(...))` — a fresh `conversation` is not constructed; the server derives it per recipient.
3. Posts `user.custom_tool_result` keyed by the tool-call event ID so the business action runs exactly once.

WhatsApp business-initiated messaging rules (approved templates outside the 24-hour customer service window) are enforced by Meta and surface as `REMOTE_ERROR`; the Tool Handler should map these to actionable tool results.

**Section sources**
- [B3Networks Qoder Integration Architecture.html — Channel Patterns, Tool Integration](file://B3Networks%20Qoder%20Integration%20Architecture.html)
- [Qoder Cloud Agents — Tools (custom client-side tools)](https://docs.qoder.com/cloud-agents/tools)

## Performance and Ordering

- **Inbound dedup**: dedup on `IncomingMessage.id`; delivery is at-least-once and can repeat after reconnects.
- **No per-session ordering guarantee**: notifications arrive concurrently and out of order (connector-wide competing-consumer). Correlate by `(subscriber_id, from_address)`.
- **Serial queue per Qoder Session**: while a Session processes a turn, a new `user.message` returns 409 — the Backend Server queues per Session and sends the next message after `session.status_idle`.
- **Session slot economy**: each new AgentDuet session id holds a concurrency slot until it idles out (~60 s); reuse `msg.session_id` rather than minting a new id per message.
- **Concurrency**: each notification handler runs in its own asyncio task; keep handlers non-blocking and put slow work behind the Forward Client's queue.

**Section sources**
- [AgentDuet SDK 1.1.0b13 README — Failure Modes and Delivery Semantics](https://pypi.org/project/agentduet/1.1.0b13/)
- [B3Networks Qoder Integration Architecture.html — Integration Practices](file://B3Networks%20Qoder%20Integration%20Architecture.html)
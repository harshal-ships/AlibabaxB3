---
kind: error_handling
name: Error Handling in the B3Networks Qoder Integration Architecture Guide
category: error_handling
scope:
    - '**'
source_files:
    - B3Networks Qoder Integration Architecture.html
---

## What this repository contains

The repository is a single standalone HTML document — `B3Networks Qoder Integration Architecture.html` — that describes an integration architecture between AgentDuet and Alibaba Cloud's Qoder Cloud Agents. There is no executable source code in this repo. The error-handling material consists of the architectural specification of HTTP-level errors, retry behavior, session state transitions, and audit records, plus the documented error contract of the `agentduet==1.1.0b13` Python SDK (verified against its PyPI README) that the Backend Server must implement against.

## Error codes and HTTP responses documented

| Signal | Where it appears | Meaning |
|---|---|---|
| `409` | Identity creation (duplicate `external_id`) | Conflict; the identity already exists |
| `409` | New message while a Session is processing | Message order enforcement: a new `user.message` returns 409 until the turn finishes |
| `409` | Disabled Identity (`identity_disabled`) | Execution requests for a disabled Identity are rejected |
| `400` | Budget exceeded | A running execution completes; new executions return 400 once the Session budget limit is reached |
| `429` | Retry policy | Rate-limited response from the Forward API; retried with backoff |
| `5xx` | Retry policy | Server error; retried with backoff |

These are described as protocol-level contract points between the Backend Server and the Qoder Forward API, not as application exception types defined in code.

## Retry and resilience conventions

The guide prescribes a concrete retry strategy for write requests to the Forward API:

- Retriable status codes: `429` and `5xx`.
- Backoff schedule: 1 second, 2 seconds, 4 seconds.
- Maximum attempts: 3 retries.
- Idempotency: a retried write request reuses the same `Idempotency-Key` header.

This is stated under the "Integration Practices" table in the Message Flow section and applies to event submission and other write endpoints.

## Stream recovery convention

SSE stream handling follows a deterministic resume pattern:

1. The Backend Server sends `GET /sessions/{id}/events/stream` with `Last-Event-ID` set to the `id` of the last SSE frame received.
2. Missing events are fetched through the paginated `GET /sessions/{id}/events` list endpoint.
3. Events are processed exactly once per event ID.
4. Subscriptions use `event_deltas[]=agent.message` to receive reply text deltas.

This is the documented idempotency mechanism for stream recovery after disconnect.

## Session-state-driven error routing

Session state transitions drive how the Backend Server interprets terminal conditions via `stop_reason.type` on `session.status_idle`:

- `end_turn` → normal completion; forward the agent reply and wait for the next user message.
- `requires_action` → the agent is paused waiting for client input; the Backend Server must execute the custom tool and post `user.custom_tool_result`, then the session resumes.

A disabled Identity additionally produces `409 identity_disabled` at the API boundary, while accepted executions continue to completion even after disable.

## Audit and observability as the error record

Errors and exceptional outcomes are recorded through the event/audit model rather than thrown exceptions:

- Each event carries `id`, `type`, `session_id`, and `processed_at`; tool call events carry both input and result.
- Sensitive actions gated by `always_ask` produce a `user.tool_confirmation` event recording `allow` or `deny`.
- Token issuance returns `auth_token_id`, `service_account_id`, and `credential_id`; revocation takes a `reason`.
- Outcome evaluation ends in either `satisfied` or `max_iterations_reached`, which the business system receives as an outcome record.
- Administrative operations (member, identity, model, billing, Service Account Key creation/rotation/revocation) are captured in the organization Audit Log.

Usage reconciliation treats `span.model_request_end` increments and `session.usage` snapshots as the authoritative ledger, deduplicated by event ID.

## Conventions and constraints observed

- **HTTP status codes are the primary error signal** between the Backend Server and the Qoder Forward API: `409` for conflicts and disabled identities, `400` for budget exhaustion, `429`/`5xx` for transient failures.
- **Retries are bounded and idempotent**: up to 3 retries with exponential backoff (1→2→4 s), reusing `Idempotency-Key` for writes.
- **Stream recovery is cursor-based**: the last SSE frame `id` is the resume cursor; missing frames are recovered via the event list endpoint.
- **Session termination semantics are explicit**: `stop_reason.type` distinguishes normal completion (`end_turn`) from pending client action (`requires_action`).
- **All operational anomalies are event-audited**: tool confirmations, token lifecycle, memory changes, and administrative operations are persisted as immutable records accessible through the event and admin APIs.
- **No application-level error types exist in this repository**: there is no Go, Python, TypeScript, or other source code defining sentinel errors, panic/recover, or middleware error handlers. The patterns above are architectural requirements described in the HTML guide; the AgentDuet SDK error contract below is the external API the implementation must code against.

## AgentDuet SDK error model (agentduet==1.1.0b13)

Verified against the SDK's PyPI README. Scope: WhatsApp (`WA`) and Telco voice (`TELCO`) only — DDUET / BaChat codes (`SESSION_EXPIRED`, `FORBIDDEN`, `AMBIGUOUS_BA`, `NotSubscribedError`) exist in the SDK but are out of scope for this integration.

### Two error channels: results vs exceptions

- **Operational failures are return values, not exceptions.** Server `success=false` and command timeouts come back as `CommandResult` / `SendMessageResult` — check truthiness (`success`) and read `error_code` / `error_content`. Example: `call.connect()` unanswered returns `error_code == "CALL_UNANSWERED"` while the call stays active.
- **Exceptions** (`AgentDuetError` base) are raised for connection loss, programmer errors, and auth/session problems.

### Exception hierarchy (in-scope subset)

| Exception | Meaning / handling |
|---|---|
| `TransportError` | Session-manager link failed or lost. A lost *voice* connection does NOT raise this — it surfaces as `CallClosedError`. |
| `RequestTimeoutError` | Request got no response in time; link was up. Deliberately **not** a subclass of `TransportError` — catching `TransportError` alone misses timeouts. |
| `AuthenticationError` / `TokenProviderError` | Auth failures; `TokenProviderError` wraps a failing `token_provider` (its exception is `__cause__`). Surfaces at `async with` entry (first connect), `run_forever()` (terminal reconnect path — SDK stops reconnecting; read `sm.fatal_error`), or the failing HTTP call. |
| `MessageError` | Unsupported message type passed to `send_message()` (server-side send failures are falsy `SendMessageResult` instead). |
| `CallClosedError` | Call over or voice link dropped mid-operation — the normal stop signal for audio relay loops. |
| `CallStateError` | Operation in an incompatible call state (e.g. `dial()` on a non-NEW call). |
| `CallInProgressError` | `make_call` to a destination that already has a live call on the session. |
| `CallNotFoundError` | Claim after the 10-second window expired or the call was already taken. |
| `SessionError` family | `SessionAlreadyExistsError`, `SessionNotFoundError`, `SubscriberMismatchError`, `ParticipantsFullError`. |
| `ChannelNotConfiguredError` | Needed channel (e.g. WhatsApp) not configured server-side. |
| `QuotaExceededError` | Connector session cap full; carries `retry_after` hint where the server sent one. |
| `BufferFullError` | Outgoing audio buffer full — apply backpressure on `send_audio()`. |

### MessageErrorCode (send failures)

In-scope codes on a falsy `SendMessageResult`: `QUOTA_EXCEEDED`, `SESSION_BUSY`, `SESSION_NOT_FOUND`, `SESSION_CLOSED`, `SESSION_ALREADY_EXISTS`, `SUBSCRIBER_MISMATCH`, `PARTICIPANTS_FULL`, `CALL_NOT_FOUND`, `INVALID_REQUEST`, `REMOTE_ERROR` (provider, e.g. Meta/WhatsApp, rejected), `SEND_IN_PROGRESS` (same `client_msg_id` still in flight — back off and re-send it), `OUTBOUND_MSG_OVERFLOW` (back off and re-send), `SERVER_DRAINING` (reconnect and re-send), `UNKNOWN` (forward-compatible fallback).

### Delivery semantics the application owns

- **At-least-once inbound**: dedup messages on `IncomingMessage.id`, calls on `IncomingCallNotification.call_id`.
- **No ordering guarantee**: connector-wide competing-consumer delivery; correlate by `(subscriber_id, from_address)`.
- **Idle eviction**: server session idle TTL ~60 s; the SDK transparently re-opens and retries once — do not handle `SESSION_NOT_FOUND` yourself.
- **Reconnects**: full-jitter exponential backoff (first retry ≤1 s, cap 8 s); silently dead link detected ≤20 s; established calls unaffected (independent voice WebSocket).
- **Send retries are application-owned**: reuse a stable `client_msg_id` per logical message; `TransportError` mid-send → retry after reconnect with the same id.
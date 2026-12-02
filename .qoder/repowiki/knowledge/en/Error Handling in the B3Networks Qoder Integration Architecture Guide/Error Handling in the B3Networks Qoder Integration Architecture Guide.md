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

The repository is a single standalone HTML document — `B3Networks Qoder Integration Architecture.html` — that describes an integration architecture between AgentDuet and Alibaba Cloud's Qoder Cloud Agents. There is no executable source code, SDK implementation, middleware, or error-handling library in this repo. The only "error handling" material is the architectural specification of HTTP-level errors, retry behavior, session state transitions, and audit records.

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
- **No application-level error types exist in this repository**: there is no Go, Python, TypeScript, or other source code defining sentinel errors, panic/recover, or middleware error handlers. The patterns above are architectural requirements described in the HTML guide.
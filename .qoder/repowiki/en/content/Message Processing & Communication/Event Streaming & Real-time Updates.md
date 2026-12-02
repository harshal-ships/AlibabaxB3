# Event Streaming & Real-time Updates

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
This document explains the Server-Sent Events (SSE) implementation and real-time update patterns of the Qoder Forward API as consumed by the B3Networks Backend Server. It covers the real event types, message formats, stream subscription, cursor-based reconnection (`Last-Event-ID`), exactly-once event processing, and how voice conversations use a separate Realtime WebSocket path. All event names and endpoints below match the Qoder Cloud Agents Forward API documentation; there are no generic `progress`/`status` channels or `agentId`-based subscriptions in this system.

## Project Structure
The repository contains a single architecture document that describes the system design and integration points relevant to SSE and real-time updates. The analysis below is based on this document's content, cross-checked against the Qoder Cloud Agents API reference.

```mermaid
graph TB
A["B3Networks Qoder Integration Architecture.html"] --> B["Forward SSE Stream<br/>GET /sessions/{id}/events/stream"]
A --> C["Event List Recovery<br/>GET /sessions/{id}/events"]
A --> D["Forward Client<br/>Event handlers · dedup by event ID"]
A --> E["Realtime API (Beta)<br/>WSS voice events"]
```

[No sources needed since this diagram shows conceptual structure]

## Core Components
- Forward SSE Stream: Long-lived HTTP connection (`GET /api/v1/forward/sessions/{session_id}/events/stream`, Identity SAT) pushing session events from Qoder to the Backend Server's Forward Client.
- Event List Endpoint: Paginated `GET /sessions/{id}/events` used to recover frames missed during a disconnect.
- Forward Client event handlers: Parse events, dedup by event `id`, route `agent.message` to channel delivery and `agent.custom_tool_use` to Tool Handlers.
- Connection Manager: Handles lifecycle, reconnection with `Last-Event-ID`, and bounded write retries (1→2→4 s, max 3, same `Idempotency-Key`).
- Realtime WebSocket (voice): Separate WSS path for audio and voice events; not part of the SSE stream.

Key responsibilities:
- Process each event exactly once per event ID.
- Resume streams from the last received frame ID; fill gaps via the event list.
- Route on `stop_reason.type` when the session goes idle.
- Keep voice events on the Realtime connection, text/session events on SSE.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Architecture Overview
The Forward Client opens one SSE stream per active Session. Qoder emits events as the agent loop runs; the Backend Server consumes them and drives reply delivery and tool execution.

```mermaid
sequenceDiagram
participant FC as "Forward Client"
participant GW as "Forward API Gateway"
participant AL as "Agent Loop"
participant TH as "Tool Handlers"
FC->>GW : "GET /sessions/{id}/events/stream (Identity SAT)"
AL-->>GW : "session.status_running"
GW-->>FC : "event: session.status_running"
AL-->>GW : "agent.message deltas"
GW-->>FC : "event: agent.message"
AL-->>GW : "agent.custom_tool_use"
GW-->>FC : "event: agent.custom_tool_use"
FC->>TH : "Execute tool"
TH-->>FC : "Result"
FC->>GW : "POST user.custom_tool_result"
AL-->>GW : "session.status_idle (stop_reason)"
GW-->>FC : "event: session.status_idle"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Detailed Component Analysis

### SSE Event Types and Message Formats
Every event carries `id`, `type`, `session_id`, and `processed_at`. The event types relevant to this integration:

| Event type | Direction | Meaning |
|---|---|---|
| `user.message` | Backend → Qoder | User turn submitted to the Session |
| `agent.message` | Qoder → Backend | Agent reply text (streamable via `event_deltas[]=agent.message`) |
| `session.status_running` | Qoder → Backend | Turn started; session is processing |
| `session.status_idle` | Qoder → Backend | Turn finished; carries `stop_reason.type` (`end_turn` or `requires_action`) |
| `agent.tool_use` / `agent.tool_result` | Qoder → Backend | Built-in sandbox tool activity (`agent_toolset_20260401`) |
| `agent.mcp_tool_use` / `agent.mcp_tool_result` | Qoder → Backend | MCP tool activity (credentials from Vault) |
| `agent.custom_tool_use` | Qoder → Backend | Custom tool call; session pauses with `requires_action` |
| `user.custom_tool_result` | Backend → Qoder | Tool result keyed by the tool-call event ID; resumes the session |
| `user.tool_confirmation` | Backend → Qoder | `allow`/`deny` decision for `always_ask` tools |
| `span.model_request_end` | Qoder → Backend | Per-request usage (`model_usage.credits`) for reconciliation |
| `session.usage` | Qoder → Backend | Session-level usage snapshot (`total_credits`) |

Practical guidance:
- Always validate `event.type` before processing; ignore unknown types (forward compatibility).
- Correlate by `session_id` and event `id`; tool results must reference the originating tool-call event ID.
- Apply idempotent updates: the same event can be redelivered after stream recovery.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Connection Management and Reconnection Strategy
- Lifecycle:
  - Open `GET /sessions/{id}/events/stream` with the Identity SAT for that Session's user.
  - Track the `id` of the last SSE frame received as the resume cursor.
- Reconnection (deterministic resume pattern):
  1. Reconnect with `Last-Event-ID` set to the last received frame `id`.
  2. Fetch any missing events through the paginated `GET /sessions/{id}/events` list endpoint.
  3. Process events exactly once per event ID (dedup).
- Write retries (event submission): retry `429`/`5xx` with 1→2→4 s backoff, max 3 attempts, reusing the same `Idempotency-Key` header.
- Resource cleanup: close streams when a Session is archived or no longer watched.

```mermaid
flowchart TD
Start(["Stream open"]) --> Listen["Receive events, track last id"]
Listen --> Error{"Disconnect?"}
Error --> |No| Listen
Error --> |Yes| Resume["Reconnect with Last-Event-ID"]
Resume --> Gaps{"Missing frames?"}
Gaps --> |Yes| Fetch["GET /sessions/{id}/events (paginated)"]
Fetch --> Dedup["Dedup by event id, process once"]
Gaps --> |No| Dedup
Dedup --> Listen
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Event Subscription Mechanisms
- Scope: streams are per Session (`session_id`), not per agent or task.
- Deltas: subscribe to reply text deltas with `event_deltas[]=agent.message` to receive incremental `agent.message` content.
- Filtering: route by `event.type` in the Forward Client; only `agent.message` and `agent.custom_tool_use` drive channel-visible behavior, while usage events feed the audit ledger.
- Ordering: a new `user.message` while the session is processing returns 409 — submit the next turn only after `session.status_idle`.

```mermaid
classDiagram
class ForwardClient {
+open_stream(session_id)
+resume(last_event_id)
+recover_gaps(session_id)
+submit_event(session_id, event)
}
class EventRouter {
+on_agent_message(event)
+on_custom_tool_use(event)
+on_status_idle(event)
+on_usage(event)
}
ForwardClient --> EventRouter : "dispatches deduped events"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Integration with Qoder Cloud Agents
- State synchronization:
  - `session.status_running` → turn in progress; `session.status_idle` + `stop_reason.type == end_turn` → deliver the reply and await the next user message.
  - `stop_reason.type == requires_action` → `stop_reason.event_ids` lists pending custom tool calls; execute them and post `user.custom_tool_result` to resume.
- Usage tracking:
  - Accumulate `span.model_request_end.model_usage.credits` (dedup by event ID) and compare with `session.usage.total_credits` and hourly admin aggregates.
- Voice:
  - Realtime conversations (Beta) carry audio and voice events over WSS (`audio.append`, `audio.delta`, transcripts, work events) — they do not appear on the SSE stream.

```mermaid
sequenceDiagram
participant FC as "Forward Client"
participant GW as "Forward API"
participant SDKA as "AgentDuet SDK Adapter"
FC->>GW : "POST user.message"
GW-->>FC : "SSE: agent.message"
FC->>SDKA : "Reply payload"
SDKA->>SDKA : "send_message(SendWAMessage(...))"
GW-->>FC : "SSE: session.status_idle (end_turn)"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Practical Examples

#### Event Handlers
- `agent.message` handler: assemble reply text (or consume deltas) and deliver through the AgentDuet SDK Adapter.
- `agent.custom_tool_use` handler: execute the Tool Handler, then post `user.custom_tool_result` keyed by the tool-call event ID.
- `session.status_idle` handler: branch on `stop_reason.type`; log the turn outcome.
- Usage handlers: append credit increments to the B3-side ledger keyed by `external_id`, `identity_id`, `session_id`.

Implementation tips:
- Validate event schema before updating state; dedup by event `id` before any side effect.
- Keep handlers non-blocking; offload business API calls to the Tool Handlers.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

#### Connection Setup
- Initialize the SSE client with the Forward API base URL (`https://api.qoder.com`), the `session_id`, and the Identity SAT.
- Attach error/close handlers that trigger the `Last-Event-ID` resume pattern.
- Persist the last processed event ID per Session so recovery survives process restarts.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

#### Error Handling
- Network errors: reconnect with `Last-Event-ID`; recover gaps via the event list.
- `409` on submit: the session is still processing — wait for `session.status_idle` before retrying the turn.
- `429`/`5xx` on writes: bounded backoff retries with the same `Idempotency-Key`.
- Invalid events: log and skip malformed frames; continue processing subsequent ones.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Dependency Analysis
- Forward Client depends on:
  - The Forward SSE stream and event list endpoint for reliable, recoverable event delivery.
  - Token Manager for Identity SATs on every stream/submit request.
  - Event routing to the AgentDuet SDK Adapter (replies) and Tool Handlers (custom tools).
- Qoder Cloud Agents provide:
  - The agent loop that emits events, and the event/audit store that makes recovery and reconciliation possible.

```mermaid
graph LR
FC["Forward Client"] --> SSE["SSE Stream + Event List"]
FC --> TM["Token Manager (Identity SAT)"]
FC --> SDKA["AgentDuet SDK Adapter"]
FC --> TH["Tool Handlers"]
SSE --> CA["Qoder Cloud Agents"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Performance Considerations
- Consume `agent.message` deltas for low-latency reply streaming; batch channel sends where the channel allows.
- Dedup by event ID before side effects to keep recovery cheap and safe.
- Watch only active Sessions; close streams for archived ones.
- Monitor stream lag (last event timestamp) and reconnect counts per Session.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Frequent disconnects: check network stability; verify the resume cursor is persisted and `Last-Event-ID` is sent on reconnect.
- Missing events: recover via the paginated event list; verify dedup keys on event `id`.
- Session stuck in `requires_action`: a pending `agent.custom_tool_use` was never answered — execute the tool and post `user.custom_tool_result` for each ID in `stop_reason.event_ids`.
- Duplicate replies: side effects ran before dedup; always dedup by event ID first.
- Voice events missing from SSE: expected — Realtime voice events arrive on the WSS connection, not SSE.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Conclusion
The Forward API's SSE stream gives the Backend Server a recoverable, exactly-once event feed per Session: cursor-based resume with `Last-Event-ID`, gap recovery via the event list, and explicit idle/`stop_reason` semantics for turn completion and tool pauses. Combined with bounded idempotent write retries and a separate Realtime WebSocket for voice, this provides reliable real-time updates within the integration's WhatsApp + Telco scope.

[No sources needed since this section summarizes without analyzing specific files]
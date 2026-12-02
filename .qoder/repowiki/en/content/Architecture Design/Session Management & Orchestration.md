# Session Management & Orchestration

<cite>
**Referenced Files in This Document**
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [test_turn_service.py](file://b3-qoder-backend/tests/unit/test_turn_service.py)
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
This document explains the session management and conversation orchestration system centered on TurnService. TurnService is the central orchestrator for inbound text turns: it resolves identity and session state, manages template lifecycle, submits user messages to the Forward service, consumes agent events over SSE, handles requires_action tool use, persists conversation context, and returns the final agent reply. It also coordinates with business tools, outbox persistence, deduplication, cursor tracking, and timeout handling.

The system supports:
- Conversation context preservation across multiple interactions via active session mapping and silence-window rollover.
- Template management for AI prompts through a cached template ID and safe bootstrap.
- Coordination between AdminClient, ForwardClient, SseConsumer, CustomToolExecutor, and database repositories.
- A robust session state machine with idle/end_turn completion, timeout enforcement, resource cleanup, and concurrent-safe event processing.

## Project Structure
The relevant codebase is organized into layered modules:
- forward: client, SSE consumer, event types, and turn orchestration.
- store: SQLAlchemy models and repository implementations for dedup, cursors, mappings, and outbox.
- tools: custom tool execution and business API integration.
- app: composition root wiring services together.
- config: typed settings controlling timeouts, windows, and feature toggles.

```mermaid
graph TB
subgraph "Forward Layer"
TC["TurnService"]
FC["ForwardClient"]
SC["SseConsumer"]
EV["Event Types"]
end
subgraph "Persistence Layer"
MR["MappingRepo"]
DR["DedupRepo"]
CR["CursorRepo"]
OR["OutboxRepo"]
MD["Models"]
end
subgraph "Tools Layer"
CE["CustomToolExecutor"]
BC["BusinessClient"]
end
subgraph "App Composition"
APP["FastAPI App"]
CFG["Settings"]
end
APP --> TC
TC --> FC
TC --> SC
TC --> MR
TC --> DR
TC --> CR
TC --> OR
SC --> FC
SC --> DR
SC --> CR
CE --> OR
CE --> FC
CE --> BC
MD --> MR
MD --> DR
MD --> CR
MD --> OR
APP --> CFG
```

**Diagram sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)

**Section sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [config.py:8-77](file://b3-qoder-backend/src/b3_backend/config.py#L8-L77)

## Core Components
- TurnService: Orchestrates one inbound message turn; resolves identity/session, submits user.message, consumes SSE until idle/end_turn, handles requires_action, and returns collected agent text.
- ForwardClient: HTTP/SSE client to Qoder Forward API with retries, auth refresh, error classification, and streaming.
- SseConsumer: Per-session SSE consumer with crash-safe replay, dedup leases, cursor advancement, and bounded reconnect backoff.
- MappingRepo: Persists identity-to-forward mapping and active session per conversation; supports rollover (archive old + insert new).
- DedupRepo: Exactly-once guard with processing leases, stale lease recovery, and startup reset.
- CursorRepo: Monotonic per-session cursor with CAS advance to prevent rewind under races.
- OutboxRepo: Durable tool result storage ensuring idempotent posting of user.custom_tool_result.
- CustomToolExecutor: Implements custom tool execution with claim-complete-post pattern and caller-scoped authorization.
- BusinessClient: Internal business API client enforcing caller scoping and permission checks.

Key responsibilities:
- Session lifecycle: creation, reuse within silence window, rollover after expiry.
- Message routing: submit user.message, collect agent.message content blocks, handle requires_action.
- State persistence: mapping, cursors, dedup, outbox.
- Concurrency safety: per-conversation serialization at caller level, per-event dedup, monotonic cursor.

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

## Architecture Overview
TurnService composes the following flow:
1. Resolve identity and active session using MappingRepo and Settings.session_silence_window_seconds.
2. Bootstrap template if needed via AdminClient.ensure_template.
3. Create or reuse Forward session; persist mapping.
4. Submit user.message with idempotency key.
5. Start SseConsumer to consume events; RequiresActionHandler processes agent.tool_use/custom_tool_use.
6. Collect agent.message text blocks until session.status_idle with stop_reason_type=end_turn.
7. Handle timeouts and graceful cleanup.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant TS as "TurnService"
participant MR as "MappingRepo"
participant AC as "AdminClient"
participant FC as "ForwardClient"
participant SC as "SseConsumer"
participant RA as "RequiresActionHandler"
participant CE as "CustomToolExecutor"
participant DB as "Database Repos"
Caller->>TS : run_turn(external_id, conversation, text, message_id)
TS->>MR : get_active_session(conversation)
alt Active session within silence window
TS->>MR : touch_session(session_id)
else Expired or missing
TS->>AC : ensure_template(...)
TS->>FC : create_session(identity_id, template_id, idempotency_key)
TS->>MR : save_session(new_id, identity_id, conversation)
end
TS->>FC : submit_event(USER_MESSAGE, content_blocks, idempotency_key)
TS->>SC : run(identity_id, session_id, handler)
SC->>FC : stream(last_event_id)
loop Events
FC-->>SC : agent.message / session.status_running / requires_action
SC->>RA : process(event)
alt requires_action with custom tool
RA->>CE : execute(event)
CE->>DB : claim(tool_event_id)
CE->>FC : submit_event(user.custom_tool_result)
CE->>DB : complete(tool_event_id, result)
end
SC->>DB : mark_done(event.id), advance(cursor)
end
SC-->>TS : collector.done when idle/end_turn
TS-->>Caller : return collected agent.text
```

**Diagram sources**
- [turn.py:99-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L99-L187)
- [client.py:143-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L271)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [executor.py:60-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L110)
- [repos.py:151-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L291)

## Detailed Component Analysis

### TurnService: Central Orchestrator
Responsibilities:
- Identity resolution and session selection with silence-window rollover.
- Template caching and bootstrap via AdminClient.
- Event submission and SSE consumption coordination.
- Timeout enforcement and graceful resource cleanup.
- Integration of custom tools via CustomToolExecutor and RequiresActionHandler.

Key behaviors:
- _resolve: ensures identity, checks active session, creates new session if needed, and performs rollover by archiving old session.
- _template: lazy initialization of template ID with lock to avoid race conditions.
- run_turn: serializes per-conversation turns, uses idempotency keys, collects agent replies, and handles requires_action.

```mermaid
classDiagram
class TurnService {
-_admin
-_forward
-_mapping
-_dedup
-_cursors
-_settings
-_business
-_outbox
-_retry_delays
-_template_id
-_template_lock
+run_turn(external_id, conversation, text, message_id, outreach) str
-_template() str
-_resolve(external_id, conversation) tuple
}
class _ReplyCollector {
-_parts : list[str]
+done : Event
+observe(event) void
+text() str
}
TurnService --> _ReplyCollector : "collects agent messages"
```

**Diagram sources**
- [turn.py:38-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L38-L187)

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

### ForwardClient: REST + SSE Client
Responsibilities:
- Manage authentication tokens and refresh on 401.
- Retry transient errors (429/5xx) with exponential backoff.
- Classify errors (SessionBusyError, IdentityDisabledError, BudgetExceededError).
- Provide methods for session creation, file upload, realtime conversations, event submission, history listing, and SSE streaming.

Important contracts:
- POST /sessions/{id}/events returns data[].id used as Last-Event-ID.
- GET /sessions/{id}/events/stream with Last-Event-ID for gap-fill.
- 409 while processing indicates session busy; caller must queue and retry after status_idle.

```mermaid
flowchart TD
Start([Request]) --> Auth["Get token for identity_id"]
Auth --> Call["HTTP request with headers"]
Call --> Status{"Status Code"}
Status --> |401| Refresh["Invalidate SAT and retry once"]
Status --> |429/5xx| Retry["Backoff and retry up to N times"]
Status --> |200/201| Success["Return response"]
Status --> |409| Classify409{"Code == identity_disabled?"}
Classify409 --> |Yes| ThrowID["Raise IdentityDisabledError"]
Classify409 --> |No| ThrowBusy["Raise SessionBusyError"]
Status --> |400 budget| ThrowBudget["Raise BudgetExceededError"]
Refresh --> Call
Retry --> Call
```

**Diagram sources**
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)

**Section sources**
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)

### SseConsumer: Crash-Safe Event Processing
Responsibilities:
- Maintain per-session cursor and reconnect with Last-Event-ID.
- Claim event leases via DedupRepo, process events, mark done, and advance cursor with CAS.
- Handle 401 by refreshing auth and reconnecting.
- Bounded backoff on transport/handler failures.

Ordering invariant:
1. DedupRepo.claim(event.id) -> status='processing'
2. Handler executes (outbox/reply send/ledger append)
3. DedupRepo.mark_done(event.id)
4. CursorRepo.advance(session_id, event.id, expected=cursor)

```mermaid
flowchart TD
Start([Run]) --> GetCursor["Load last cursor"]
GetCursor --> GapFill["list_events(after_id=cursor)"]
GapFill --> Stream["stream(last_event_id=cursor)"]
Stream --> Parse["Parse SSE frame to Event"]
Parse --> Claim["DedupRepo.claim(kind,key)"]
Claim --> |False| Skip["Skip (done or in-flight)"]
Claim --> |True| Handle["handler(event)"]
Handle --> Done["DedupRepo.mark_done(key)"]
Done --> Advance["CursorRepo.advance(session_id,event_id,expected)"]
Advance --> UpdateCursor["Update cursor"]
UpdateCursor --> Next["Next event"]
Skip --> Next
Next --> StopCheck{"Stopped?"}
StopCheck --> |Yes| End([Exit])
StopCheck --> |No| Stream
```

**Diagram sources**
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)

**Section sources**
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)

### Repository Layer: Persistence and Concurrency Guards
- MappingRepo: Manages identities and sessions; partial unique index ensures only one active session per conversation; rollover archives old and inserts new atomically.
- DedupRepo: Exactly-once processing with leases; supports stale lease recovery and startup reset.
- CursorRepo: Monotonic cursor with CAS to prevent rewind under races.
- OutboxRepo: Tool result durability; claim before action, complete before post; enables safe replay.

```mermaid
erDiagram
IDENTITIES {
string external_id PK
string identity_id UK
boolean enabled
datetime created_at
datetime updated_at
}
SESSIONS {
string session_id PK
string identity_id FK
string conversation
boolean archived
datetime last_turn_at
datetime created_at
}
DEDUP {
string kind PK
string key PK
string status
datetime seen_at
datetime updated_at
}
SSE_CURSORS {
string session_id PK
string last_event_id
datetime updated_at
}
TOOL_OUTBOX {
string tool_event_id PK
string session_id
string tool_name
string status
json result
datetime created_at
datetime updated_at
}
USAGE_LEDGER {
string event_id PK
string identity_id
string session_id
decimal credits
datetime recorded_at
datetime created_at
}
SESSION_USAGE {
string session_id PK
decimal total_credits
datetime snapshot_at
datetime updated_at
}
ISSUED_TOKENS {
string auth_token_id PK
string identity_id
datetime issued_at
datetime expires_at
datetime revoked_at
}
IDENTITIES ||--o{ SESSIONS : "owns"
```

**Diagram sources**
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

**Section sources**
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [models.py:26-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L26-L137)

### CustomToolExecutor: Business Logic Integration
Responsibilities:
- Implement custom_executor hook for RequiresActionHandler.
- Enforce exactly-once business actions via OutboxRepo claim-complete-post pattern.
- Support built-in tools: lookup_order, search_kb, send_whatsapp_message.
- Scope calls to caller’s external_id and conversation; reject unauthorized access.

Integration points:
- Uses BusinessClient for order lookup and knowledge base search.
- Uses ForwardClient to post user.custom_tool_result with stable idempotency key.
- Supports outbound WhatsApp messaging via Outreach callback bound to the caller’s session.

```mermaid
sequenceDiagram
participant SC as "SseConsumer"
participant RA as "RequiresActionHandler"
participant CE as "CustomToolExecutor"
participant OR as "OutboxRepo"
participant BC as "BusinessClient"
participant FC as "ForwardClient"
SC->>RA : process(agent.custom_tool_use)
RA->>CE : __call__(event)
CE->>OR : claim(tool_event_id, session_id, tool_name)
alt Result already done
OR-->>CE : row.result
else First execution
CE->>BC : lookup_order/search_kb/send_whatsapp_message
BC-->>CE : result or error
CE->>OR : complete(tool_event_id, result)
end
CE->>FC : submit_event(user.custom_tool_result, idempotency_key)
```

**Diagram sources**
- [executor.py:60-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L110)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

**Section sources**
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

### Session State Machine and Timeout Handling
State transitions:
- New conversation: create identity, template, session; persist mapping.
- Active session within silence window: reuse session; update last_turn_at.
- Expired session: archive old session; create new session; persist mapping.
- Turn processing: submit user.message; consume SSE until session.status_idle with stop_reason_type=end_turn.
- Timeout: raise ForwardError after forward_turn_timeout_seconds; clean up consumer task.

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Resolving : "run_turn()"
Resolving --> CreatingSession : "no active session or expired"
Resolving --> ReusingSession : "active within silence window"
CreatingSession --> Submitting : "POST /sessions/{id}/events"
ReusingSession --> Submitting
Submitting --> Streaming : "start SSE consumer"
Streaming --> Completing : "session.status_idle + end_turn"
Streaming --> Timeout : "timeout exceeded"
Completing --> Idle : "return collected text"
Timeout --> Idle : "raise ForwardError"
```

**Diagram sources**
- [turn.py:99-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L99-L187)
- [config.py:48-50](file://b3-qoder-backend/src/b3_backend/config.py#L48-L50)

**Section sources**
- [turn.py:99-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L99-L187)
- [config.py:48-50](file://b3-qoder-backend/src/b3_backend/config.py#L48-L50)

### Template Management
- Template ID is lazily bootstrapped via AdminClient.ensure_template using Settings.qoder_environment_id, qoder_model, and qoder_template_name.
- Thread-safe caching with asyncio.Lock to avoid duplicate bootstrap.
- Raises ForwardError if required environment/model settings are missing.

**Section sources**
- [turn.py:85-97](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L85-L97)
- [config.py:23-29](file://b3-qoder-backend/src/b3_backend/config.py#L23-L29)

### Concurrent Conversation Management
- Caller serializes turns per conversation; Forward returns 409 while processing; TurnService relies on idempotency keys and per-event dedup.
- SseConsumer maintains one consumer task per active session; crash-safe replay prevents duplicates.
- DedupRepo leasing ensures exactly-once processing even under restarts.
- CursorRepo CAS ensures monotonic progress without rewinding.

**Section sources**
- [turn.py:119-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L119-L187)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [repos.py:32-148](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L148)

## Dependency Analysis
High-level dependencies:
- TurnService depends on AdminClient, ForwardClient, MappingRepo, DedupRepo, CursorRepo, Settings, optional BusinessClient and OutboxRepo.
- ForwardClient depends on httpx and token provider; integrates with SSE streaming.
- SseConsumer depends on ForwardClient, DedupRepo, CursorRepo.
- CustomToolExecutor depends on OutboxRepo, ForwardClient, BusinessClient, and ToolContext.
- App wires all components and manages lifecycle.

```mermaid
graph LR
APP["app.py"] --> TURN["turn.py"]
TURN --> ADMIN["admin.client.AdminClient"]
TURN --> FORWARD["forward.client.ForwardClient"]
TURN --> MAPPING["store.repos.MappingRepo"]
TURN --> DEDUP["store.repos.DedupRepo"]
TURN --> CURSOR["store.repos.CursorRepo"]
TURN --> SETTINGS["config.Settings"]
TURN -.optional.-> BUSINESS["tools.business.BusinessClient"]
TURN -.optional.-> OUTBOX["store.repos.OutboxRepo"]
FORWARD --> SSE["httpx-sse"]
TURN --> SSE_CONSUMER["forward.sse.SseConsumer"]
SSE_CONSUMER --> FORWARD
SSE_CONSUMER --> DEDUP
SSE_CONSUMER --> CURSOR
TURN --> REQUIRES["forward.handlers.RequiresActionHandler"]
REQUIRES --> EXECUTOR["tools.executor.CustomToolExecutor"]
EXECUTOR --> OUTBOX
EXECUTOR --> FORWARD
EXECUTOR --> BUSINESS
```

**Diagram sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

## Performance Considerations
- Idempotency keys reduce redundant work on retries and network blips.
- SSE gap-fill minimizes reprocessing by leveraging Last-Event-ID and list_events.
- Dedup leasing avoids repeated business actions; stale lease recovery accelerates recovery.
- Cursor CAS prevents unnecessary rewinds and ensures monotonic progress.
- Template caching reduces admin API calls during bootstrap.
- Timeouts prevent long-running turns from blocking resources.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Turn timeout: occurs when agent does not emit session.status_idle with end_turn; check Forward logs and adjust forward_turn_timeout_seconds if necessary.
- Session busy: Forward returns 409 while processing; ensure caller serializes turns per conversation and retries after idle.
- Identity disabled: terminal error; surface to caller and do not retry.
- Budget exceeded: increase session budget via Forward API or adjust billing configuration.
- SSE 401: auth token expired; client refreshes SAT automatically; verify token provider and secret rotation.
- Stale leases: app startup clears processing leases; monitor DedupRepo.reset_processing count at startup.
- Cursor mismatch: CAS failure leads to adopting stored cursor; ensure monotonic event IDs and no manual rewinds.

Operational tips:
- Monitor ForwardClient error classifications and log codes.
- Inspect OutboxRepo rows for pending/done states to diagnose tool execution issues.
- Validate Settings values for session_silence_window_seconds and forward_turn_timeout_seconds.

**Section sources**
- [client.py:33-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L50)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)
- [sse.py:89-94](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L89-L94)
- [repos.py:102-106](file://b3-qoder-backend/src/b3_backend/store/repos.py#L102-L106)
- [config.py:48-50](file://b3-qoder-backend/src/b3_backend/config.py#L48-L50)

## Conclusion
TurnService serves as the central orchestrator for conversation flows, managing session lifecycle, message routing, and state persistence. It coordinates with ForwardClient for REST/SSE communication, SseConsumer for crash-safe event processing, and CustomToolExecutor for integrating business logic. The system enforces strong consistency through dedup leasing, monotonic cursors, and atomic session rollovers, while providing robust timeout handling and resource cleanup. This architecture supports scalable, reliable, and secure multi-turn conversations with clear extension points for custom tools and business integrations.

[No sources needed since this section summarizes without analyzing specific files]
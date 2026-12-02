# Turn Service

<cite>
**Referenced Files in This Document**
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [sse.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [handlers.py](file://b3-qoder-backend/src/b3_backend/forward/handlers.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [adapter.py](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py)
- [recorder.py](file://b3-qoder-backend/src/b3_backend/usage/recorder.py)
- [metrics.py](file://b3-qoder-backend/src/b3_backend/obs/metrics.py)
- [test_turn_service.py](file://b3-qoder-backend/tests/unit/test_turn_service.py)
</cite>

## Update Summary
**Changes Made**
- Added TurnTimeoutError exception class for improved timeout handling
- Integrated UsageRecorder into the turn processing pipeline for usage event tracking
- Enhanced metrics collection with dedicated success/timeout/error outcome tracking
- Updated timeout handling to properly categorize and count timeout scenarios
- Added comprehensive usage recording for model credits and session snapshots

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
The Turn Service is the core orchestrator for complete conversation turns between WhatsApp users and AI conversations powered by the Qoder Forward platform. For every inbound user message, it resolves identity and session state, submits a user message event, consumes real-time agent events over Server-Sent Events (SSE), handles tool-use requirements, collects the final agent reply, and enforces timeouts. It coordinates with administrative clients, the Forward API client, persistence repositories, optional business tools, and usage recording to deliver reliable, idempotent, and crash-safe conversation flows with comprehensive observability.

Key responsibilities include:
- Conversation lifecycle management: identity resolution, template bootstrap, session creation, reuse, and rollover after silence windows.
- Message routing logic: submitting user messages and forwarding tool results back into the same session.
- Real-time event consumption: durable SSE consumption with deduplication, cursor advancement, and recovery on transport or handler failures.
- Enhanced timeout handling: bounded turn completion time with explicit TurnTimeoutError exception signaling and metrics tracking.
- Usage recording integration: automatic tracking of model credits and session usage snapshots during conversation processing.
- Session state management: mapping external identifiers to internal identities and active sessions, including archival and touch semantics.
- Coordination across services: admin client, Forward client, business client, outbox, custom tool execution, and usage recording.
- Concurrent conversation handling: per-conversation serialization while allowing parallel processing across different conversations.
- Comprehensive metrics collection: detailed tracking of turn outcomes (success/timeout/error) and latency measurements.

## Project Structure
The Turn Service lives under the forward module alongside its supporting components:
- `forward/turn.py`: TurnService implementation with TurnTimeoutError exception and usage recording integration.
- `forward/client.py`: HTTP/SSE client for the Qoder Forward API.
- `forward/events.py`: Event type constants and shared Event data model.
- `forward/sse.py`: Crash-safe SSE consumer with dedup and cursor management.
- `forward/handlers.py`: Requires-action handler for tool confirmations and custom tools.
- `store/repos.py`: Persistence repositories for deduplication, cursors, identity/session mapping, and tool outbox.
- `tools/executor.py`: Custom tool executor implementing M3 tool workflows.
- `telecom/adapter.py`: Telecom adapter that serializes per-conversation turns and injects outreach callbacks.
- `usage/recorder.py`: UsageRecorder for tracking model credits and session usage snapshots.
- `obs/metrics.py`: Prometheus metrics for turn outcomes and latency tracking.
- `tests/unit/test_turn_service.py`: End-to-end tests validating identity/session setup, silence window behavior, timeout handling, custom tool flows, and usage recording.

```mermaid
graph TB
subgraph "Forward Layer"
TURN["TurnService<br/>turn.py"]
CLIENT["ForwardClient<br/>client.py"]
EVENTS["Event Types<br/>events.py"]
SSE["SseConsumer<br/>sse.py"]
HANDLER["RequiresActionHandler<br/>handlers.py"]
end
subgraph "Persistence Layer"
DEDUP["DedupRepo<br/>repos.py"]
CURSOR["CursorRepo<br/>repos.py"]
MAPPING["MappingRepo<br/>repos.py"]
OUTBOX["OutboxRepo<br/>repos.py"]
LEDGER["LedgerRepo<br/>repos.py"]
end
subgraph "Tools & Business"
EXECUTOR["CustomToolExecutor<br/>executor.py"]
BUSINESS["BusinessClient<br/>executor.py"]
end
subgraph "Usage & Metrics"
RECORDER["UsageRecorder<br/>recorder.py"]
METRICS["Prometheus Metrics<br/>metrics.py"]
end
subgraph "Telecom Integration"
ADAPTER["Telecom Adapter<br/>adapter.py"]
end
ADAPTER --> TURN
TURN --> CLIENT
TURN --> SSE
TURN --> HANDLER
TURN --> MAPPING
TURN --> RECORDER
TURN --> METRICS
SSE --> DEDUP
SSE --> CURSOR
HANDLER --> CLIENT
HANDLER --> EXECUTOR
EXECUTOR --> OUTBOX
EXECUTOR --> BUSINESS
RECORDER --> LEDGER
EVENTS --- TURN
```

**Diagram sources**
- [turn.py:68-234](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L68-L234)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [adapter.py:61-93](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L61-L93)
- [recorder.py:37-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L37-L59)
- [metrics.py:23-33](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L23-L33)

**Section sources**
- [turn.py:1-234](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L234)
- [client.py:1-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L271)
- [events.py:1-29](file://b3-qoder-backend/src/b3_backend/forward/events.py#L1-L29)
- [sse.py:1-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L129)
- [handlers.py:1-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L92)
- [repos.py:1-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L1-L291)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [adapter.py:61-93](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L61-L93)
- [recorder.py:1-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L1-L59)
- [metrics.py:1-50](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L1-L50)

## Core Components
- **TurnService**: Orchestrates one inbound text to one Forward turn, returning the collected agent reply. It manages identity/session resolution, template caching, event submission, SSE consumption, requires-action handling, timeout enforcement, and usage recording. Now includes TurnTimeoutError exception for precise timeout signaling.
- **TurnTimeoutError**: Specialized exception class extending ForwardError that signals when a turn exceeds the configured timeout threshold, enabling proper error categorization and metrics tracking.
- **_ReplyCollector**: Accumulates agent.message text blocks and signals completion when session.status_idle with stop_reason end_turn arrives.
- **UsageRecorder**: Integrates into the SSE handler chain to track model credits from span.model_request_end events and session usage snapshots from session.usage events, persisting them to the ledger repository.
- **ForwardClient**: HTTP/SSE client wrapping Qoder Forward endpoints, providing retry, auth refresh, error classification, event submission, history retrieval, and streaming.
- **SseConsumer**: Per-session SSE consumer with crash-safe ordering: claim -> handle -> mark_done -> CAS cursor advance; supports gap-fill, 401 refresh, reconnect backoff, and graceful stop.
- **RequiresActionHandler**: Composes into the SSE handler chain to track tool_use events and resolve requires_action idle events via deciders or custom executors.
- **CustomToolExecutor**: Implements M3 custom tool workflow: claim -> business action -> durable result -> post user.custom_tool_result; supports lookup_order, search_kb, send_whatsapp_message.
- **Repositories**: DedupRepo (exactly-once leases), CursorRepo (monotonic cursor), MappingRepo (identity/session mapping with rollover), OutboxRepo (tool outbox), LedgerRepo (usage accounting).
- **Telecom Adapter**: Binds per-conversation locks to serialize turns within a conversation while allowing concurrent processing across conversations; injects outreach callback scoped to caller.

**Section sources**
- [turn.py:43-234](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L43-L234)
- [client.py:33-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L271)
- [sse.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [adapter.py:61-93](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L61-L93)
- [recorder.py:37-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L37-L59)

## Architecture Overview
The Turn Service integrates multiple layers to manage conversation turns end-to-end with comprehensive usage tracking and metrics collection:

```mermaid
sequenceDiagram
participant WA as "WhatsApp Adapter"
participant TS as "TurnService"
participant ADM as "AdminClient"
participant MAP as "MappingRepo"
participant FWD as "ForwardClient"
participant SSE as "SseConsumer"
participant HND as "RequiresActionHandler"
participant EXE as "CustomToolExecutor"
participant BUS as "BusinessClient"
participant OXB as "OutboxRepo"
participant USR as "UsageRecorder"
participant MET as "Metrics"
WA->>TS : run_turn(external_id, conversation, text, message_id)
TS->>ADM : ensure_identity(external_id)
TS->>MAP : get_active_session(conversation)
alt Active session within silence window
TS->>MAP : touch_session(session_id)
else Silence window expired or no session
TS->>ADM : ensure_template(...)
TS->>FWD : create_session(identity_id, template_id)
TS->>MAP : save_session or rollover_session(...)
end
TS->>FWD : submit_event(USER_MESSAGE, content_blocks, idempotency_key)
TS->>SSE : run(identity_id, session_id, handler)
SSE->>HND : process(event)
alt Tool use detected
HND->>EXE : execute(tool_use)
EXE->>OXB : claim(tool_event_id)
EXE->>BUS : business action
EXE->>OXB : complete(result)
EXE->>FWD : submit_event(USER_CUSTOM_TOOL_RESULT)
end
SSE->>USR : observe(event, identity_id)
USR->>MET : record usage metrics
SSE-->>TS : collector.done(end_turn)
TS->>MET : increment success metrics
TS-->>WA : return collected agent.text
Note over TS,MET : On timeout : raise TurnTimeoutError, increment timeout metrics
```

**Diagram sources**
- [turn.py:130-234](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L130-L234)
- [client.py:143-241](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L241)
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [handlers.py:62-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L62-L92)
- [executor.py:60-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L110)
- [repos.py:151-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L151-L291)
- [recorder.py:43-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L43-L59)
- [metrics.py:23-33](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L23-L33)

## Detailed Component Analysis

### TurnService Lifecycle and Enhanced Timeout Handling
TurnService.run_turn performs:
- Identity and session resolution: ensures identity exists, checks active session, applies silence window rollover if needed, caches template ID.
- Event submission: posts user.message with content blocks using an idempotency key derived from message_id.
- Event consumption: constructs a reply collector, optionally wires custom tool executor, composes RequiresActionHandler, starts SseConsumer task.
- **Enhanced timeout handling**: waits for collector.done with a configured timeout; raises specific TurnTimeoutError exception instead of generic TimeoutError, enabling proper error categorization.
- **Usage recording integration**: observes all events through UsageRecorder to track model credits and session usage snapshots.
- **Comprehensive metrics collection**: tracks success/timeout/error outcomes and measures turn duration latency.
- Graceful shutdown: stops consumer, waits briefly for task completion, cancels if necessary.

```mermaid
flowchart TD
Start(["run_turn Entry"]) --> Resolve["Resolve identity + session<br/>_resolve()"]
Resolve --> Submit["Submit user.message<br/>ForwardClient.submit_event()"]
Submit --> BuildHandlers["Build ReplyCollector,<br/>CustomToolExecutor, RequiresActionHandler"]
BuildHandlers --> Consume["Start SseConsumer.run()"]
Consume --> WaitDone{"collector.done within timeout?"}
WaitDone --> |Yes| RecordUsage["Record usage metrics<br/>TURNS.success.inc()"]
RecordUsage --> MeasureLatency["Measure turn latency<br/>TURN_LATENCY.observe()"]
MeasureLatency --> ReturnText["Return collected agent.text"]
WaitDone --> |No| RaiseTimeout["Raise TurnTimeoutError<br/>TURNS.timeout.inc()"]
ReturnText --> StopConsumer["consumer.stop() + graceful task cleanup"]
RaiseTimeout --> StopConsumer
StopConsumer --> End(["Exit"])
```

**Diagram sources**
- [turn.py:130-234](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L130-L234)

**Section sources**
- [turn.py:130-234](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L130-L234)

### Usage Recording Integration
The TurnService now integrates UsageRecorder into the event processing pipeline:
- **Event observation**: Every event processed by the SSE consumer is passed through UsageRecorder.observe() method.
- **Model credit tracking**: Records span.model_request_end events to track incremental model usage credits.
- **Session usage snapshots**: Captures session.usage events to maintain cumulative usage snapshots per session.
- **Ledger persistence**: Persists usage data to LedgerRepo with proper timestamp handling and decimal precision.
- **Graceful degradation**: Usage recording is optional and doesn't affect core turn processing if not configured.

```mermaid
flowchart TD
Event["SSE Event"] --> CheckType{"Event Type"}
CheckType --> |span.model_request_end| TrackCredits["Track model credits<br/>record_increment()"]
CheckType --> |session.usage| SnapshotUsage["Snapshot session usage<br/>snapshot_session()"]
CheckType --> |other| Skip["Skip - no usage impact"]
TrackCredits --> Ledger["Persist to LedgerRepo"]
SnapshotUsage --> Ledger
Ledger --> Next["Continue event processing"]
Skip --> Next
```

**Diagram sources**
- [recorder.py:43-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L43-L59)
- [turn.py:203-208](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L203-L208)

**Section sources**
- [recorder.py:37-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L37-L59)
- [turn.py:203-208](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L203-L208)

### Enhanced Metrics Collection
The TurnService provides comprehensive metrics collection:
- **Outcome tracking**: Tracks turn outcomes as success, timeout, or error using TURNS counter with outcome labels.
- **Latency measurement**: Measures end-to-end turn duration using TURN_LATENCY histogram.
- **Contextual logging**: Uses structlog context variables for consistent correlation across logs and metrics.
- **Exception categorization**: Properly categorizes TurnTimeoutError vs other exceptions for accurate metrics.
- **Dedicated registry**: Uses separate Prometheus registry to avoid cross-talk with other service metrics.

```mermaid
flowchart TD
TurnStart["Turn Start"] --> TryBlock["Try Block Execution"]
TryBlock --> Success{"Success?"}
Success --> |Yes| SuccessMetrics["TURNS.labels('success').inc()<br/>TURN_LATENCY.observe()"]
Success --> |No| ExceptionType{"Exception Type"}
ExceptionType --> |TurnTimeoutError| TimeoutMetrics["TURNS.labels('timeout').inc()"]
ExceptionType --> |Other Error| ErrorMetrics["TURNS.labels('error').inc()"]
SuccessMetrics --> Finally["Finally Block Cleanup"]
TimeoutMetrics --> Finally
ErrorMetrics --> Finally
Finally --> Exit["Exit with metrics recorded"]
```

**Diagram sources**
- [turn.py:146-168](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L146-L168)
- [metrics.py:23-33](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L23-L33)

**Section sources**
- [turn.py:146-168](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L146-L168)
- [metrics.py:23-33](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L23-L33)

### Session State Management and Rollover
Session state is managed through MappingRepo:
- get_active_session returns the non-archived session for a conversation.
- touch_session updates last_turn_at to extend the silence window.
- save_session persists a new session with current timestamps.
- rollover_session archives the old session and inserts a new one atomically.

Silence window logic:
- If the active session's last_turn_at is within session_silence_window_seconds, reuse it.
- Otherwise, create a new Forward session and rollover the mapping.

```mermaid
flowchart TD
A["get_active_session(conversation)"] --> B{"Row exists and within silence window?"}
B --> |Yes| C["touch_session(session_id)"]
C --> D["Return identity_id, session_id"]
B --> |No| E["ensure_template()"]
E --> F["create_session(identity_id, template_id)"]
F --> G{"Old row exists?"}
G --> |Yes| H["rollover_session(old, new, identity_id, conversation)"]
G --> |No| I["save_session(new, identity_id, conversation)"]
H --> J["Return identity_id, new_session_id"]
I --> J
```

**Diagram sources**
- [turn.py:110-128](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L110-L128)
- [repos.py:184-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L184-L239)

**Section sources**
- [turn.py:110-128](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L110-L128)
- [repos.py:184-239](file://b3-qoder-backend/src/b3_backend/store/repos.py#L184-L239)

### Real-Time Event Consumption and Recovery
SseConsumer provides robust event consumption:
- Gap-fill: before connecting, fetches missed events via list_events starting after stored cursor.
- Streaming: connects to /sessions/{id}/events/stream with Last-Event-ID; parses SSE frames into Event objects.
- Ordering invariant: claim -> handler -> mark_done -> CAS cursor advance.
- Error handling: 401 triggers SAT refresh; transport errors and handler exceptions trigger bounded backoff reconnect; clean EOF triggers reconnect.
- Graceful stop: sets stopped flag to finish in-flight event then exit loop.

```mermaid
flowchart TD
Start(["SseConsumer.run"]) --> GetCursor["Get last cursor"]
GetCursor --> GapFill{"Cursor exists?"}
GapFill --> |Yes| Replay["list_events(after=cursor)"]
Replay --> ProcessReplay["_process(event, handler, cursor)"]
ProcessReplay --> Connect["Connect stream(last_event_id=cursor)"]
GapFill --> |No| Connect
Connect --> StatusCheck{"HTTP status"}
StatusCheck --> |401| RefreshAuth["refresh_auth() and raise"]
StatusCheck --> |200| Iterate["Iterate SSE frames"]
StatusCheck --> |Other| RaiseError["raise ForwardError"]
Iterate --> Parse["Parse SSE -> Event"]
Parse --> Process["_process(event, handler, cursor)"]
Process --> CheckStop{"stopped?"}
CheckStop --> |Yes| Exit(["Exit"])
CheckStop --> |No| Iterate
RaiseError --> Backoff["Bounded backoff reconnect"]
RefreshAuth --> Backoff
Backoff --> Connect
```

**Diagram sources**
- [sse.py:74-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L74-L129)
- [client.py:243-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L271)

**Section sources**
- [sse.py:1-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L1-L129)
- [client.py:243-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L243-L271)

### Requires-Action Handling and Custom Tools
RequiresActionHandler tracks tool_use events and resolves idle requires_action:
- Built-in/MCP tool uses: submitted as user.tool_confirmation with allow/deny decision.
- Custom tool uses: delegated to CustomToolExecutor when wired.
- Idempotency: confirmation submissions use stable keys per tool event.

CustomToolExecutor implements M3:
- Claim tool event in OutboxRepo to ensure exactly-once business action.
- Execute business action via BusinessClient (lookup_order, search_kb, send_whatsapp_message).
- Persist result and post user.custom_tool_result to ForwardClient.
- Outreach callback bound to caller's conversation; stable client_msg_id per tool event.

```mermaid
classDiagram
class RequiresActionHandler {
-ForwardClient _client
-string _identity_id
-string _session_id
-Decider _decider
-CustomExecutor _custom_executor
-dict _tool_events
+__call__(event) void
}
class CustomToolExecutor {
-OutboxRepo _outbox
-ForwardClient _forward
-BusinessClient _business
-ToolContext _context
+__call__(event) void
-_execute(event) dict
}
class ToolContext {
+string identity_id
+string session_id
+string external_id
+string conversation
+Outreach outreach
}
RequiresActionHandler --> CustomToolExecutor : "delegates custom tools"
CustomToolExecutor --> ToolContext : "uses"
```

**Diagram sources**
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)

**Section sources**
- [handlers.py:1-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L92)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)

### Concurrency and Serialization
The telecom adapter maintains per-conversation locks to serialize turns within a single conversation while allowing concurrent processing across different conversations. This aligns with Forward's 409 SessionBusy constraint during turn processing.

```mermaid
flowchart TD
Inbound["Inbound WhatsApp message"] --> LockCheck{"Per-conversation lock held?"}
LockCheck --> |No| AcquireLock["Acquire asyncio.Lock(conversation)"]
AcquireLock --> RunTurn["Run TurnService.run_turn()"]
LockCheck --> |Yes| Queue["Queue until previous turn completes"]
Queue --> RunTurn
RunTurn --> ReleaseLock["Release lock"]
```

**Diagram sources**
- [adapter.py:61-93](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L61-L93)

**Section sources**
- [adapter.py:61-93](file://b3-qoder-backend/src/b3_backend/telecom/adapter.py#L61-L93)

## Dependency Analysis
The Turn Service depends on several components:
- AdminClient: identity and template management.
- ForwardClient: REST and SSE interactions with Qoder Forward.
- MappingRepo: identity/session mapping and rollover.
- DedupRepo and CursorRepo: exactly-once processing and monotonic cursor advancement.
- RequiresActionHandler and CustomToolExecutor: tool-use resolution and business integration.
- OutboxRepo: durable tool result storage.
- BusinessClient: external business operations.
- **UsageRecorder**: usage event tracking and ledger persistence.
- **Prometheus Metrics**: turn outcome and latency metrics collection.

```mermaid
graph LR
TURN["TurnService"] --> ADM["AdminClient"]
TURN --> FWD["ForwardClient"]
TURN --> MAP["MappingRepo"]
TURN --> SSE["SseConsumer"]
TURN --> USR["UsageRecorder"]
TURN --> MET["Metrics"]
SSE --> DEDUP["DedupRepo"]
SSE --> CUR["CursorRepo"]
TURN --> HND["RequiresActionHandler"]
HND --> EXE["CustomToolExecutor"]
EXE --> OXB["OutboxRepo"]
EXE --> BUS["BusinessClient"]
USR --> LED["LedgerRepo"]
```

**Diagram sources**
- [turn.py:68-234](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L68-L234)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [recorder.py:37-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L37-L59)
- [metrics.py:23-33](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L23-L33)

**Section sources**
- [turn.py:68-234](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L68-L234)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [repos.py:32-291](file://b3-qoder-backend/src/b3_backend/store/repos.py#L32-L291)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [recorder.py:37-59](file://b3-qoder-backend/src/b3_backend/usage/recorder.py#L37-L59)
- [metrics.py:23-33](file://b3-qoder-backend/src/b3_backend/obs/metrics.py#L23-L33)

## Performance Considerations
- Template caching: TurnService caches template_id with an asyncio.Lock to avoid repeated ensure_template calls.
- Retry policies: ForwardClient retries 429/5xx with exponential backoff; SseConsumer reconnects with bounded delays.
- Idempotency: All critical writes use idempotency keys (message submission, session creation, tool result posting, confirmations).
- Concurrency: Per-conversation locks prevent head-of-line blocking while enabling parallelism across conversations.
- Resource cleanup: SseConsumer.stop ensures graceful termination without mid-transaction cancellation of shared connections.
- **Enhanced timeout handling**: TurnTimeoutError provides precise timeout signaling without affecting other exception paths.
- **Usage recording optimization**: Optional usage recording doesn't block core turn processing; processes asynchronously.
- **Metrics efficiency**: Lightweight metric increments and observations with minimal overhead.
- Timeouts: forward_turn_timeout_seconds bounds turn duration; exceeding this raises TurnTimeoutError with proper categorization.

## Troubleshooting Guide
Common issues and strategies:
- **Turn timeout**: Occurs when session.status_idle with end_turn never arrives; check agent.message flow and requires_action handling. Now raises specific TurnTimeoutError for better error categorization.
- **Session busy (409)**: Indicates a turn is still processing; ensure per-conversation serialization at the adapter layer.
- Identity disabled or budget exceeded: Terminal errors surfaced by ForwardClient; do not retry these conditions.
- SSE connection failures: Reconnect with Last-Event-ID; verify SAT refresh on 401.
- Tool execution failures: OutboxRepo ensures exactly-once business actions; re-execution replays POST only, not the action.
- Cursor races: CAS-based CursorRepo prevents rewinding; late consumers adopt stored cursor.
- **Usage recording issues**: Verify UsageRecorder configuration and ledger connectivity; usage recording is optional and won't fail turns if unavailable.
- **Metrics collection problems**: Check Prometheus registry configuration and ensure metrics are being scraped correctly.

Validation examples from tests:
- New conversation creates identity, template, session, and replies correctly.
- Active session reuse within silence window avoids new session creation.
- Silence window rollover archives old session and persists new mapping.
- **Enhanced timeout handling**: Raises TurnTimeoutError with proper metrics counting for timeout outcomes.
- Custom tool execution posts user.custom_tool_result and integrates with business client.
- Outreach tool sends WhatsApp messages scoped to caller's conversation.
- **Usage recording**: Successfully records model credits and session usage snapshots with proper metrics tracking.

**Section sources**
- [test_turn_service.py:215-233](file://b3-qoder-backend/tests/unit/test_turn_service.py#L215-L233)
- [test_turn_service.py:343-384](file://b3-qoder-backend/tests/unit/test_turn_service.py#L343-L384)
- [test_turn_service.py:386-404](file://b3-qoder-backend/tests/unit/test_turn_service.py#L386-L404)

## Conclusion
The Turn Service provides a robust, scalable orchestration layer for WhatsApp-to-AI conversation turns with enhanced observability and reliability. Recent improvements include specialized TurnTimeoutError exception handling, comprehensive usage recording integration for model credits and session snapshots, and sophisticated metrics collection tracking turn outcomes and latency. The service combines careful session state management, durable real-time event consumption, precise timeout control, extensible tool execution, and usage accounting to deliver reliable conversational experiences. Its design emphasizes idempotency, crash safety, concurrency control, and comprehensive monitoring, making it suitable for production deployments requiring high availability and consistent behavior under load.
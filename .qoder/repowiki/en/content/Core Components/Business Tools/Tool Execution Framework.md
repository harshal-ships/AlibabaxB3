# Tool Execution Framework

<cite>
**Referenced Files in This Document**
- [executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [handlers.py](file://b3-qoder-backend/src/b3_backend/forward/handlers.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [events.py](file://b3-qoder-backend/src/b3_backend/forward/events.py)
- [repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [test_requires_action.py](file://b3-qoder-backend/tests/unit/test_requires_action.py)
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
This document explains the tool execution framework that orchestrates business tools inside AI conversations. It covers how the system detects when an AI agent needs to call a tool, how custom tools are invoked safely, how parameters are validated, how results are processed and returned to the agent, and how errors are handled. It also documents integration with conversation context, asynchronous operations, crash-safe durability, timeouts, and monitoring considerations.

The framework supports:
- Custom business tools invoked by the AI agent during a turn.
- Caller-scoped authorization so tools only access data belonging to the current user.
- Durable, idempotent execution with crash recovery semantics.
- Safe posting of tool results back into the conversation stream.

## Project Structure
The tool execution framework is implemented across several modules:
- Tools layer defines custom tool execution and business API client.
- Forward layer handles conversation sessions, event streaming, and requires-action resolution.
- Store layer provides durable repositories for outbox and deduplication.
- Application composition wires everything together.

```mermaid
graph TB
subgraph "Tools"
Executor["CustomToolExecutor"]
Business["BusinessClient"]
end
subgraph "Forward"
TurnService["TurnService"]
RequiresActionHandler["RequiresActionHandler"]
ForwardClient["ForwardClient"]
Events["Event Types"]
end
subgraph "Store"
OutboxRepo["OutboxRepo"]
DedupRepo["DedupRepo"]
end
App["App Composition"]
App --> TurnService
TurnService --> RequiresActionHandler
TurnService --> ForwardClient
RequiresActionHandler --> Executor
Executor --> OutboxRepo
Executor --> Business
Business --> ForwardClient
TurnService --> DedupRepo
Events -. used by .-> ForwardClient
```

**Diagram sources**
- [executor.py:45-109](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L109)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [events.py:4-16](file://b3-qoder-backend/src/b3_backend/forward/events.py#L4-L16)
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

**Section sources**
- [executor.py:1-14](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L14)
- [turn.py:1-17](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L17)
- [app.py:127-136](file://b3-qoder-backend/src/b3_backend/app.py#L127-L136)

## Core Components
- CustomToolExecutor: Implements the custom executor hook for handling AI agent tool use events. It validates inputs, enforces caller scoping, persists durable results, and posts results back to the conversation.
- BusinessClient: Internal HTTP client for business APIs with caller scoping and error mapping.
- RequiresActionHandler: Observes SSE events, tracks pending tool_use events, and routes custom tools to the executor or built-in tools to a decider confirmation flow.
- TurnService: Orchestrates one inbound message turn, resolves identity/session, streams events, integrates RequiresActionHandler, and applies timeouts.
- ForwardClient: Low-level REST + SSE client for the Qoder Forward API with retries, auth refresh, and idempotency keys.
- OutboxRepo: Durable outbox for tool execution ensuring crash-safe replay semantics.
- Event types: Constants defining conversation events including custom tool use and result events.

Key responsibilities:
- Parameter validation per tool.
- Caller-scoped authorization enforced at the business client boundary.
- Crash-safe persistence before posting results.
- Idempotent posting of results using stable keys.
- Timeout handling for long-running turns.

**Section sources**
- [executor.py:45-109](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L109)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [client.py:76-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L271)
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)
- [events.py:4-16](file://b3-qoder-backend/src/b3_backend/forward/events.py#L4-L16)

## Architecture Overview
The execution pipeline connects the AI agent’s tool use request to business logic and returns a structured result to the agent within the same conversation turn.

```mermaid
sequenceDiagram
participant Client as "Telecom Adapter / Caller"
participant Turn as "TurnService"
participant Forward as "ForwardClient"
participant Handler as "RequiresActionHandler"
participant Executor as "CustomToolExecutor"
participant Outbox as "OutboxRepo"
participant Biz as "BusinessClient"
Client->>Turn : run_turn(external_id, conversation, text, message_id)
Turn->>Forward : submit_event(USER_MESSAGE)
Turn->>Forward : stream(events)
Forward-->>Handler : AGENT_CUSTOM_TOOL_USE(name, input)
Handler->>Executor : __call__(event)
Executor->>Outbox : claim(tool_event_id, session_id, name)
alt Pending or first time
Executor->>Biz : lookup_order/search_kb/send_whatsapp_message
Biz-->>Executor : result or error
Executor->>Outbox : complete(tool_event_id, result)
else Done (crash recovery)
Executor->>Outbox : claim returns done row
end
Executor->>Forward : submit_event(USER_CUSTOM_TOOL_RESULT, idempotency_key)
Forward-->>Turn : SSE events continue
Turn-->>Client : collected agent.message reply
```

**Diagram sources**
- [turn.py:119-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L119-L187)
- [handlers.py:62-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L62-L92)
- [executor.py:60-109](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L109)
- [client.py:221-241](file://b3-qoder-backend/src/b3_backend/forward/client.py#L221-L241)
- [repos.py:254-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L254-L283)

## Detailed Component Analysis

### CustomToolExecutor
CustomToolExecutor implements the custom_executor hook. It:
- Claims a durable outbox entry keyed by the tool event id.
- Executes the requested tool if not already completed.
- Persists the result before posting it back to the conversation.
- Posts USER_CUSTOM_TOOL_RESULT with an idempotency key derived from the tool event id.

Parameter validation:
- lookup_order requires order_id as a non-empty string.
- search_kb requires query as a non-empty string.
- send_whatsapp_message requires text as a non-empty string and a bound outreach callback.

Caller scoping:
- external_id is passed to business methods; orders are checked to ensure ownership.
- send_whatsapp_message uses a recipient bound by the adapter, never from arguments.

Error handling:
- PermissionDeniedError maps to a permission_denied tool error.
- BusinessError maps to a business_error tool error.
- Transport failures propagate; SSE lease release allows redelivery with stable keys.

```mermaid
flowchart TD
Start(["__call__(event)"]) --> Claim["Claim outbox by tool_event_id"]
Claim --> CheckDone{"Row status == 'done'?"}
CheckDone --> |Yes| ReplayPost["Use persisted result"]
CheckDone --> |No| Execute["_execute(event)"]
Execute --> Validate["Validate tool-specific inputs"]
Validate --> Dispatch{"Tool name"}
Dispatch --> |lookup_order| CallLookup["BusinessClient.lookup_order"]
Dispatch --> |search_kb| CallSearch["BusinessClient.search_kb"]
Dispatch --> |send_whatsapp_message| SendWA["Context.outreach(text, stable_key)"]
Dispatch --> |unknown| ErrUnknown["Return unknown_tool error"]
CallLookup --> Complete["Complete outbox(result)"]
CallSearch --> Complete
SendWA --> Complete
Complete --> PostResult["Submit USER_CUSTOM_TOOL_RESULT with idempotency_key"]
ReplayPost --> PostResult
PostResult --> End(["Done"])
```

**Diagram sources**
- [executor.py:60-109](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L109)
- [repos.py:254-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L254-L283)

**Section sources**
- [executor.py:45-109](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L109)

### BusinessClient
BusinessClient wraps internal business APIs:
- lookup_order: GET /orders/{id} with customer_id parameter; enforces ownership by checking response customer_id against external_id.
- search_kb: POST /kb/search with query and customer_id.

Error mapping:
- 403 -> PermissionDeniedError.
- 404 -> BusinessError("order_not_found").
- Other non-200 -> BusinessError with HTTP code.

Authorization:
- Caller-scoped by always sending external_id and rejecting mismatched ownership.

```mermaid
classDiagram
class BusinessClient {
-http : AsyncClient
-base : str
-token : str | None
+lookup_order(external_id, order_id) dict
+search_kb(external_id, query) dict
-_headers() dict
}
class PermissionDeniedError {
}
class BusinessError {
}
BusinessClient --> PermissionDeniedError : raises
BusinessClient --> BusinessError : raises
```

**Diagram sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)

### RequiresActionHandler
RequiresActionHandler observes SSE events for a session:
- Tracks tool_use events by id.
- On session.status_idle with requires_action:
  - For AGENT_CUSTOM_TOOL_USE, delegates to custom_executor if provided.
  - For built-in/MCP tools, submits user.tool_confirmation with allow/deny.
- Uses stable idempotency keys for confirmations.

Default behavior denies all unless a decider is wired; custom tools require an executor.

```mermaid
sequenceDiagram
participant Handler as "RequiresActionHandler"
participant Forward as "ForwardClient"
participant Executor as "CustomToolExecutor"
Handler->>Handler : Track AGENT_CUSTOM_TOOL_USE(id)
Handler->>Handler : Observe SESSION_STATUS_IDLE(requires_action)
alt Custom tool pending
Handler->>Executor : __call__(tool_event)
Executor-->>Handler : Result posted via ForwardClient
else Built-in/MCP tool pending
Handler->>Forward : submit_event(USER_TOOL_CONFIRMATION, allow/deny)
end
```

**Diagram sources**
- [handlers.py:62-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L62-L92)

**Section sources**
- [handlers.py:1-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L1-L92)
- [test_requires_action.py:90-112](file://b3-qoder-backend/tests/unit/test_requires_action.py#L90-L112)

### TurnService
TurnService coordinates one inbound message turn:
- Resolves identity and active session (with silence window rollover).
- Submits user.message and streams SSE events.
- Integrates RequiresActionHandler with optional CustomToolExecutor.
- Collects agent.message text until end_turn.
- Applies forward_turn_timeout_seconds timeout.

Integration points:
- BusinessClient and OutboxRepo are optional; when present, custom tools are enabled.
- Outreach callback binds WhatsApp messaging to the caller’s conversation.

```mermaid
flowchart TD
Start(["run_turn"]) --> Resolve["Resolve identity_id + session_id"]
Resolve --> Submit["Submit USER_MESSAGE"]
Submit --> Stream["Start SSE consumer"]
Stream --> Handler["RequiresActionHandler(event)"]
Handler --> Collector["Collect agent.message text"]
Handler --> Executor["CustomToolExecutor (optional)"]
Executor --> Outbox["OutboxRepo (claim/complete)"]
Stream --> Timeout{"Timeout reached?"}
Timeout --> |Yes| Raise["Raise ForwardError(timeout)"]
Timeout --> |No| End(["Return collected text"])
```

**Diagram sources**
- [turn.py:99-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L99-L187)

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [test_turn_service.py:230-270](file://b3-qoder-backend/tests/unit/test_turn_service.py#L230-L270)

### ForwardClient
ForwardClient manages REST and SSE interactions with the Qoder Forward API:
- Retries on 429/5xx with exponential delays.
- Refreshes auth on 401 once.
- Handles 409 SessionBusyError, IdentityDisabledError, BudgetExceededError.
- Supports idempotency keys for create_session, upload_file, submit_event, etc.

```mermaid
classDiagram
class ForwardClient {
-http : AsyncClient
-token_provider : Callable
-base : str
-retry_delays : tuple
+create_session(...)
+upload_file(...)
+submit_event(...)
+list_events(...)
+stream(...)
-_request(method, path, ...)
-_error(resp, context)
}
class ForwardError
class SessionBusyError
class IdentityDisabledError
class BudgetExceededError
ForwardClient --> ForwardError : raises
ForwardClient --> SessionBusyError : raises
ForwardClient --> IdentityDisabledError : raises
ForwardClient --> BudgetExceededError : raises
```

**Diagram sources**
- [client.py:33-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L50)
- [client.py:97-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L141)
- [client.py:143-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L143-L271)

**Section sources**
- [client.py:1-271](file://b3-qoder-backend/src/b3_backend/forward/client.py#L1-L271)

### OutboxRepo
OutboxRepo ensures durable, crash-safe tool execution:
- claim inserts a pending row if new and returns the stored row.
- complete marks the row done and stores the result.
- Redelivery replays the post, not the action, because done rows carry the result.

```mermaid
stateDiagram-v2
[*] --> Pending : "claim(tool_event_id)"
Pending --> Done : "complete(tool_event_id, result)"
Done --> Done : "claim returns done row (replay)"
```

**Diagram sources**
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

**Section sources**
- [repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

## Dependency Analysis
The tool execution framework has clear boundaries:
- TurnService depends on ForwardClient, MappingRepo, DedupRepo, CursorRepo, Settings, and optionally BusinessClient and OutboxRepo.
- RequiresActionHandler depends on ForwardClient and can be composed with a custom executor.
- CustomToolExecutor depends on OutboxRepo, ForwardClient, BusinessClient, and ToolContext.
- BusinessClient depends on httpx.AsyncClient and maps HTTP responses to domain errors.

```mermaid
graph LR
TurnService --> ForwardClient
TurnService --> RequiresActionHandler
TurnService --> OutboxRepo
TurnService --> BusinessClient
RequiresActionHandler --> CustomToolExecutor
CustomToolExecutor --> OutboxRepo
CustomToolExecutor --> BusinessClient
CustomToolExecutor --> ForwardClient
```

**Diagram sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [handlers.py:34-92](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L34-L92)
- [executor.py:45-109](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L109)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [app.py:127-136](file://b3-qoder-backend/src/b3_backend/app.py#L127-L136)

## Performance Considerations
- Idempotency keys: Use stable keys for submit_event calls to avoid duplicate actions and enable safe retries.
- Retry strategy: ForwardClient retries transient errors with backoff; tune retry_delays based on expected load.
- Timeouts: TurnService enforces forward_turn_timeout_seconds to prevent long-running turns blocking resources.
- Concurrency: Telecom adapter dispatches incoming messages to tasks per conversation lock to avoid blocking other conversations.
- Database transactions: OutboxRepo and DedupRepo use atomic transactions to ensure consistency under races.
- Connection reuse: Shared httpx.AsyncClient reduces overhead across components.

Recommendations:
- Monitor SSE stream duration and adjust timeouts accordingly.
- Profile business API latency and consider caching where safe.
- Ensure outbound channels (e.g., WhatsApp) have rate limits configured upstream.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unknown tool name: CustomToolExecutor returns unknown_tool error; verify tool registration and event payload.
- Invalid input: Each tool validates required fields; check argument types and presence.
- Permission denied: BusinessClient raises PermissionDeniedError when caller lacks access; verify external_id and ownership checks.
- Outreach unavailable: send_whatsapp_message requires a bound outreach callback; ensure adapter wiring.
- Session busy: ForwardClient raises SessionBusyError; serialize requests per session and retry after idle.
- Identity disabled or budget exceeded: Terminal errors surfaced to caller; do not retry indefinitely.
- Timeout: TurnService raises ForwardError when the turn exceeds configured timeout; investigate slow business APIs or downstream services.

Operational tips:
- Inspect outbox rows to determine whether a tool was executed and what result was persisted.
- Use event ids to correlate tool_use and tool_result events in logs.
- Verify idempotency keys to detect duplicate submissions.

**Section sources**
- [executor.py:79-109](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L109)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)
- [client.py:132-141](file://b3-qoder-backend/src/b3_backend/forward/client.py#L132-L141)
- [turn.py:169-176](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L169-L176)

## Conclusion
The tool execution framework provides a robust, secure, and durable mechanism for invoking business tools within AI conversations. It enforces caller scoping, validates inputs, persists results before posting, and integrates seamlessly with the conversation lifecycle. With configurable timeouts, retries, and idempotency, it balances reliability and performance while supporting asynchronous operations and crash recovery.

[No sources needed since this section summarizes without analyzing specific files]
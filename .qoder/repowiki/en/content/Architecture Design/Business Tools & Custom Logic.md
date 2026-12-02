# Business Tools & Custom Logic

<cite>
**Referenced Files in This Document**
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [__init__.py](file://b3-qoder-backend/src/b3_backend/tools/__init__.py)
- [test_custom_tools.py](file://b3-qoder-backend/tests/unit/test_custom_tools.py)
- [handlers.py](file://b3-qoder-backend/src/b3_backend/forward/handlers.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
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
9. [Security Considerations](#security-considerations)
10. [Conclusion](#conclusion)

## Introduction
This document explains the business tools framework that enables custom business logic execution within conversations. It covers:
- The tool registration and dispatch model used by the executor.
- Parameter validation rules for built-in tools.
- The execution pipeline, including durable outbox semantics and result posting.
- The BusinessClient integration with external business APIs, request/response transformation, and error handling.
- Permission enforcement and caller scoping.
- Practical guidance for extending the system with new tools and integrating additional business APIs.

The framework is designed to be safe, deterministic, and resilient to failures during conversation turns.

## Project Structure
The business tools feature lives under the `tools` package and integrates with the forward event pipeline and a durable outbox store.

```mermaid
graph TB
subgraph "Tools"
Biz["BusinessClient<br/>business.py"]
Exec["CustomToolExecutor<br/>executor.py"]
Init["Package init<br/>__init__.py"]
end
subgraph "Forward Pipeline"
Hdl["RequiresActionHandler<br/>handlers.py"]
end
subgraph "Storage"
Outbox["OutboxRepo / ToolOutbox<br/>store/models.py"]
end
ExtBiz["External Business API"]
Hdl --> Exec
Exec --> Biz
Exec --> Outbox
Biz --> ExtBiz
Init -. "describes scope" .-> Exec
```

**Diagram sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [executor.py:45-108](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L108)
- [handlers.py:44-60](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L44-L60)
- [models.py:92-92](file://b3-qoder-backend/src/b3_backend/store/models.py#L92-L92)

**Section sources**
- [__init__.py:1-1](file://b3-qoder-backend/src/b3_backend/tools/__init__.py#L1-L1)
- [executor.py:1-14](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L14)

## Core Components
- BusinessClient: A caller-scoped HTTP client for internal business APIs. It enforces authorization boundaries and translates HTTP responses into typed exceptions or structured data.
- CustomToolExecutor: Orchestrates tool execution, validates parameters, invokes BusinessClient, persists results durably, and posts results back through the forward pipeline.
- ToolContext: Carries caller identity, session context, and optional outreach capability bound by the adapter.

Key responsibilities:
- Executor: dispatching, validation, permission mapping, durability, and result serialization.
- BusinessClient: outbound requests, header injection, status code handling, ownership checks, and exception translation.

**Section sources**
- [business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)
- [executor.py:32-108](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L32-L108)

## Architecture Overview
The execution flow starts when the agent signals a requirement for action. The forward handler routes the custom tool use event to the executor, which performs durable execution and posts a result event.

```mermaid
sequenceDiagram
participant Agent as "Agent Runtime"
participant Forward as "RequiresActionHandler"
participant Executor as "CustomToolExecutor"
participant Outbox as "OutboxRepo"
participant Biz as "BusinessClient"
participant API as "External Business API"
participant Result as "Forward Events"
Agent->>Forward : "agent.custom_tool_use"
Forward->>Executor : "__call__(event)"
Executor->>Outbox : "claim(event_id, session_id, name)"
alt "Already completed"
Outbox-->>Executor : "done + result"
else "First execution"
Executor->>Executor : "_execute(event)"
Executor->>Biz : "lookup_order/search_kb/send_whatsapp_message"
Biz->>API : "HTTP request (caller-scoped)"
API-->>Biz : "HTTP response"
Biz-->>Executor : "data or exception"
Executor->>Outbox : "complete(event_id, result)"
end
Executor->>Result : "submit_event(user.custom_tool_result, idempotency_key)"
```

**Diagram sources**
- [executor.py:60-77](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L77)
- [executor.py:79-108](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L108)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

## Detailed Component Analysis

### BusinessClient
BusinessClient encapsulates all calls to internal business endpoints. It ensures:
- Caller scoping: the current user’s external identifier is always included in requests.
- Authorization mapping: HTTP 403 becomes a permission-denied exception; other non-200 responses become generic business errors.
- Ownership verification: for order lookups, it rejects responses where the returned owner differs from the caller.

```mermaid
classDiagram
class BusinessClient {
-httpx.AsyncClient _http
-string _base
-string|None _token
+__init__(http, base_url, token=None)
-_headers() dict
+lookup_order(external_id, order_id) dict
+search_kb(external_id, query) dict
}
class BusinessError {
}
class PermissionDeniedError {
}
BusinessError <|-- PermissionDeniedError
BusinessClient --> BusinessError : "raises"
BusinessClient --> PermissionDeniedError : "raises"
```

**Diagram sources**
- [business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)

Behavioral notes:
- lookup_order:
  - GET `/orders/{order_id}` with `customer_id=external_id`.
  - 403 maps to permission denial.
  - 404 maps to a not-found business error.
  - Non-200 maps to a generic business error.
  - Response body ownership check prevents leaking another customer’s data.
- search_kb:
  - POST `/kb/search` with JSON payload containing query and `customer_id`.
  - 403 maps to permission denial.
  - Non-200 maps to a generic business error.

**Section sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

### CustomToolExecutor
CustomToolExecutor implements the custom execution hook for requires-action flows. It:
- Claims an outbox row to ensure exactly-once semantics.
- Executes the requested tool with validated inputs.
- Persists the result before posting.
- Posts a result event with an idempotency key tied to the original event ID.

```mermaid
flowchart TD
Start(["Event received"]) --> Claim["Claim outbox row"]
Claim --> DoneCheck{"Row done?"}
DoneCheck --> |Yes| Replay["Use persisted result"]
DoneCheck --> |No| Execute["_execute(event)"]
Execute --> Validate["Validate tool-specific input"]
Validate --> Dispatch{"Tool name"}
Dispatch --> |lookup_order| CallLookup["BusinessClient.lookup_order"]
Dispatch --> |search_kb| CallSearch["BusinessClient.search_kb"]
Dispatch --> |send_whatsapp_message| Outreach["Adapter outreach(text, stable_key)"]
Dispatch --> |unknown| ErrUnknown["Return unknown_tool error"]
CallLookup --> Persist["Complete(outbox, result)"]
CallSearch --> Persist
Outreach --> Persist
Persist --> Post["Submit user.custom_tool_result"]
Replay --> Post
Post --> End(["Done"])
```

**Diagram sources**
- [executor.py:60-108](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L108)

Validation and dispatch rules:
- lookup_order:
  - Requires `order_id` as a non-empty string.
  - Calls BusinessClient with caller-scoped `external_id`.
- search_kb:
  - Requires `query` as a non-blank string.
  - Calls BusinessClient with caller-scoped `external_id`.
- send_whatsapp_message:
  - Requires `text` as a non-blank string.
  - Requires a bound outreach callback; otherwise returns `outreach_unavailable`.
  - Ignores any recipient argument; uses the adapter-bound conversation.
  - Uses a stable per-event key for deduplication.

Error handling:
- PermissionDeniedError becomes a `permission_denied` result.
- BusinessError becomes a `business_error` result.
- Transport failures (e.g., forwarding errors) are not caught here; they propagate so the turn lease can be released and redelivery re-executes with the same keys.

Durable semantics:
- If the outbox already contains a completed result, the executor replays only the post step, never re-executing the business action.

**Section sources**
- [executor.py:32-108](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L32-L108)

### Tool Registration Model
The executor currently uses explicit name-based dispatch rather than a dynamic registry. New tools are added by:
- Adding a branch in `_execute` for the tool name.
- Implementing parameter validation.
- Invoking BusinessClient or calling the adapter-bound outreach callback.
- Returning either structured success data or an error dictionary.

This approach keeps the execution path simple and auditable while ensuring consistent validation and error shaping.

**Section sources**
- [executor.py:79-103](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L103)

### Integration With Forward Pipeline
The executor posts results using the forward client. The result event type is `user.custom_tool_result`, carrying:
- `custom_tool_use_id`: the original agent event ID.
- `content`: a text block containing the serialized result.

The forward handler routes `agent.custom_tool_use` events to the custom executor instead of confirmation flows.

```mermaid
sequenceDiagram
participant Handler as "RequiresActionHandler"
participant Executor as "CustomToolExecutor"
participant Forward as "ForwardClient"
Handler->>Executor : "custom_executor(event)"
Executor->>Forward : "submit_event(USER_CUSTOM_TOOL_RESULT, ...)"
```

**Diagram sources**
- [executor.py:68-77](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L68-L77)
- [handlers.py:44-60](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L44-L60)

**Section sources**
- [handlers.py:44-60](file://b3-qoder-backend/src/b3_backend/forward/handlers.py#L44-L60)

## Dependency Analysis
The following diagram shows how components depend on each other and on external systems.

```mermaid
graph LR
Exec["CustomToolExecutor<br/>executor.py"] --> Biz["BusinessClient<br/>business.py"]
Exec --> Outbox["OutboxRepo / ToolOutbox<br/>store/models.py"]
Exec --> Forward["ForwardClient"]
Biz --> Ext["External Business API"]
```

**Diagram sources**
- [executor.py:45-108](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L108)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [models.py:92-92](file://b3-qoder-backend/src/b3_backend/store/models.py#L92-L92)

Coupling and cohesion:
- CustomToolExecutor has clear single-responsibility boundaries: orchestration, validation, persistence, and result posting.
- BusinessClient isolates HTTP concerns and authorization mapping.
- Tests validate both behavior and contract shapes, reducing coupling risks.

Potential circular dependencies:
- None observed between tools and forward modules; executor imports forward types but does not import handler implementation details.

**Section sources**
- [executor.py:16-24](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L16-L24)
- [business.py:9-9](file://b3-qoder-backend/src/b3_backend/tools/business.py#L9-L9)

## Performance Considerations
- Out-of-process business calls are asynchronous; avoid blocking the event loop.
- Use connection pooling via a shared httpx.AsyncClient instance.
- Prefer minimal payload sizes for KB search queries.
- Leverage outbox completion to avoid redundant business calls on retries.
- Keep tool validation strict to fail fast and reduce downstream work.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and their indicators:
- Unknown tool name:
  - Symptom: result contains `unknown_tool`.
  - Cause: missing dispatch branch in executor.
- Invalid input:
  - Symptom: result contains `invalid_input`.
  - Cause: missing or malformed required fields.
- Permission denied:
  - Symptom: result contains `permission_denied`.
  - Cause: 403 from business API or ownership mismatch.
- Business error:
  - Symptom: result contains `business_error`.
  - Cause: non-200 response from business API.
- Outreach unavailable:
  - Symptom: result contains `outreach_unavailable`.
  - Cause: no WhatsApp session bound for the turn.
- Transport failure:
  - Symptom: executor raises an exception; nothing posted.
  - Cause: forwarding or adapter transport error; retry will re-execute.

Operational tips:
- Inspect outbox rows to determine whether the action was executed and whether the result was posted.
- Verify that the forwarded result event includes the correct `custom_tool_use_id` and idempotency key.
- Check BusinessClient logs for HTTP status codes and headers to diagnose authorization issues.

**Section sources**
- [executor.py:79-108](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L108)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

## Security Considerations
- Caller scoping:
  - All business calls include the caller’s external identifier.
  - Order ownership is verified locally to prevent cross-customer data leakage.
- Input validation:
  - Strict typing and presence checks prevent malformed or empty inputs.
- Recipient binding:
  - For messaging tools, recipients are bound by the adapter; arguments cannot override them.
- Idempotency:
  - Result posting uses an idempotency key derived from the original event ID.
  - Durable outbox ensures crash recovery replays only the post step.
- Error exposure:
  - Errors are normalized into structured result objects; raw stack traces are not exposed to agents.

Best practices for new tools:
- Always derive sensitive identifiers from context, never trust arguments.
- Validate and sanitize all inputs.
- Map authorization-related server responses to permission-denied results.
- Use stable keys for side effects to ensure idempotent behavior.

**Section sources**
- [executor.py:1-14](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L14)
- [executor.py:79-108](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L108)
- [business.py:1-7](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L7)

## Conclusion
The business tools framework provides a secure, durable, and extensible mechanism for executing custom business logic inside conversations. By combining caller-scoped API access, strict parameter validation, and an outbox-backed execution pipeline, it ensures correctness under retries and crashes. Extending the system involves adding a validated dispatch branch and leveraging BusinessClient or adapter callbacks, while maintaining strong security and idempotency guarantees.

[No sources needed since this section summarizes without analyzing specific files]
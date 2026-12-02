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
This document explains the Server-Sent Events (SSE) implementation and real-time update patterns for streaming progress updates and status changes, including integration with Qoder Cloud Agents for real-time agent state updates and progress tracking. It covers event types, message formats, connection management, subscription mechanisms, client-side handling, reconnection strategies, and practical examples of event handlers and error handling.

## Project Structure
The repository contains a single architecture document that describes the system design and integration points relevant to SSE and real-time updates. The analysis below is based on this document’s content.

```mermaid
graph TB
A["B3Networks Qoder Integration Architecture.html"] --> B["SSE Streams<br/>Progress & Status"]
A --> C["Qoder Cloud Agents<br/>State & Progress"]
A --> D["Client Subscriptions<br/>Event Handlers"]
A --> E["Connection Management<br/>Reconnect Strategy"]
```

[No sources needed since this diagram shows conceptual structure]

## Core Components
- SSE Stream: Long-lived HTTP connection used to push incremental progress and status events from server to client.
- Qoder Cloud Agents: Remote agents whose state and execution progress are streamed to clients via SSE.
- Client Subscription Layer: Manages event subscriptions, parsing incoming events, and dispatching to application handlers.
- Connection Manager: Handles lifecycle, retries, backoff, and recovery for SSE connections.

Key responsibilities:
- Define event types and payloads for progress and status updates.
- Provide APIs to subscribe/unsubscribe to specific event streams.
- Implement robust reconnection logic with exponential backoff and jitter.
- Surface typed events to UI or business logic consumers.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Architecture Overview
The SSE-based architecture connects clients to Qoder Cloud Agents through an event stream. Clients subscribe to agent-specific channels and receive incremental updates as the agent executes tasks.

```mermaid
sequenceDiagram
participant Client as "Client App"
participant SSE as "SSE Stream"
participant Agent as "Qoder Cloud Agent"
participant Handler as "Event Handler"
Client->>SSE : "Connect /events?agentId=..."
SSE-->>Client : "event : progress {data}"
SSE-->>Client : "event : status {data}"
Agent-->>SSE : "Agent state/progress updates"
Client->>Handler : "Dispatch parsed event"
Handler-->>Client : "Update UI/state"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Detailed Component Analysis

### SSE Event Types and Message Formats
- Event types:
  - progress: Incremental task progress (e.g., percentage, step description).
  - status: Agent lifecycle or operational status transitions (e.g., starting, running, completed, failed).
- Message format:
  - Each event includes a type field and a data payload containing structured fields such as agentId, taskId, timestamp, and metrics.
  - Optional metadata may include correlationId for tracing across services.

Practical guidance:
- Always validate event.type before processing.
- Use agentId/taskId to correlate events and route them to the correct UI context.
- Handle partial or out-of-order messages by applying idempotent updates.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Connection Management and Reconnection Strategy
- Lifecycle:
  - Establish SSE connection with query parameters identifying the agent and session.
  - Maintain heartbeat/ping if required by the server to keep the connection alive.
- Reconnection:
  - On network errors or server disconnects, reconnect with exponential backoff and jitter.
  - Respect server-provided retry-after headers when present.
  - Cap maximum retries and provide user-visible feedback during failures.
- Resource cleanup:
  - Close connections on component unmount or when no longer needed.
  - Cancel pending requests and release event listeners.

```mermaid
flowchart TD
Start(["Connect"]) --> Try["Attempt Connect"]
Try --> Ok{"Connected?"}
Ok --> |Yes| Listen["Listen for events"]
Ok --> |No| Backoff["Exponential Backoff + Jitter"]
Backoff --> Retry{"Retry limit reached?"}
Retry --> |No| Try
Retry --> |Yes| Fail["Report error to UI"]
Listen --> Error{"Error/Disconnect?"}
Error --> |Yes| Backoff
Error --> |No| Listen
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Event Subscription Mechanisms
- Channels:
  - Subscribe per agentId or taskId to isolate event flows.
- Filtering:
  - Filter events by type (progress/status) at the client layer to reduce processing overhead.
- Throttling:
  - Debounce rapid progress updates to avoid UI thrashing.
- Ordering:
  - Ensure monotonic progression for counters and percentages; ignore stale values.

```mermaid
classDiagram
class SubscriptionManager {
+subscribe(agentId, filters)
+unsubscribe(agentId)
+on(eventType, handler)
}
class EventHandler {
+handleProgress(data)
+handleStatus(data)
}
SubscriptionManager --> EventHandler : "dispatches"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Integration with Qoder Cloud Agents
- State synchronization:
  - Map agent states to UI states (idle, queued, running, paused, completed, failed).
- Progress tracking:
  - Aggregate progress across multiple steps; display cumulative percentage and current step details.
- Correlation:
  - Use correlationId to trace end-to-end request/response and agent executions.

```mermaid
sequenceDiagram
participant Client as "Client"
participant SSE as "SSE Stream"
participant Agent as "Qoder Cloud Agent"
participant UI as "UI Layer"
Client->>SSE : "Subscribe to agentId"
Agent-->>SSE : "Emit status/progress"
SSE-->>Client : "Streamed events"
Client->>UI : "Render status & progress"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Practical Examples

#### Event Handlers
- Progress handler:
  - Update progress bar, show current step, and log metrics.
- Status handler:
  - Transition UI state, enable/disable controls, and surface notifications on failure.

Implementation tips:
- Validate event schema before updating state.
- Avoid blocking the main thread; offload heavy computations.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

#### Connection Setup
- Initialize SSE client with base URL and agentId.
- Attach global error and close handlers.
- Expose connect/disconnect methods to the UI.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

#### Error Handling
- Network errors:
  - Trigger reconnection with backoff; notify user if persistent.
- Protocol errors:
  - Log and abort stream; prompt user to refresh or retry.
- Invalid events:
  - Drop malformed events and continue processing subsequent ones.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Dependency Analysis
- Client depends on:
  - SSE transport for reliable event delivery.
  - Subscription manager for routing events to handlers.
  - UI layer for rendering state and progress.
- Qoder Cloud Agents depend on:
  - Backend orchestration to emit consistent event streams.
  - Logging/tracing infrastructure for observability.

```mermaid
graph LR
Client["Client App"] --> SSE["SSE Transport"]
Client --> Sub["Subscription Manager"]
Client --> UI["UI Layer"]
SSE --> Agent["Qoder Cloud Agent"]
Agent --> Backend["Orchestration & Logging"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Performance Considerations
- Throttle high-frequency progress events to prevent UI jank.
- Batch UI updates where possible.
- Use efficient event filtering to minimize processing overhead.
- Monitor memory usage and ensure timely cleanup of subscriptions.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Frequent disconnects:
  - Check network stability and server load; adjust backoff parameters.
- Missing events:
  - Verify event ordering and deduplication logic; inspect logs for dropped frames.
- UI not updating:
  - Confirm event handlers are attached and not blocked; validate event schemas.

Operational checks:
- Inspect connection state and last received event timestamps.
- Review error boundaries and fallback UI behavior.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Conclusion
The SSE-based approach enables efficient, low-latency streaming of agent progress and status updates. By implementing robust connection management, clear event contracts, and resilient client-side handling, applications can deliver smooth real-time experiences while integrating seamlessly with Qoder Cloud Agents.

[No sources needed since this section summarizes without analyzing specific files]
# System Architecture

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
This document describes the architectural design of the B3Networks Qoder Integration system, which bridges telecom communications with Qoder Cloud Agents (AI runtime). The integration layer provides a secure, scalable, and configurable backend that translates telecom events into AI agent tasks and streams results back to callers via Server-Sent Events (SSE). It emphasizes clear separation between the Backend Server (integration layer) and Qoder Cloud Agents (AI runtime), while supporting token-based authentication, template-driven configuration, and event-driven communication.

## Project Structure
The repository contains an architecture overview artifact that captures the system’s components, boundaries, and flows. The documentation below synthesizes the high-level design from this artifact and presents it in a structured, code-agnostic format suitable for both technical and non-technical readers.

```mermaid
graph TB
subgraph "Telecom Systems"
TS["Telecom Switches / SIP Trunks"]
CTI["CTI / Event Bus"]
end
subgraph "Backend Server (Integration Layer)"
API["API Gateway & SSE Endpoints"]
Auth["Identity & Session Mapper"]
FC["Forward Client"]
TH["Tool Handlers"]
TM["Token Manager"]
ADM["Admin Module"]
end
subgraph "Qoder Cloud Agents (AI Runtime)"
AG["AgentDuet SDK Adapter"]
CA["Qoder Cloud Agents"]
end
TS --> API
CTI --> API
API --> Auth
API --> TH
TH --> FC
FC --> AG
AG --> CA
ADM --> TM
ADM --> API
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Core Components
- AgentDuet SDK Adapter: Translates internal tool calls and session context into Qoder Cloud Agents’ SDK protocol and manages lifecycle interactions with the AI runtime.
- Identity & Session Mapper: Maps telecom identities (e.g., caller ID, trunk, tenant) to agent sessions and maintains per-session state and routing metadata.
- Forward Client: A resilient client responsible for forwarding requests to the AgentDuet SDK Adapter, handling retries, timeouts, and result aggregation.
- Tool Handlers: Domain-specific handlers that implement telecom operations (e.g., call control, diagnostics, provisioning) as tools exposed to agents.
- Token Manager: Issues, validates, rotates, and scopes tokens used for authenticating and authorizing access to Qoder Cloud Agents and internal services.
- Admin Module: Provides configuration management, monitoring, and operational controls for the integration layer, including templates and policy definitions.

Key responsibilities and relationships are illustrated in the class diagram below.

```mermaid
classDiagram
class AgentDuetSDKAdapter {
+callAgent(request) Response
+streamEvents(sessionId) Stream
+healthCheck() Status
}
class IdentitySessionMapper {
+mapToSession(identity) Session
+getSessionContext(sessionId) Context
+updateState(sessionId, state) void
}
class ForwardClient {
+forward(request) Result
+retryOnError(result) bool
+timeoutHandler(timeoutMs) void
}
class ToolHandlers {
+handleCallControl(params) Result
+handleDiagnostics(params) Result
+handleProvisioning(params) Result
}
class TokenManager {
+issueToken(scope) Token
+validateToken(token) bool
+rotateTokens() void
}
class AdminModule {
+configureTemplates(config) void
+monitorHealth() Metrics
+managePolicies(policies) void
}
AgentDuetSDKAdapter --> ForwardClient : "uses"
ToolHandlers --> AgentDuetSDKAdapter : "invokes"
IdentitySessionMapper --> ToolHandlers : "provides context"
AdminModule --> TokenManager : "manages"
AdminModule --> AgentDuetSDKAdapter : "configures"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Architecture Overview
The system follows these architectural patterns:
- Service-Oriented Architecture: Each component is a discrete service with well-defined interfaces (API endpoints, SDK adapters, tool handlers).
- Event-Driven Communication via SSE: Real-time updates from AI agents are streamed to clients through SSE endpoints.
- Token-Based Authentication: All inter-service and external calls are secured using scoped tokens managed by the Token Manager.
- Template-Based Configuration: Operational behavior is driven by templates managed via the Admin Module.

System boundaries:
- External boundary: Telecom systems and clients connect to the Backend Server.
- Internal boundary: Backend Server orchestrates identity mapping, tool execution, and forwarding to the AgentDuet SDK Adapter.
- AI boundary: Qoder Cloud Agents execute AI workloads; the adapter abstracts SDK specifics.

```mermaid
sequenceDiagram
participant Client as "Client App"
participant API as "API Gateway & SSE"
participant Auth as "Identity & Session Mapper"
participant TH as "Tool Handlers"
participant FC as "Forward Client"
participant AD as "AgentDuet SDK Adapter"
participant CA as "Qoder Cloud Agents"
Client->>API : "POST /api/call-control"
API->>Auth : "Map identity to session"
Auth-->>API : "Session context"
API->>TH : "Dispatch tool handler"
TH->>FC : "Forward request"
FC->>AD : "Invoke SDK call"
AD->>CA : "Execute AI task"
CA-->>AD : "Stream events"
AD-->>FC : "Aggregated results"
FC-->>TH : "Result"
TH-->>API : "Final response"
API-->>Client : "SSE stream of updates"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Detailed Component Analysis

### AgentDuet SDK Adapter
- Purpose: Encapsulates communication with Qoder Cloud Agents via the AgentDuet SDK, normalizing method calls and streaming responses.
- Key behaviors:
  - Invokes agent functions with typed payloads.
  - Streams real-time events back to the integration layer.
  - Handles connection lifecycle and error propagation.

```mermaid
flowchart TD
Start(["SDK Call Entry"]) --> Prepare["Prepare SDK Request<br/>Attach session & tokens"]
Prepare --> Invoke["Invoke Agent Function"]
Invoke --> Stream{"Streaming Events?"}
Stream --> |Yes| Forward["Forward Events to Forward Client"]
Stream --> |No| Aggregate["Aggregate Single Response"]
Forward --> Return["Return Stream Handle"]
Aggregate --> Return
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Identity & Session Mapper
- Purpose: Resolves telecom identities to agent sessions and maintains contextual state required for consistent AI interactions.
- Key behaviors:
  - Maps caller/trunk/tenant to a unique session identifier.
  - Persists and retrieves session context.
  - Updates state based on tool outcomes and agent feedback.

```mermaid
flowchart TD
Enter(["Identity Received"]) --> Resolve["Resolve Identity to Session"]
Resolve --> Exists{"Session Exists?"}
Exists --> |Yes| Load["Load Session Context"]
Exists --> |No| Create["Create New Session"]
Load --> Update["Update State if Needed"]
Create --> Update
Update --> Exit(["Return Session Context"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Forward Client
- Purpose: Provides robust forwarding to the AgentDuet SDK Adapter with retry, timeout, and circuit-breaking capabilities.
- Key behaviors:
  - Serializes requests and deserializes responses.
  - Implements retry policies and exponential backoff.
  - Enforces timeouts and propagates errors upstream.

```mermaid
flowchart TD
Start(["Forward Request"]) --> CheckTimeout["Check Timeout"]
CheckTimeout --> Timeout{"Timed Out?"}
Timeout --> |Yes| Fail["Fail Fast with Timeout Error"]
Timeout --> |No| Send["Send to AgentDuet SDK Adapter"]
Send --> Resp{"Response OK?"}
Resp --> |No| Retry["Retry with Backoff"]
Retry --> MaxRetries{"Max Retries Exceeded?"}
MaxRetries --> |Yes| Fail
MaxRetries --> |No| Send
Resp --> |Yes| Return["Return Result"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Tool Handlers
- Purpose: Implement domain-specific telecom operations as tools callable by AI agents.
- Key behaviors:
  - Validate inputs and enforce policies.
  - Interact with telecom systems or internal services.
  - Emit telemetry and audit logs.

```mermaid
flowchart TD
In(["Tool Invocation"]) --> Validate["Validate Parameters"]
Validate --> Policy{"Policy Allowed?"}
Policy --> |No| Deny["Deny Request"]
Policy --> |Yes| Execute["Execute Telecom Operation"]
Execute --> Log["Log Telemetry & Audit"]
Log --> Out(["Return Result"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Token Manager
- Purpose: Manages lifecycle and scoping of tokens for secure access to Qoder Cloud Agents and internal services.
- Key behaviors:
  - Issue short-lived, scoped tokens.
  - Validate tokens at each hop.
  - Rotate secrets and manage expiration.

```mermaid
flowchart TD
Req(["Token Request"]) --> Scope["Determine Scope & TTL"]
Scope --> Issue["Issue Token"]
Issue --> Store["Store Metadata"]
Store --> Use["Use Token in Requests"]
Use --> Validate["Validate on Access"]
Validate --> Expired{"Expired?"}
Expired --> |Yes| Rotate["Rotate & Re-issue"]
Expired --> |No| Continue["Continue Access"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

### Admin Module
- Purpose: Provides operational controls for configuration, monitoring, and policy management.
- Key behaviors:
  - Manage template-based configurations.
  - Monitor health and performance metrics.
  - Apply and version policies across environments.

```mermaid
flowchart TD
AdminStart(["Admin Action"]) --> Type{"Action Type"}
Type --> |Configure| Templates["Manage Templates"]
Type --> |Monitor| Health["Collect Health & Metrics"]
Type --> |Policy| Policies["Apply Policies"]
Templates --> Persist["Persist Config"]
Health --> Report["Report Dashboard"]
Policies --> Enforce["Enforce Across Services"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Dependency Analysis
The integration layer depends on:
- Telecom systems for inbound events and call control.
- Qoder Cloud Agents for AI execution via the AgentDuet SDK Adapter.
- Token Manager for secure authorization across all hops.
- Admin Module for configuration and operational oversight.

```mermaid
graph LR
Telecom["Telecom Systems"] --> API["API Gateway & SSE"]
API --> Auth["Identity & Session Mapper"]
API --> TH["Tool Handlers"]
TH --> FC["Forward Client"]
FC --> AD["AgentDuet SDK Adapter"]
AD --> CA["Qoder Cloud Agents"]
ADM["Admin Module"] --> TM["Token Manager"]
ADM --> API
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Performance Considerations
- Concurrency: Scale API Gateway and SSE endpoints horizontally to handle high-throughput telecom traffic.
- Streaming: Prefer SSE for low-latency updates from AI agents; buffer selectively to avoid overwhelming clients.
- Caching: Cache frequently accessed session contexts and template configurations to reduce latency.
- Timeouts & Backpressure: Configure strict timeouts and backpressure mechanisms in Forward Client to protect downstream AI runtime.
- Observability: Instrument all components with metrics, tracing, and structured logging for proactive performance tuning.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Authentication failures: Verify token scope, expiration, and rotation policies; ensure Token Manager is healthy.
- SSE disconnections: Check network stability and server-side SSE endpoint health; implement client-side reconnect logic.
- Agent invocation errors: Inspect Forward Client retry logs and timeouts; validate AgentDuet SDK Adapter connectivity.
- Session mismatches: Confirm Identity & Session Mapper mappings and ensure consistent identity resolution across hops.
- Configuration drift: Use Admin Module to compare deployed templates against desired state and reconcile differences.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:1-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L1-L200)

## Conclusion
The B3Networks Qoder Integration system provides a robust, scalable bridge between telecom communications and AI-powered agents. By separating concerns across clearly defined components and leveraging established architectural patterns—service orientation, event-driven communication, token-based security, and template-driven configuration—the system ensures reliability, maintainability, and extensibility. The current design supports real-time streaming and operational control, positioning the platform for future enhancements such as multi-region deployments and advanced policy enforcement.

[No sources needed since this section summarizes without analyzing specific files]
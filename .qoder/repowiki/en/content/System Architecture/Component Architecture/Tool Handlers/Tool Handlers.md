# Tool Handlers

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
This document explains the Tool Handlers component within the B3Networks integration with Qoder Cloud Agents. It focuses on how custom business logic is executed, how tools are defined and validated, how results are processed, and how tools integrate with business APIs, MCP services, and AgentDuet session actions. It also covers tool discovery and registration patterns, asynchronous execution, error propagation, and security considerations for external service access.

The content is derived from the provided architecture guide and does not assume any additional implementation files beyond what is described there.

## Project Structure
At a high level, the Backend Server hosts the Tool Handlers alongside other integration components such as the Forward Client, Token Manager, Admin Module, and AgentDuet SDK Adapter. The Tool Handlers execute custom tools declared in Templates and interact with:
- B3Networks internal APIs (Orders, CRM, etc.)
- AgentDuet session actions
- Qoder Cloud Agents via the Forward API
- Business MCP Services through the MCP Connector

```mermaid
graph TB
subgraph "Backend Server"
AD["AgentDuet SDK Adapter"]
FWD["Forward Client"]
TH["Tool Handlers"]
TM["Token Manager"]
ADM["Admin Module"]
end
subgraph "Qoder Cloud Agents"
AG["Agent Loop<br/>Planning · Tools · Validation"]
MCP["MCP Connector"]
end
subgraph "External Systems"
BUS["B3 Business Systems<br/>Orders · CRM · Internal APIs"]
MCP_SRV["Business MCP Services<br/>HTTPS Endpoint"]
end
TH --> BUS
TH --> AD
TH --> FWD
AG --> MCP
MCP --> MCP_SRV
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Core Components
- Tool Handlers: Execute custom tools declared in Templates; call B3Networks internal APIs and AgentDuet session actions.
- Forward Client: Manages sessions, event submission, SSE consumption, and retry backoff to Qoder Cloud Agents.
- AgentDuet SDK Adapter: Handles inbound sessions, text replies, and audio relay.
- Token Manager: Issues Administrator SAT and Identity SAT using the SA Key.
- Admin Module: Maintains Templates, Identities, and usage data.
- MCP Connector: Connects agents to MCP services with credentials supplied by a Vault.

Key responsibilities relevant to Tool Handlers:
- Receive `agent.custom_tool_use` events from Qoder Cloud Agents.
- Validate inputs against tool schemas.
- Call business APIs or AgentDuet session actions.
- Return `user.custom_tool_result` events with structured content.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Architecture Overview
The Tool Handlers operate inside the Backend Server and bridge the agent runtime (Qoder Cloud Agents) with B3Networks systems. Custom tools are declared in Templates with JSON schemas that define parameters and required fields. When an agent decides to use a tool, it emits an `agent.custom_tool_use` event containing the tool name and input payload. The Backend Server’s Tool Handlers validate the input, perform the requested operation, and emit a `user.custom_tool_result` event carrying the result.

```mermaid
sequenceDiagram
participant CA as "Qoder Cloud Agents"
participant FWD as "Forward Client"
participant TH as "Tool Handlers"
participant API as "B3 Business APIs"
participant AD as "AgentDuet SDK Adapter"
CA->>FWD : "agent.custom_tool_use {name, input}"
FWD-->>TH : "Dispatch tool by name"
TH->>TH : "Validate input against schema"
alt "Call business API"
TH->>API : "Invoke internal API"
API-->>TH : "Response"
else "AgentDuet action"
TH->>AD : "Perform session action"
AD-->>TH : "Action result"
end
TH->>FWD : "user.custom_tool_result {content}"
FWD-->>CA : "Deliver result event"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:170-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L200)

## Detailed Component Analysis

### Tool Definition Schema
Tools are declared in Templates with a JSON schema describing the input object, properties, types, and required fields. For example, a `lookup_order` tool defines an object with a string `order_id` property marked as required. This schema enables parameter validation before invoking business logic.

- Tool declaration includes:
  - type: custom
  - name: unique identifier
  - description: human-readable explanation
  - input_schema: JSON Schema defining parameters and constraints

Validation occurs in Tool Handlers prior to executing business logic, ensuring only well-formed requests reach downstream systems.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-179](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L179)

### Parameter Validation Flow
The validation flow ensures that incoming tool calls match the declared schema. If validation fails, the Tool Handler should return an error result rather than calling business APIs.

```mermaid
flowchart TD
Start(["Receive agent.custom_tool_use"]) --> Parse["Parse tool name and input"]
Parse --> Validate["Validate input against tool schema"]
Validate --> Valid{"Input valid?"}
Valid --> |No| Error["Return error content in user.custom_tool_result"]
Valid --> |Yes| Dispatch["Dispatch to appropriate handler"]
Dispatch --> End(["Emit user.custom_tool_result"])
Error --> End
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:170-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L200)

### Result Processing and Event Emission
After successful execution, Tool Handlers produce a `user.custom_tool_result` event. The result content is typically structured text (for example, JSON-encoded status), which the agent can parse and present to users.

- Event structure includes:
  - type: user.custom_tool_result
  - custom_tool_use_id: correlation ID linking to the original tool call
  - content: array of content items (e.g., text)

This pattern supports consistent tracing and auditing across the system.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:187-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L187-L194)

### Integration with Business APIs
Tool Handlers call B3Networks internal APIs (Orders, CRM, etc.) to fulfill tool requests. They must handle authentication, retries, timeouts, and error mapping. Results are normalized into the expected content format for the agent.

Best practices:
- Use short-lived tokens where applicable.
- Enforce least privilege per tool.
- Log audit events around tool execution.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Integration with AgentDuet Session Actions
Some tools trigger AgentDuet session actions (for example, initiating outreach). Tool Handlers coordinate with the AgentDuet SDK Adapter to perform these actions and report outcomes back to the agent.

Operational notes:
- Ensure idempotency for outbound actions.
- Correlate actions with session IDs.
- Provide clear error messages when actions fail.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### MCP Service Connectivity
Business MCP services are accessed directly by Cloud Agents through the MCP Connector, with credentials supplied by a Vault. While Tool Handlers primarily execute custom tools, MCP toolsets can be configured with permission policies (for example, always_ask) to control when agents may invoke MCP tools.

Security implications:
- MCP tool permissions are enforced at the agent runtime.
- Credentials are managed centrally and rotated as needed.
- Audit hooks can capture MCP tool usage.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:137-168](file://B3Networks%20Qoder%20Integration%20Architecture.html#L137-L168)

### Asynchronous Operations
Long-running operations should be modeled as background work initiated by Tool Handlers, with progress or completion communicated via subsequent events. The Forward Client consumes SSE events from Qoder Cloud Agents, enabling streaming updates and retry backoff.

Recommendations:
- Emit intermediate status events when feasible.
- Use correlation IDs to link related events.
- Implement exponential backoff for retries.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Error Propagation
Errors from business APIs or AgentDuet actions should be propagated back to the agent as structured content within `user.custom_tool_result`. Include actionable details (error codes, messages) while avoiding sensitive information.

Guidelines:
- Normalize errors into a consistent format.
- Preserve correlation IDs for traceability.
- Avoid exposing internal stack traces to agents.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:187-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L187-L194)

### Tool Discovery and Registration
Tools are discovered via Template definitions. Each tool is registered by declaring its schema and metadata in the Template. The Backend Server uses these declarations to route incoming `agent.custom_tool_use` events to the appropriate handler.

Considerations:
- Maintain a registry mapping tool names to handler implementations.
- Validate tool declarations at startup or deployment time.
- Version tools to support backward compatibility.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-179](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L179)

### Security Considerations for External Service Access
- Authentication: Use short-lived Administrator SAT and Identity SAT issued by the Token Manager.
- Authorization: Apply least-privilege scopes per tool and identity.
- Secrets Management: Store SA Keys and MCP credentials in a secure secrets store or Vault.
- Auditing: Use hooks (UserPromptSubmit, PostToolUse, Stop) to collect audit data around tool usage.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Dependency Analysis
Tool Handlers depend on several components:
- Forward Client for event communication with Qoder Cloud Agents.
- AgentDuet SDK Adapter for telecom-related session actions.
- Business APIs for domain-specific operations.
- Token Manager for obtaining short-lived tokens.
- MCP Connector for direct MCP tool access by agents.

```mermaid
graph LR
TH["Tool Handlers"] --> FWD["Forward Client"]
TH --> AD["AgentDuet SDK Adapter"]
TH --> BUS["B3 Business APIs"]
TH --> TM["Token Manager"]
AG["Agent Loop"] --> MCP["MCP Connector"]
MCP --> MCP_SRV["Business MCP Services"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Performance Considerations
- Caching: Cache short-lived tokens and frequently accessed reference data where safe.
- Concurrency: Limit concurrent calls to external APIs to prevent overload.
- Timeouts: Set explicit timeouts for all external calls.
- Backpressure: Use queues or rate limiters for long-running tasks.
- Observability: Instrument tool execution with metrics and logs.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid tool input: Ensure the input matches the declared schema; return structured error content.
- Missing correlation ID: Verify that `custom_tool_use_id` is included in result events.
- Authentication failures: Check token issuance and scope configuration.
- MCP credential errors: Confirm Vault configuration and credential rotation.
- Event delivery failures: Inspect SSE consumption and retry backoff behavior.

Audit hooks (UserPromptSubmit, PostToolUse, Stop) can help trace tool usage and identify bottlenecks or failures.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:196-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L196-L200)

## Conclusion
The Tool Handlers component bridges Qoder Cloud Agents with B3Networks business systems and AgentDuet session actions. By defining tools with strict schemas, validating inputs, normalizing results, and integrating securely with MCP services and business APIs, the system enables reliable, auditable, and extensible custom tool execution. Proper error handling, asynchronous operation management, and security controls ensure robustness and compliance in production environments.

[No sources needed since this section summarizes without analyzing specific files]
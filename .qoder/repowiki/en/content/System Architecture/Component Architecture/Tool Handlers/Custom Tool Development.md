# Custom Tool Development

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
This document explains how to develop custom tools for the B3Networks Qoder Integration using Qoder Cloud Agents in Forward Mode. It covers:
- The tool definition schema used in Templates
- Parameter validation via JSON Schema
- Result processing patterns and structured content
- Implementing business logic handlers on the Backend Server
- Handling asynchronous operations through event streams
- Managing error propagation and observability with hooks
- Tool registration, discovery, and testing strategies

The guidance is grounded in the integration architecture and examples provided in the repository’s architecture guide.

## Project Structure
The repository contains a single architecture guide that describes the end-to-end system, including where custom tools are declared, how they are invoked, and how results are returned. There is no application source code in this workspace; all implementation details are described conceptually and through example payloads.

```mermaid
graph TB
A["Channels<br/>Telkomsel · WhatsApp"] --> B["AgentDuet"]
B --> C["Backend Server<br/>Integration Service"]
C --> D["Forward Client<br/>Sessions · SSE consumer"]
D --> E["Qoder Cloud Agents<br/>Forward API Gateway"]
E --> F["Agent Loop<br/>Planning · Tools · Validation"]
F --> G["Tool Handlers<br/>(Backend Server)"]
G --> H["Business Systems<br/>Orders · CRM · Internal APIs"]
E --> I["MCP Connector<br/>mcp_servers"]
I --> J["Business MCP Services"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Core Components
- Backend Server: Hosts Tool Handlers and integrates with AgentDuet and Qoder Cloud Agents.
- Forward Client: Manages sessions, submits events, consumes SSE streams, and handles retries.
- Qoder Cloud Agents: Runs the Agent Loop, which plans, routes tool calls, and validates results.
- Tool Handlers: Execute custom tools against internal APIs or AgentDuet session actions.
- MCP Connector: Enables direct agent calls to external MCP services configured in Templates.

Key responsibilities for custom tool development:
- Define tools in the Template with a name, description, and input_schema.
- Validate inputs using JSON Schema.
- Implement handler logic in the Backend Server.
- Return structured results as text content within user.custom_tool_result events.
- Use hooks for audit and observability around tool use.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Architecture Overview
Custom tools are declared in the Template and executed by the Backend Server when the Agent Loop requests them. The flow uses two primary event types:
- agent.custom_tool_use: Indicates the agent wants to call a custom tool.
- user.custom_tool_result: Returns the result back to the agent.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AD as "AgentDuet"
participant BS as "Backend Server"
participant FC as "Forward Client"
participant CA as "Qoder Cloud Agents"
participant AL as "Agent Loop"
participant TH as "Tool Handlers"
participant EXT as "External API / Business System"
Channel->>AD : Inbound message
AD->>BS : Session created
BS->>FC : Create session on Cloud Agents
FC-->>CA : HTTPS / SSE stream
CA-->>AL : agent.message / planning
AL->>CA : agent.custom_tool_use(name, input)
CA-->>BS : Event forwarded (SSE)
BS->>TH : Dispatch tool by name
TH->>EXT : Call business API / action
EXT-->>TH : Response data
TH-->>BS : Structured result
BS->>CA : user.custom_tool_result(content)
CA-->>AL : Continue reasoning with result
AL-->>BS : agent.message reply
BS-->>AD : Deliver reply to channel
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Detailed Component Analysis

### Tool Definition Schema
Tools are defined in the Template configuration. The schema includes:
- type: Must be "custom".
- name: Unique identifier for the tool.
- description: Human-readable explanation of what the tool does.
- input_schema: JSON Schema object describing required and optional parameters.

Validation rules:
- Required fields must be present in the input payload.
- Property types must match the schema definitions.
- Additional properties can be allowed or disallowed depending on schema configuration.

Example reference:
- See the custom tool definition example in the architecture guide.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-180](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L180)

### Parameter Validation Mechanisms
- Input validation is driven by the input_schema JSON Schema.
- The Backend Server should validate incoming inputs before executing business logic.
- If validation fails, return an informative error in the result content so the agent can retry or prompt the user.

Recommended approach:
- Parse and validate input against the schema.
- Normalize values (e.g., trim strings, coerce types).
- Enforce constraints (min/max length, pattern matching).
- Surface clear errors to the agent via structured content.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-180](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L180)

### Result Processing Patterns
Results are returned as part of a user.custom_tool_result event. The content field contains structured data, typically as text-encoded JSON.

Result structure highlights:
- events array containing one or more items.
- Each item has type set to "user.custom_tool_result".
- custom_tool_use_id links the result to the original request.
- content is an array of content objects; each has type "text" and a text field containing the serialized result.

Best practices:
- Serialize your result as compact JSON inside the text field.
- Include status, data, and error fields consistently.
- Keep payloads small to avoid latency and size limits.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:187-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L187-L194)

### Implementing Business Logic Handlers
Handlers run on the Backend Server and are responsible for:
- Receiving agent.custom_tool_use events from the SSE stream.
- Resolving the tool by name.
- Validating and transforming inputs.
- Calling internal APIs, business systems, or AgentDuet session actions.
- Returning structured results via user.custom_tool_result.

Implementation outline:
- Maintain a registry mapping tool names to handler functions.
- For each event, dispatch to the appropriate handler.
- Handle timeouts, retries, and circuit breakers for external calls.
- Log and instrument every step for observability.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Handling Asynchronous Operations
Long-running tasks should not block the event loop:
- Start background work (queue jobs, async workers).
- Immediately acknowledge receipt if needed.
- Emit intermediate progress events if supported by your workflow.
- Complete the tool call by returning the final result via user.custom_tool_result.

Considerations:
- Use idempotent operations where possible.
- Track job state with correlation IDs.
- Ensure eventual consistency and reconciliation.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Error Propagation
Errors should be surfaced clearly to the agent:
- Encode error details in the result content (status, message, code).
- Avoid leaking sensitive information.
- Use consistent error shapes across tools.
- Leverage hooks for auditing failed tool invocations.

Hook points relevant to tools:
- PostToolUse: Triggered after tool execution for audit collection.
- UserPromptSubmit and Stop: Useful for broader lifecycle auditing.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:196-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L196-L200)

### Tool Registration and Discovery
Registration:
- Declare tools in the Template under the tools section.
- Each tool entry includes type, name, description, and input_schema.

Discovery:
- The Agent Loop discovers available tools from the Template configuration.
- When the model decides to use a tool, it emits agent.custom_tool_use with the tool name and input.

Permissions and MCP tools:
- MCP tool permissions can be configured per toolset and tool.
- Vault credentials can be attached to MCP servers for secure access.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:137-159](file://B3Networks%20Qoder%20Integration%20Architecture.html#L137-L159)
- [B3Networks Qoder Integration Architecture.html:170-180](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L180)

### Testing Strategies
- Unit test handlers in isolation with mocked external APIs.
- Validate input_schema enforcement with positive and negative test cases.
- Simulate agent.custom_tool_use events and assert user.custom_tool_result outputs.
- Test error paths and recovery behavior.
- Use PAT or SA Key-based environments for integration tests against Qoder Cloud Agents.

Operational checks:
- Verify SSE connectivity and retry behavior.
- Confirm hook execution for audit trails.
- Monitor token lifetimes and refresh flows.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Dependency Analysis
Custom tools depend on:
- Template configuration for tool definitions and permissions.
- Backend Server runtime for handler execution.
- External business systems or MCP services for data and actions.
- Qoder Cloud Agents for orchestration and event routing.

```mermaid
graph LR
TPL["Template<br/>tool definitions"] --> REG["Tool Registry"]
REG --> HND["Handler Dispatcher"]
HND --> EX1["Internal API"]
HND --> EX2["Business System"]
HND --> MCP["MCP Services"]
HND --> RES["Structured Result"]
RES --> EVT["user.custom_tool_result"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Performance Considerations
- Minimize payload sizes for both input and result content.
- Cache frequently accessed data where safe.
- Use connection pooling and timeouts for external calls.
- Prefer streaming responses when possible.
- Batch operations to reduce network overhead.
- Instrument and monitor latency, error rates, and throughput.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Tool not found: Ensure the tool name matches the Template declaration exactly.
- Validation failures: Check input_schema and ensure required fields are present and correctly typed.
- Authentication errors: Verify SA Key, Administrator SAT, and Identity SAT scopes and lifetimes.
- SSE disconnects: Implement retry with exponential backoff and reconnect logic.
- Audit gaps: Confirm hooks are configured and running for PostToolUse and other lifecycle events.

Relevant references:
- Tool call event shape and fields.
- Tool result event shape and content structure.
- Hook configuration for audit collection.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:180-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L180-L200)

## Conclusion
Developing custom tools in the B3Networks Qoder Integration centers on defining robust tool schemas, validating inputs rigorously, implementing resilient handlers, and returning structured results through well-defined events. By leveraging the Template-driven registration model, SSE-based event flow, and hooks for observability, you can build reliable, auditable tools that integrate seamlessly with Qoder Cloud Agents and your business systems.

[No sources needed since this section summarizes without analyzing specific files]
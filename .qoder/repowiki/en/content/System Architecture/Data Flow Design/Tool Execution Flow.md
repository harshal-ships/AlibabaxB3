# Tool Execution Flow

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks Qoder Integration Architecture.html)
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
10. [Appendices](#appendices)

## Introduction
This document explains the end-to-end Tool Execution Flow for the B3Networks integration with Qoder Cloud Agents. It covers how tools are discovered, invoked, and executed within the agent runtime, focusing on the Agent Loop → Tool Handler → Business API → Result Processing path. It also documents the tool handler architecture, parameter validation, authentication mechanisms for business APIs, result processing patterns, custom tool development guidance, error handling strategies, security considerations, MCP service relationships, data transformation processes, and monitoring capabilities.

The information is derived from the provided integration architecture documentation, which describes a Forward Mode deployment where:
- Channels reach Qoder Cloud Agents through AgentDuet and the Backend Server.
- The Backend Server hosts integration components such as the AgentDuet SDK adapter, identity/session mapping, forward client, token manager, admin module, and tool handlers.
- Qoder Cloud Agents provide the managed agent runtime, including the Agent Loop, model catalog, sessions/events, managed sandbox, MCP connector, usage aggregation, and policies/vault.

## Project Structure
The repository contains a single architectural guide that defines the system boundaries, component responsibilities, and event flows relevant to tool execution. There are no executable source files in this workspace; therefore, this documentation synthesizes the architectural description into an implementation-oriented guide.

```mermaid
graph TB
subgraph "Channels"
A["Telkomsel Network"]
B["WhatsApp"]
end
subgraph "AgentDuet and B3 Resources"
C["AgentDuet<br/>Telecom Layer"]
D["Mapping Store<br/>external_id ➜ identity_id<br/>conversation ➜ session_id"]
E["B3 Business Systems<br/>Orders · CRM · Internal APIs"]
F["Secrets Store<br/>SA Key"]
G["Business MCP Services<br/>HTTPS Endpoint<br/>Streamable HTTP"]
end
subgraph "Backend Server"
H["AgentDuet SDK Adapter"]
I["Identity and Session Mapper"]
J["Forward Client<br/>Sessions · SSE consumer · Retry backoff"]
K["Tool Handlers<br/>Business APIs · AgentDuet session actions"]
L["Token Manager<br/>Administrator SAT · Identity SAT"]
M["Admin Module<br/>Templates · Identities · Usage"]
end
subgraph "Qoder Cloud Agents"
N["Forward API Gateway"]
O["Realtime API (Beta)"]
P["Forward Layer<br/>Template + Identity Config"]
Q["Agent Loop<br/>Planning · Tools · Validation"]
R["Model Catalog"]
S["Sessions and Events<br/>State · Trace · Usage"]
T["Managed Sandbox"]
U["MCP Connector<br/>Credentials from Vault"]
V["Usage Aggregation"]
W["Policies · Vault<br/>Tool permissions · Credentials"]
end
A --> C
B --> C
C --> H
H --> I
I --> J
J --> N
J --> O
J --> K
K --> E
K --> G
L --> N
M --> N
N --> Q
Q --> U
Q --> S
Q --> T
U --> G
W --> Q
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Core Components
This section maps the key components involved in the tool execution flow and their responsibilities.

- Agent Loop (Qoder): Planning, tool routing, and result validation. It decides when to call tools, validates outputs, and continues reasoning or returns results to the user.
- Tool Handlers (Backend Server): Custom tool execution for B3Networks internal APIs and AgentDuet session actions. They receive tool use events from the agent runtime, validate parameters, authenticate calls, invoke business systems or MCP services, and return structured results.
- Forward Client (Backend Server): Manages sessions, consumes SSE events, and handles retries/backoff. It bridges the Backend Server and Qoder Cloud Agents.
- Token Manager (Backend Server): Retrieves SA Key from secrets store and issues Administrator SAT and Identity SAT tokens for administrative and per-user operations.
- MCP Connector (Qoder): Directly calls MCP services configured via mcp_servers, using credentials supplied by a Vault.
- Policies and Vault (Qoder): Enforce tool permissions and manage credentials used by tools and MCP services.
- Sessions and Events (Qoder): Maintain state, trace tool invocations, and aggregate usage.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Architecture Overview
The tool execution flow spans two environments:
- Qoder Cloud Agents host the Agent Loop, MCP Connector, and policy enforcement.
- Backend Server hosts Tool Handlers, Forward Client, Token Manager, and Admin Module.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AgentDuet as "AgentDuet"
participant Backend as "Backend Server"
participant Forward as "Forward Client"
participant Gateway as "Forward API Gateway"
participant AgentLoop as "Agent Loop"
participant ToolHandler as "Tool Handler"
participant BizAPI as "Business API / MCP Service"
participant Vault as "Vault / Secrets"
Channel->>AgentDuet : Inbound message
AgentDuet->>Backend : Session mapped via Identity/Session Mapper
Backend->>Gateway : Create/attach session (Identity SAT)
Gateway-->>AgentLoop : user.message
AgentLoop->>AgentLoop : Plan and select tool
AgentLoop->>Gateway : agent.custom_tool_use
Gateway-->>Forward : Event stream
Forward->>ToolHandler : Dispatch tool by name
ToolHandler->>Vault : Resolve credentials/policy
ToolHandler->>BizAPI : Validate params and call API/MCP
BizAPI-->>ToolHandler : Structured result
ToolHandler->>Gateway : user.custom_tool_result
Gateway-->>AgentLoop : Result content
AgentLoop->>Gateway : agent.message (final reply)
Gateway-->>AgentDuet : Reply delivered to channel
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Detailed Component Analysis

### Agent Loop
Responsibilities:
- Planning: Determine whether a task requires tool invocation.
- Tool Routing: Select the appropriate tool based on declared schemas and permissions.
- Validation: Ensure tool inputs conform to schemas and policies before dispatching.

Key behaviors:
- Uses templates to configure models, system prompts, tools, MCP servers, and skills.
- Integrates with policies and vaults to enforce tool permissions and credential access.
- Emits tool use events and consumes tool result events.

```mermaid
flowchart TD
Start(["Agent Loop Entry"]) --> Plan["Plan next action"]
Plan --> NeedsTool{"Needs tool?"}
NeedsTool --> |No| Respond["Generate response"]
NeedsTool --> |Yes| SelectTool["Select tool by schema and policy"]
SelectTool --> ValidateInput["Validate input against schema"]
ValidateInput --> Valid{"Valid?"}
Valid --> |No| PromptUser["Ask for clarification or correction"]
Valid --> |Yes| EmitEvent["Emit agent.custom_tool_use"]
EmitEvent --> AwaitResult["Await user.custom_tool_result"]
AwaitResult --> ProcessResult["Process and validate result"]
ProcessResult --> Continue["Continue planning or respond"]
Respond --> End(["Exit"])
Continue --> End
PromptUser --> Plan
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Tool Handler Architecture
Responsibilities:
- Receive tool use events from the agent runtime via the Forward Client.
- Map tool names to handler implementations.
- Validate parameters against declared schemas.
- Authenticate and authorize calls using tokens and policies.
- Invoke business APIs or MCP services.
- Transform results into the expected format for the agent runtime.
- Emit tool result events back to the agent loop.

Implementation patterns:
- Handler registry keyed by tool name.
- Parameter validators per tool schema.
- Authentication layer integrating with Token Manager and Vault.
- Result transformers to normalize responses.

```mermaid
classDiagram
class ToolRegistry {
+register(name, handler)
+resolve(name) Handler
}
class ParameterValidator {
+validate(schema, input) bool
+errors() list
}
class AuthLayer {
+authenticate(tool, identity) bool
+getCredentials(vault_ref) dict
}
class BusinessAPIClient {
+call(endpoint, payload, headers) Response
}
class MCPClient {
+call(server, method, params) Response
}
class ResultTransformer {
+transform(raw) NormalizedResult
}
class ToolHandler {
-registry ToolRegistry
-validator ParameterValidator
-auth AuthLayer
-api BusinessAPIClient
-mcp MCPClient
-transformer ResultTransformer
+execute(tool_name, input) NormalizedResult
}
ToolHandler --> ToolRegistry : "uses"
ToolHandler --> ParameterValidator : "uses"
ToolHandler --> AuthLayer : "uses"
ToolHandler --> BusinessAPIClient : "calls"
ToolHandler --> MCPClient : "calls"
ToolHandler --> ResultTransformer : "uses"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

### Parameter Validation
Validation strategy:
- Use JSON Schema definitions declared in tool configurations.
- Enforce required fields and types at the handler level.
- Return clear validation errors to the agent loop for user feedback.

Example schema reference:
- Tool definition includes type, name, description, and input_schema with properties and required fields.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-180](file://B3Networks Qoder Integration Architecture.html#L170-L180)

### Authentication Mechanisms for Business APIs
Authentication layers:
- SA Key stored in a secrets store chosen by B3Networks.
- Token Manager issues:
  - Administrator SAT for Templates, Identities, and Usage.
  - Identity SAT scoped to a specific end user’s sessions, configuration, and Vaults.
- Forward Client uses Identity SAT for session requests.
- MCP Connector retrieves credentials from Vault for MCP services.

Security considerations:
- Short-lived tokens reduce exposure risk.
- Scoped tokens limit access to necessary resources.
- Vault-backed credentials isolate sensitive values from code and logs.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-170](file://B3Networks Qoder Integration Architecture.html#L120-L170)

### Result Processing Patterns
Patterns:
- Tool handlers transform raw API/MCP responses into normalized structures.
- Results are emitted as user.custom_tool_result events containing text or structured content.
- The agent loop validates and integrates results into subsequent planning steps.

Data transformation:
- Normalize status codes, payloads, and error messages.
- Sanitize sensitive data before returning to the agent loop.
- Attach metadata for tracing and auditing.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:180-200](file://B3Networks Qoder Integration Architecture.html#L180-L200)

### Relationship Between Tools and MCP Services
Relationships:
- Tools can be implemented as direct calls to business APIs or as wrappers around MCP services.
- MCP services are configured via mcp_servers and accessed through the MCP Connector.
- Tool permissions and policies control whether MCP tools require explicit approval (e.g., always_ask).

Configuration references:
- mcp_servers configuration defines endpoints for MCP services.
- toolsets define MCP toolset bindings and permission policies.
- Vault credentials supply OAuth tokens for MCP services.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:137-168](file://B3Networks Qoder Integration Architecture.html#L137-L168)

### Monitoring Capabilities for Tool Execution
Monitoring and observability:
- Sessions and Events maintain state, trace tool invocations, and aggregate usage.
- Hooks allow external audit collectors to run at key lifecycle points (e.g., UserPromptSubmit, PostToolUse, Stop).
- Usage Aggregation provides metrics by Template and Identity.

Operational practices:
- Instrument tool handlers with structured logging.
- Correlate tool invocations with session IDs and trace IDs.
- Export metrics to centralized observability platforms.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:196-200](file://B3Networks Qoder Integration Architecture.html#L196-L200)

## Dependency Analysis
The tool execution flow depends on several subsystems:
- Agent Loop depends on policies, vaults, and MCP connector for tool discovery and execution.
- Tool Handlers depend on Token Manager, Vault, and business systems/MCP services.
- Forward Client depends on Forward API Gateway and Realtime API for event streaming.
- MCP Connector depends on Vault for credentials and mcp_servers for endpoints.

```mermaid
graph LR
AgentLoop["Agent Loop"] --> Policies["Policies"]
AgentLoop --> Vault["Vault"]
AgentLoop --> MCPConnector["MCP Connector"]
ToolHandler["Tool Handler"] --> TokenManager["Token Manager"]
ToolHandler --> Vault
ToolHandler --> BizAPI["Business API"]
ToolHandler --> MCPService["MCP Service"]
ForwardClient["Forward Client"] --> Gateway["Forward API Gateway"]
ForwardClient --> RealtimeAPI["Realtime API"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Performance Considerations
Recommendations:
- Cache short-lived tokens near expiration to reduce token issuance overhead.
- Implement retry with exponential backoff for transient failures in business APIs and MCP services.
- Use connection pooling for HTTP clients calling business APIs.
- Batch non-critical tool results when possible to reduce event volume.
- Monitor latency and error rates per tool and integrate alerts.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Parameter validation failures:
  - Verify tool input_schema and ensure required fields are present and correctly typed.
  - Return detailed validation errors to the agent loop for user feedback.
- Authentication errors:
  - Check SA Key validity and rotation schedule.
  - Confirm Administrator SAT and Identity SAT scopes match requested operations.
  - Validate Vault credentials for MCP services and refresh tokens as needed.
- Tool execution timeouts:
  - Tune timeouts per tool based on business API SLAs.
  - Implement circuit breakers for failing dependencies.
- Result processing errors:
  - Normalize error responses and include actionable details.
  - Log correlation IDs for tracing across components.

Operational checks:
- Inspect Sessions and Events for tool invocation traces.
- Review hooks output for audit collector logs.
- Validate policy configurations for MCP tools requiring approval.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks Qoder Integration Architecture.html#L120-L200)

## Conclusion
The Tool Execution Flow integrates the Agent Loop, Tool Handlers, Business APIs, and MCP services within a secure, observable architecture. The Backend Server centralizes custom tool execution and authentication, while Qoder Cloud Agents provide the managed runtime for planning, validation, and event-driven orchestration. By adhering to strict parameter validation, scoped authentication, and robust result processing, the system ensures reliable and auditable tool usage across multi-user sessions.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Custom Tool Development Examples
Guidance:
- Define tool schemas with clear descriptions and required parameters.
- Implement handlers that validate inputs, authenticate calls, and transform results.
- Register tools in templates and configure permissions via policies.
- Test with mock business APIs and MCP services before production deployment.

References:
- Tool definition structure and input_schema examples.
- Tool call event and tool result event formats.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-200](file://B3Networks Qoder Integration Architecture.html#L170-L200)

### Security Considerations
Best practices:
- Store SA Keys in a secure secrets store and rotate regularly.
- Use short-lived tokens with minimal scopes.
- Enforce tool permissions via policies and require explicit approval for sensitive operations.
- Isolate credentials in Vault and avoid hardcoding secrets.
- Audit tool usage via hooks and centralized logging.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-170](file://B3Networks Qoder Integration Architecture.html#L120-L170)
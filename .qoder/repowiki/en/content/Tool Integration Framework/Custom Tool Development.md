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
10. [Appendices](#appendices)

## Introduction
This document explains how to develop custom tools within the B3Networks Qoder Integration framework. It focuses on the tool handler architecture, function schema definitions, parameter validation patterns, registration and lifecycle management, execution context, error handling strategies, response formatting, security considerations, input sanitization, output validation, step-by-step development guidance, testing approaches, deployment practices, performance optimization techniques, and debugging methods. The content is derived from the provided integration architecture documentation.

## Project Structure
The repository contains a single architectural guide that describes the end-to-end integration between B3Networks’ Backend Server and Qoder Cloud Agents. The key areas relevant to custom tool development are:
- Backend Server components (AgentDuet SDK Adapter, Identity and Session Mapper, Forward Client, Tool Handlers, Token Manager, Admin Module)
- Qoder Cloud Agents runtime (Forward API Gateway, Agent Loop, MCP Connector, Vault)
- Event-driven tool invocation and result reporting via SSE

```mermaid
graph TB
subgraph "Backend Server"
AD["AgentDuet SDK Adapter"]
MAP["Identity and Session Mapper"]
FC["Forward Client"]
TH["Tool Handlers"]
TM["Token Manager"]
AM["Admin Module"]
end
subgraph "Qoder Cloud Agents"
FAPI["Forward API Gateway"]
AL["Agent Loop"]
MCP["MCP Connector"]
VAULT["Vault"]
end
CH["Channels"] --> AD
AD --> MAP
MAP --> FC
FC --> FAPI
FAPI --> AL
AL --> TH
TH --> |Business APIs| BIZ["B3 Business Systems"]
AL --> MCP
MCP --> VAULT
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

## Core Components
- Tool Handlers: Execute custom business logic and session actions in the Backend Server. They receive tool calls from the Agent Loop and return results back through the Forward Client.
- Forward Client: Submits events to the Forward API and consumes SSE streams; it also handles retry/backoff for robustness.
- Identity and Session Mapper: Maps external identifiers to identity_id and conversation to session_id, providing the execution context for tool handlers.
- Token Manager: Issues Administrator SAT and Identity SAT tokens used by the Backend Server to authenticate with Qoder Cloud Agents.
- MCP Connector and Vault: Provide secure access to business systems via MCP servers with credentials managed in a Vault.

Key responsibilities for custom tool developers:
- Define tool schemas and permissions in the Template.
- Implement tool handlers to process inputs, call business systems, and format outputs.
- Ensure proper error handling and observability hooks.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

## Architecture Overview
Custom tools are declared in the Template and executed by the Agent Loop. When a tool is invoked:
1. The Agent Loop emits an agent.custom_tool_use event with tool name and input parameters.
2. The Backend Server’s Tool Handler executes the business logic.
3. The Forward Client posts a user.custom_tool_result event containing the formatted result.
4. The Agent Loop resumes the session and continues processing.

```mermaid
sequenceDiagram
participant User as "User"
participant Channels as "Channels"
participant AD as "AgentDuet SDK Adapter"
participant FC as "Forward Client"
participant FAPI as "Forward API Gateway"
participant AL as "Agent Loop"
participant TH as "Tool Handlers"
participant BIZ as "B3 Business Systems"
User->>Channels : Message
Channels->>AD : Inbound message
AD->>FC : user.message
FC->>FAPI : POST /api/v1/forward
FAPI->>AL : agent.custom_tool_use(name, input)
AL->>TH : lookup_order(order_id)
TH->>BIZ : Query order status
BIZ-->>TH : Order data
TH->>FC : user.custom_tool_result(content)
FC->>FAPI : POST events
FAPI->>AL : Resume session
AL-->>User : agent.message (reply)
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

## Detailed Component Analysis

### Tool Handler Architecture
- Purpose: Encapsulate business logic for custom tools such as order lookups or account updates.
- Inputs: Received from the Agent Loop via agent.custom_tool_use events, including tool name and structured input parameters.
- Outputs: Formatted into user.custom_tool_result events with content suitable for the Agent Loop to render.

Implementation guidelines:
- Validate and sanitize all inputs before use.
- Use the Identity and Session Mapper to resolve identity_id and session_id for context.
- Call business systems securely using appropriate authentication (e.g., via MCP Connector and Vault).
- Handle errors gracefully and map them to meaningful messages.

```mermaid
flowchart TD
Start(["Tool Handler Entry"]) --> ParseInput["Parse and validate input"]
ParseInput --> Valid{"Input valid?"}
Valid --> |No| ErrInvalid["Return validation error"]
Valid --> |Yes| ResolveCtx["Resolve identity_id/session_id"]
ResolveCtx --> CallBiz["Call business system"]
CallBiz --> BizOK{"Business call success?"}
BizOK --> |No| ErrBiz["Map to user-friendly error"]
BizOK --> |Yes| FormatOut["Format result content"]
FormatOut --> PostResult["Post user.custom_tool_result"]
PostResult --> End(["Exit"])
ErrInvalid --> End
ErrBiz --> End
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

### Function Schema Definitions and Parameter Validation
- Tools are declared with a JSON schema describing the input structure, properties, types, and required fields.
- Example pattern: An object with typed properties and a required list ensures strict validation at the boundary.
- Validation strategy: Enforce type checks, presence of required fields, and constraints (e.g., length, format) before invoking business logic.

Best practices:
- Keep schemas minimal and explicit.
- Use enums where applicable to constrain values.
- Add descriptive titles and descriptions for discoverability.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-179](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L179)

### Tool Registration Process
- Tools are registered in the Template configuration under tool declarations.
- Each tool includes metadata (name, description) and an input_schema.
- Permissions can be configured per tool to control when user confirmation is required.

Steps:
1. Define the tool declaration with name, description, and input_schema.
2. Configure permission policies if needed (e.g., always_ask for sensitive operations).
3. Deploy the updated Template so the Agent Loop recognizes the new tool.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-179](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L179)
- [B3Networks Qoder Integration Architecture.html:146-158](file://B3Networks%20Qoder%20Integration%20Architecture.html#L146-L158)

### Lifecycle Management and Execution Context
Lifecycle phases:
- Invocation: Agent Loop emits agent.custom_tool_use with tool name and input.
- Pausing: Session transitions to a paused state while awaiting tool result.
- Execution: Tool Handler runs business logic and prepares the result.
- Reporting: Forward Client posts user.custom_tool_result with the result content.
- Resuming: Agent Loop resumes the session and continues processing.

Execution context:
- identity_id and session_id are resolved by the Identity and Session Mapper.
- Authentication uses short-lived tokens issued by the Token Manager.

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Paused : "agent.custom_tool_use"
Paused --> Running : "Tool Handler executes"
Running --> Idle : "user.custom_tool_result posted"
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:180-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L180-L194)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:180-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L180-L194)

### Error Handling Strategies
- Input validation errors: Return clear, actionable messages aligned with the tool schema.
- Business system errors: Map to user-friendly responses and include diagnostic details only when safe.
- Network failures: Implement retries with exponential backoff in the Forward Client.
- Observability: Emit audit hooks around tool use to capture metrics and traces.

Patterns:
- Wrap external calls in try/catch blocks and translate exceptions into standardized error payloads.
- Log contextual information (tool name, input hash, identity_id) without exposing secrets.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

### Response Formatting
- Results must be posted as user.custom_tool_result events with content structured for the Agent Loop.
- Content typically includes text or structured data that the model can interpret.
- Ensure content size and complexity are reasonable to avoid payload issues.

Guidelines:
- Prefer concise, structured responses.
- Avoid embedding large binary data directly; reference external resources when necessary.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:187-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L187-L194)

### Security Considerations
- Authentication: Use SA Key to issue Administrator SAT and Identity SAT tokens; never hardcode secrets.
- Authorization: Apply permission policies per tool to require user confirmation for sensitive operations.
- Secrets Management: Store credentials in a Vault and inject them securely into sessions.
- Input Sanitization: Validate and sanitize all inputs to prevent injection and misuse.
- Output Validation: Ensure outputs conform to expected schemas and do not leak sensitive data.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)
- [B3Networks Qoder Integration Architecture.html:146-158](file://B3Networks%20Qoder%20Integration%20Architecture.html#L146-L158)

### Step-by-Step Guide: Creating a New Tool
1. Define the tool declaration:
   - Set name and description.
   - Define input_schema with typed properties and required fields.
2. Configure permissions:
   - Choose policy (e.g., always_ask) for sensitive tools.
3. Implement the Tool Handler:
   - Parse and validate inputs.
   - Resolve identity_id and session_id.
   - Call business systems securely.
   - Format and post user.custom_tool_result.
4. Test locally:
   - Simulate agent.custom_tool_use events.
   - Verify session pause/resume behavior.
5. Deploy:
   - Update the Template with the new tool.
   - Ensure Vault credentials are configured.
   - Monitor hooks and usage aggregation.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-179](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L179)
- [B3Networks Qoder Integration Architecture.html:146-158](file://B3Networks%20Qoder%20Integration%20Architecture.html#L146-L158)

### Testing Approaches
- Unit tests for Tool Handler validation and error mapping.
- Integration tests simulating Forward Client event submission and SSE consumption.
- Contract tests validating input_schema compliance.
- Audit hook verification to ensure observability.

### Deployment Practices
- Version your Templates and roll out changes incrementally.
- Rotate SA Keys and manage token lifetimes according to policy.
- Enable Vault credential rotation and monitor expiration.
- Use usage aggregation to track tool adoption and performance.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

## Dependency Analysis
Custom tools depend on several Backend Server components and Qoder services:
- Tool Handlers rely on Identity and Session Mapper for context.
- Forward Client depends on Forward API Gateway for event submission and SSE streaming.
- MCP Connector integrates with Vault for secure business system access.
- Token Manager provides short-lived tokens for authenticated interactions.

```mermaid
graph LR
TH["Tool Handlers"] --> MAP["Identity and Session Mapper"]
TH --> BIZ["B3 Business Systems"]
TH --> FC["Forward Client"]
FC --> FAPI["Forward API Gateway"]
MCP["MCP Connector"] --> VAULT["Vault"]
TM["Token Manager"] --> FAPI
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:126-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L126-L200)

## Performance Considerations
- Minimize payload sizes in tool results to reduce network overhead.
- Cache frequently accessed data where safe and appropriate.
- Use connection pooling for business system calls.
- Implement efficient retry/backoff strategies in the Forward Client.
- Monitor SSE stream latency and adjust timeouts accordingly.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Tool not recognized: Verify tool declaration and permissions in the Template.
- Session remains paused: Ensure user.custom_tool_result is posted with the correct custom_tool_use_id.
- Authentication failures: Check SA Key validity and token issuance flows.
- Vault credential errors: Confirm credential configuration and expiration handling.
- Observability gaps: Verify hooks are configured for UserPromptSubmit, PostToolUse, and Stop.

Debugging tips:
- Inspect event IDs and correlation across steps.
- Review audit logs captured by hooks.
- Validate input_schema against actual payloads.
- Use local simulation of agent.custom_tool_use to reproduce issues.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:180-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L180-L200)

## Conclusion
Developing custom tools in the B3Networks Qoder Integration framework involves defining clear schemas, implementing robust Tool Handlers, and integrating securely with business systems via MCP and Vault. By following the outlined lifecycle, error handling, security, and performance best practices, you can build reliable, observable, and maintainable tools that integrate seamlessly with Qoder Cloud Agents.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Appendix A: Tool Declaration Pattern
- Include name, description, and input_schema.
- Define required fields and types explicitly.
- Reference examples for consistency.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-179](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L179)

### Appendix B: Permission Policies
- Use always_ask for sensitive operations requiring user confirmation.
- Restrict tool access based on identity and template policies.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:146-158](file://B3Networks%20Qoder%20Integration%20Architecture.html#L146-L158)

### Appendix C: Event Flow Summary
- agent.custom_tool_use: Initiates tool execution.
- user.custom_tool_result: Reports tool outcome.
- Hooks: Capture audit trails at key lifecycle points.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:180-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L180-L200)
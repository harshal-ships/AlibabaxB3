# Tool Integration Framework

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
This document explains the tool integration framework that enables business logic execution within AI agent workflows for B3Networks using Qoder Cloud Agents in Forward Mode. It covers:
- Custom tool development patterns and function schema definitions
- Parameter handling and result reporting
- MCP (Model Context Protocol) service connectivity for standardized external integrations
- Business API integration patterns, including authentication, request/response transformation, and error handling
- Plugin-style extensibility through Template-based tool registration and discovery
- Security, rate limiting considerations, and monitoring via hooks and observability

The guidance is grounded in the provided architecture documentation and focuses on practical implementation details for Backend Server tool handlers, MCP connectors, and data transformation pipelines.

## Project Structure
The repository contains a single architectural guide that defines the target system and integration points. The key runtime components relevant to tool integration are:
- Backend Server: Hosts AgentDuet SDK adapter, Identity/Session mapper, Forward client, Token Manager, Admin Module, and Tool Handlers
- Qoder Cloud Agents: Provides the managed Agent Loop, Sessions, SSE event stream, MCP Connector, Vault-backed credentials, and usage aggregation
- External systems: AgentDuet channels, B3Business APIs, Secrets Store, and Business MCP Services

```mermaid
graph TB
subgraph "Backend Server"
AD["AgentDuet SDK Adapter"]
Mapper["Identity and Session Mapper"]
FC["Forward Client"]
TH["Tool Handlers"]
TM["Token Manager"]
AM["Admin Module"]
end
subgraph "Qoder Cloud Agents"
AL["Agent Loop"]
MC["MCP Connector"]
VA["Vault"]
UA["Usage Aggregation"]
end
subgraph "External Systems"
CH["Channels (WhatsApp, Telco)"]
ADS["AgentDuet"]
BS["B3 Business Systems"]
MCP["Business MCP Services"]
SS["Secrets Store"]
end
CH --> ADS
ADS --> AD
AD --> Mapper
Mapper --> FC
FC --> AL
AL --> TH
TH --> BS
AL --> MC
MC --> MCP
TM --> SS
MC --> VA
AL --> UA
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Core Components
- Tool Handlers: Execute custom tools declared in Templates; interact with B3 internal APIs and AgentDuet session actions; receive agent.custom_tool_use events and return user.custom_tool_result events
- Forward Client: Creates sessions, submits events, consumes SSE streams, and implements retry/backoff
- Token Manager: Reads SA Key from secrets store, issues Administrator SAT and Identity SAT, and caches them in process memory
- MCP Connector: Connects agents to Business MCP services over HTTPS using Streamable HTTP; credentials supplied by Vault
- Admin Module: Manages Templates, Identities, and Usage readout
- Identity and Session Mapper: Maps external identifiers to identity_id and conversation to session_id

These components collectively enable secure, scalable tool execution within agent workflows.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Architecture Overview
The tool integration framework integrates three primary paths:
1. Custom Tools: Agent Loop emits agent.custom_tool_use; Backend Server Tool Handlers execute business logic and respond with user.custom_tool_result
2. MCP Tools: Agent Loop calls MCP tools directly via mcp_servers; MCP Connector uses Vault credentials to authenticate with Business MCP Services
3. Authentication and Auditing: Token Manager manages short-lived tokens; Hooks capture audit events at key lifecycle points

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AD as "AgentDuet"
participant BE as "Backend Server"
participant FC as "Forward Client"
participant AL as "Agent Loop"
participant TH as "Tool Handlers"
participant MC as "MCP Connector"
participant MCP as "Business MCP Service"
participant VA as "Vault"
Channel->>AD : Inbound message
AD->>BE : Session inbound
BE->>FC : Create/attach session
FC-->>AL : user.message
AL-->>TH : agent.custom_tool_use(name, input)
TH->>TH : Validate & transform parameters
TH->>BS : Call B3 Business API
BS-->>TH : Response or error
TH-->>AL : user.custom_tool_result(content)
AL-->>FC : agent.message
FC-->>AD : Reply to channel
Note over AL,MC : MCP path
AL->>MC : Call MCP tool
MC->>VA : Resolve credentials
MC->>MCP : HTTP call with auth
MCP-->>MC : Tool result
MC-->>AL : MCP tool result
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Detailed Component Analysis

### Custom Tool Development Patterns
- Tool Declaration: Tools are declared in Templates with name, description, and input_schema following JSON Schema conventions
- Event Flow:
  - Agent Loop emits agent.custom_tool_use with tool name and input payload
  - Backend Server Tool Handlers validate inputs, transform to business API requests, and handle responses/errors
  - Tool Handlers emit user.custom_tool_result with content back to the Agent Loop
- Parameter Handling:
  - Enforce required fields and types defined in input_schema
  - Normalize and sanitize inputs before calling downstream APIs
  - Map errors to user-friendly messages while preserving trace IDs for auditing

```mermaid
flowchart TD
Start(["Receive agent.custom_tool_use"]) --> Validate["Validate input against schema"]
Validate --> Valid{"Input valid?"}
Valid --> |No| Error["Return error content"]
Valid --> |Yes| Transform["Transform to business API request"]
Transform --> CallAPI["Call B3 Business API"]
CallAPI --> Success{"API success?"}
Success --> |No| HandleErr["Map error to user message"]
Success --> |Yes| Format["Format response content"]
HandleErr --> EmitResult["Emit user.custom_tool_result"]
Format --> EmitResult
EmitResult --> End(["Complete tool use"])
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:170-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L194)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L194)

### Function Schema Definitions and Parameter Handling
- Schema Definition: Use JSON Schema object type with properties and required arrays to define tool inputs
- Validation Strategy:
  - Strictly enforce presence and types of required parameters
  - Provide clear validation errors when inputs do not match schema
- Transformation Pipeline:
  - Convert tool input into domain-specific request structures
  - Apply context enrichment (e.g., identity_id, session_id) where needed
  - Serialize results consistently for the Agent Loop

Implementation references:
- Tool declaration example with input_schema
- Tool call event structure
- Tool result event structure

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L194)

### MCP (Model Context Protocol) Connectivity
- Configuration:
  - Define mcp_servers in Template configuration with type and url
  - Enable vaults for credential management
- Credential Management:
  - Credentials for MCP servers are stored in Vault and injected at runtime
  - Supports OAuth flows with access_token, expires_at, and refresh metadata
- Tool Permissions:
  - Per-tool permission_policy can be set (e.g., always_ask) to require explicit approval before execution
- Execution Path:
  - Agent Loop invokes MCP tools via MCP Connector
  - MCP Connector authenticates with Vault and calls Business MCP Services over HTTPS

```mermaid
sequenceDiagram
participant AL as "Agent Loop"
participant MC as "MCP Connector"
participant VA as "Vault"
participant MCP as "Business MCP Service"
AL->>MC : Invoke MCP tool
MC->>VA : Retrieve credentials
VA-->>MC : Auth token + expiry
MC->>MCP : HTTP call with auth header
MCP-->>MC : Tool result
MC-->>AL : MCP tool result
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:137-168](file://B3Networks%20Qoder%20Integration%20Architecture.html#L137-L168)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:137-168](file://B3Networks%20Qoder%20Integration%20Architecture.html#L137-L168)

### Business API Integration Patterns
- Authentication:
  - Use short-lived tokens issued by Token Manager (Administrator SAT for admin operations, Identity SAT for per-user sessions)
  - Tokens are cached in process memory and refreshed as needed
- Request/Response Transformation:
  - Tool Handlers translate tool inputs to business API payloads
  - Responses are normalized and converted into text content for user.custom_tool_result
- Error Handling:
  - Map upstream errors to consistent error formats
  - Include diagnostic information (e.g., trace IDs) for auditing and debugging

Security considerations:
- Never expose long-lived SA Keys outside the secrets store
- Limit token scopes to minimum necessary permissions
- Use Vault for all sensitive credentials

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Plugin Architecture for Extensible Tool Registration and Discovery
- Template-driven Registration:
  - Tools are declared in Templates with name, description, and input_schema
  - Templates also include mcp_servers and vaults configuration
- Discovery Mechanism:
  - Agent Loop reads Template configuration to discover available tools (custom and MCP)
  - Tool permissions are enforced per tool via permission_policy
- Extensibility Guidelines:
  - Add new custom tools by extending Tool Handlers and declaring them in Templates
  - Integrate new MCP services by adding mcp_servers entries and configuring Vault credentials

Best practices:
- Keep tool schemas minimal and well-documented
- Use consistent naming and descriptions for discoverability
- Apply permission policies to restrict risky operations

**Section sources**
- [B3Networks Qoder Integration Architecture.html:137-168](file://B3Networks%20Qoder%20Integration%20Architecture.html#L137-L168)

### Security, Rate Limiting, and Monitoring
- Security:
  - SA Key stored in secrets store; only short-lived tokens used at runtime
  - Vault-managed credentials for MCP services
  - Permission policies control tool execution approvals
- Rate Limiting:
  - Implement client-side retry/backoff in Forward Client
  - Respect upstream rate limits and implement exponential backoff with jitter
- Monitoring and Audit:
  - Use Hooks to capture lifecycle events (UserPromptSubmit, PostToolUse, Stop)
  - Aggregate usage metrics via Usage Aggregation (session count, active time, Credits)

Operational recommendations:
- Instrument Tool Handlers with structured logging
- Emit audit events via Hooks for compliance
- Monitor token lifetimes and refresh cycles

**Section sources**
- [B3Networks Qoder Integration Architecture.html:196-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L196-L200)

## Dependency Analysis
The tool integration framework exhibits clear separation of concerns:
- Backend Server depends on AgentDuet for channel connectivity and on Qoder Cloud Agents for session/event orchestration
- Tool Handlers depend on B3 Business Systems and optionally on AgentDuet session actions
- MCP Connector depends on Vault for credentials and Business MCP Services for tool execution
- Token Manager depends on Secrets Store and Qoder Token Issuance endpoints

```mermaid
graph LR
TH["Tool Handlers"] --> BS["B3 Business Systems"]
TH --> AD["AgentDuet"]
FC["Forward Client"] --> AL["Agent Loop"]
MC["MCP Connector"] --> VA["Vault"]
MC --> MCP["Business MCP Service"]
TM["Token Manager"] --> SS["Secrets Store"]
TM --> TI["Token Issuance"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Performance Considerations
- Concurrency:
  - Scale Tool Handlers horizontally to handle concurrent tool invocations
  - Use connection pooling for downstream API calls
- Latency:
  - Minimize transformations and avoid unnecessary serialization
  - Cache frequently accessed non-sensitive data where appropriate
- Reliability:
  - Implement robust retry/backoff strategies in Forward Client
  - Gracefully handle partial failures and provide meaningful error messages
- Observability:
  - Track latency and error rates per tool
  - Correlate events across Backend Server, Qoder Cloud Agents, and external systems

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Invalid tool inputs:
  - Validate against input_schema and return descriptive errors
  - Log validation failures with tool name and offending fields
- Authentication failures:
  - Verify SA Key retrieval and token issuance flows
  - Ensure Vault credentials are present and not expired
- MCP connectivity issues:
  - Confirm mcp_servers URL and Vault credentials
  - Check network reachability and TLS configuration
- Event flow problems:
  - Inspect agent.custom_tool_use and user.custom_tool_result payloads
  - Use Hooks to capture lifecycle events for diagnostics

Operational checks:
- Monitor token lifetimes and refresh cycles
- Review Hook-triggered audit logs
- Validate permission policies for MCP tools

**Section sources**
- [B3Networks Qoder Integration Architecture.html:170-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L170-L200)

## Conclusion
The tool integration framework provides a secure, extensible foundation for executing business logic within AI agent workflows. By combining custom tool handlers, MCP service connectivity, and robust authentication and auditing mechanisms, it enables seamless integration of B3Networks’ business systems with Qoder Cloud Agents. Following the guidelines for schema definition, parameter handling, security, and observability ensures reliable and maintainable tool implementations.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Implementation Examples Reference
- Tool declaration with input_schema
- Tool call event structure
- Tool result event structure
- SDK client configuration for Forward API and MCP servers
- Vault credential configuration for MCP OAuth

**Section sources**
- [B3Networks Qoder Integration Architecture.html:137-194](file://B3Networks%20Qoder%20Integration%20Architecture.html#L137-L194)
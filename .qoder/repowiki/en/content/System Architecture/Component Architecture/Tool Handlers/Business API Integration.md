# Business API Integration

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
This document explains how to integrate business APIs through the Tool Handlers framework in the B3Networks integration architecture. It focuses on connecting internal and external systems, handling authentication and authorization, managing rate limits, transforming data, caching results, and handling errors. It also provides practical patterns for CRM lookups, order management, and payment processing, along with performance optimization, connection pooling, and monitoring guidance.

The integration model uses a Backend Server that:
- Receives inbound conversations from channels via AgentDuet.
- Creates and manages sessions in Qoder Cloud Agents using Forward Mode.
- Executes custom tools through Tool Handlers when the agent requests them.
- Calls business APIs directly or through MCP services configured in Templates.
- Manages short-lived tokens (Administrator SAT and Identity SAT) issued from a long-lived SA Key stored in a secrets store.

The Tool Handlers are the primary place where business logic is executed for custom tool calls such as `lookup_order(order_id)`.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Project Structure
The repository contains an integration architecture guide describing the target system. The key architectural elements relevant to business API integration include:
- Channels and telecom access through AgentDuet.
- Backend Server components: AgentDuet SDK adapter, identity/session mapper, Forward client, Tool Handlers, Token Manager, and Admin Module.
- Qoder Cloud Agents runtime with Forward Layer, Agent Loop, Model Catalog, Sessions and Events, Managed Sandbox, Usage Aggregation, Policies and Vault.
- External integrations: B3 Business Systems (Orders, CRM, Internal APIs), Secrets Store, and Business MCP Services over HTTPS.

```mermaid
graph TB
Channels["Channels<br/>Telkomsel Network · WhatsApp"] --> AgentDuet["AgentDuet<br/>Telecom Layer"]
AgentDuet --> BackendServer["Backend Server<br/>Integration Service"]
BackendServer --> ForwardClient["Forward Client<br/>Sessions · SSE consumer · Retry backoff"]
BackendServer --> ToolHandlers["Tool Handlers<br/>Business APIs · AgentDuet session actions"]
BackendServer --> TokenManager["Token Manager<br/>Administrator SAT · Identity SAT"]
BackendServer --> AdminModule["Admin Module<br/>Templates · Identities · Usage"]
BackendServer --> MappingStore["Mapping Store<br/>external_id → identity_id<br/>conversation → session_id"]
BackendServer --> BusinessSystems["B3 Business Systems<br/>Orders · CRM · Internal APIs"]
BackendServer --> SecretsStore["Secrets Store<br/>SA Key"]
BackendServer --> BusinessMCP["Business MCP Services<br/>HTTPS Endpoint · Streamable HTTP"]
ForwardClient --> QoderCloudAgents["Qoder Cloud Agents<br/>Forward Mode"]
QoderCloudAgents --> ForwardLayer["Forward Layer<br/>Template + Identity Config"]
QoderCloudAgents --> AgentLoop["Agent Loop<br/>Planning · Tools · Validation"]
QoderCloudAgents --> SessionsEvents["Sessions and Events<br/>State · Trace · Usage"]
QoderCloudAgents --> ManagedSandbox["Managed Sandbox<br/>Ubuntu 22.04 · Built-in tools"]
QoderCloudAgents --> UsageAggregation["Usage Aggregation<br/>By Template and Identity"]
QoderCloudAgents --> PoliciesVault["Policies · Vault<br/>Tool permissions · Credentials"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Core Components
- Tool Handlers: Execute custom tools declared in Templates; they call business APIs and AgentDuet session actions. Example tool: `lookup_order(order_id)`.
- Token Manager: Retrieves the SA Key from the secrets store and issues Administrator SAT and Identity SATs.
- Forward Client: Creates sessions, submits events, consumes SSE streams, and handles retries/backoff.
- Identity and Session Mapper: Maps end-user identifiers to identity IDs and conversation IDs to session IDs.
- Admin Module: Manages templates, identities, and usage readout.
- Business MCP Services: Expose streamable HTTP endpoints for direct agent calls, with credentials supplied by a Vault.

These components work together so that when the agent decides to use a custom tool, the Backend Server executes it and returns the result to the agent loop.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Architecture Overview
The integration follows a clear flow:
1. Inbound messages arrive via channels and AgentDuet.
2. The Backend Server maps channel identifiers to identity and session IDs.
3. The Forward Client creates a session in Qoder Cloud Agents and subscribes to the event stream.
4. The agent plans and may request a custom tool execution.
5. Tool Handlers execute business logic against internal/external APIs.
6. Results are returned to the agent loop and eventually delivered to the user.

```mermaid
sequenceDiagram
participant Channel as "Channel"
participant AgentDuet as "AgentDuet"
participant Backend as "Backend Server"
participant Forward as "Forward Client"
participant QCA as "Qoder Cloud Agents"
participant Tools as "Tool Handlers"
participant BizAPI as "Business API / MCP Service"
Channel->>AgentDuet : Inbound message
AgentDuet->>Backend : Session created
Backend->>Forward : Create session (template_id, identity_id)
Forward->>QCA : POST /sessions
QCA-->>Forward : Session ID
Forward->>QCA : GET /sessions/{id}/events/stream
QCA-->>Forward : agent.custom_tool_use
Forward->>Backend : Dispatch tool call
Backend->>Tools : Execute lookup_order(order_id)
Tools->>BizAPI : Call CRM/Order/Payment API
BizAPI-->>Tools : Business response
Tools-->>Backend : Structured result
Backend->>QCA : POST /sessions/{id}/events (user.custom_tool_result)
QCA-->>Forward : agent.message
Forward-->>Backend : Deliver reply
Backend-->>AgentDuet : Send text reply
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Detailed Component Analysis

### Authentication and Authorization Patterns
- Long-lived SA Key is stored in a secrets store chosen by B3Networks.
- Backend Server issues two types of short-lived tokens:
  - Administrator SAT: used for admin operations (templates, identities, usage).
  - Identity SAT: scoped to one end user’s sessions, configuration, and vaults.
- Tokens are valid up to 12 hours and are cached in process memory.
- Development/testing can use a PAT (personal access token) starting with `pt-`.

```mermaid
flowchart TD
Start(["Startup"]) --> ReadSAKey["Read SA Key from Secrets Store"]
ReadSAKey --> IssueAdminSAT["Issue Administrator SAT<br/>POST /api/v1/serviceToken/exchange"]
IssueAdminSAT --> CacheAdminSAT["Cache Administrator SAT in Memory"]
ReadSAKey --> IssueIdentitySAT["Issue Identity SAT<br/>POST /forward/identities/{id}/service_account_tokens"]
IssueIdentitySAT --> CacheIdentitySAT["Cache Identity SAT in Memory"]
CacheAdminSAT --> UseForAdmin["Use for Admin APIs"]
CacheIdentitySAT --> UseForSessions["Use for Session Requests"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Tool Handlers Framework
- Custom tools are declared in Templates and executed by Tool Handlers in the Backend Server.
- Example tool: `lookup_order(order_id)` with an input schema defining required parameters.
- When the agent needs business data, it emits an `agent.custom_tool_use` event containing the tool name and input.
- Tool Handlers implement the business logic, call internal/external APIs, transform responses, and return structured content via `user.custom_tool_result`.

```mermaid
classDiagram
class ToolHandler {
+execute(tool_name, input) Result
+validateInput(input) bool
+callBusinessAPI(params) Response
+transformResponse(response) Data
+handleError(error) Error
}
class OrderLookupTool {
+execute(input) Result
+validateInput(input) bool
+callOrderService(order_id) OrderData
+transformResponse(order_data) TextContent
}
class CRMLookupTool {
+execute(input) Result
+validateInput(input) bool
+callCRMAPI(customer_id) CustomerData
+transformResponse(customer_data) TextContent
}
ToolHandler <|-- OrderLookupTool
ToolHandler <|-- CRMLookupTool
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Data Transformation Patterns
- Input validation: Ensure required fields exist and are correctly typed before calling business APIs.
- Response normalization: Convert heterogeneous API responses into a consistent structure for the agent.
- Content formatting: Return text content suitable for agent consumption, including status, details, and next steps.
- Error mapping: Map business API error codes to user-friendly messages while preserving diagnostic information.

```mermaid
flowchart TD
Start(["Tool Input"]) --> Validate["Validate Required Fields"]
Validate --> Valid{"Valid?"}
Valid --> |No| ReturnError["Return Validation Error"]
Valid --> |Yes| TransformInput["Transform Input for API"]
TransformInput --> CallAPI["Call Business API"]
CallAPI --> Success{"API Success?"}
Success --> |No| HandleError["Handle API Error"]
Success --> |Yes| Normalize["Normalize Response"]
Normalize --> Format["Format for Agent"]
Format --> ReturnResult["Return Tool Result"]
HandleError --> ReturnError
ReturnError --> End(["End"])
ReturnResult --> End
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Caching Strategies
- Token caching: Administrator SAT and Identity SAT are cached in process memory to avoid repeated issuance.
- Business API caching: Implement per-request or per-entity caches for frequently accessed data (e.g., customer profiles, order statuses).
- Cache invalidation: Invalidate or refresh cache entries based on TTL, write operations, or explicit invalidation triggers.
- Cache scope: Consider tenant isolation (per identity or template) to prevent cross-user data leakage.

[No sources needed since this section provides general guidance]

### Rate Limiting and Backoff
- Implement exponential backoff with jitter for transient failures (429 Too Many Requests, 5xx server errors).
- Track per-API rate limits and enforce quotas at the Tool Handler level.
- Use circuit breakers to fail fast when downstream services are unhealthy.
- Monitor retry counts and latency metrics to tune backoff strategies.

[No sources needed since this section provides general guidance]

### Error Handling
- Distinguish between validation errors, network errors, and business errors.
- Log detailed diagnostics without exposing sensitive data.
- Provide meaningful error messages to the agent for better user experience.
- Implement idempotency for write operations using idempotency keys where supported.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

### Common Integration Scenarios

#### CRM System Integration
- Use Tool Handlers to call CRM APIs for customer lookups, updates, and history retrieval.
- Configure MCP services for CRM if preferred, with OAuth credentials managed in a Vault.
- Apply permission policies to control which tools require user confirmation.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

#### Order Management Integration
- Implement `lookup_order(order_id)` to retrieve order status, items, and delivery details.
- Support order state transitions (e.g., shipped, delivered) with appropriate authorization checks.
- Cache order data for short periods to reduce API load.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

#### Payment Processing Integration
- Use secure Tool Handlers to initiate payments, check payment status, and handle refunds.
- Enforce strict authorization and audit logging for financial operations.
- Implement robust error handling and idempotency to prevent duplicate charges.

[No sources needed since this section provides general guidance]

## Dependency Analysis
The Backend Server depends on several external and internal components:
- AgentDuet for telecom access and session management.
- Qoder Cloud Agents for session lifecycle and event streaming.
- Business Systems (CRM, Orders, Payments) for core business data and transactions.
- Secrets Store for SA Key management.
- MCP Services for direct agent-to-business-system communication.

```mermaid
graph LR
BackendServer["Backend Server"] --> AgentDuet["AgentDuet"]
BackendServer --> QoderCloudAgents["Qoder Cloud Agents"]
BackendServer --> BusinessSystems["B3 Business Systems"]
BackendServer --> SecretsStore["Secrets Store"]
BackendServer --> BusinessMCP["Business MCP Services"]
QoderCloudAgents --> ForwardLayer["Forward Layer"]
QoderCloudAgents --> AgentLoop["Agent Loop"]
QoderCloudAgents --> SessionsEvents["Sessions and Events"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Performance Considerations
- Connection Pooling: Reuse HTTP connections to business APIs and MCP services to reduce overhead.
- Concurrency: Tune worker pools and async handlers to match expected load while respecting API rate limits.
- Caching: Use in-memory caches for frequent reads and consider distributed caches for multi-instance deployments.
- Monitoring: Track latency, error rates, and throughput for each business API endpoint.
- Observability: Leverage Qoder Hooks for audit collection around prompt submission, post-tool use, and session stop events.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Token expiration: Refresh Administrator SAT and Identity SAT before expiry; monitor token lifetimes.
- SSE stream interruptions: Implement retry with backoff and resume event consumption.
- Tool execution timeouts: Set appropriate timeouts for business API calls and handle partial failures gracefully.
- Audit gaps: Ensure Qoder Hooks are configured to collect prompts, tool use, and session lifecycle events.

**Section sources**
- [B3Networks Qoder Integration Architecture.html:120-200](file://B3Networks%20Qoder%20Integration%20Architecture.html#L120-L200)

## Conclusion
The Tool Handlers framework provides a flexible and secure way to integrate business APIs within the B3Networks integration architecture. By leveraging authentication mechanisms, data transformation patterns, caching strategies, and robust error handling, teams can build reliable integrations for CRM, order management, and payment processing. Performance optimization through connection pooling, concurrency tuning, and monitoring ensures scalable operation under varying loads.

[No sources needed since this section summarizes without analyzing specific files]
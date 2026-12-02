# Business Tools

<cite>
**Referenced Files in This Document**
- [tools/__init__.py](file://b3-qoder-backend/src/b3_backend/tools/__init__.py)
- [tools/business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [tools/executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [mcp_bridge/server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [store/repos.py](file://b3-qoder-backend/src/b3_backend/store/repos.py)
- [tests/unit/test_custom_tools.py](file://b3-qoder-backend/tests/unit/test_custom_tools.py)
- [tests/unit/test_turn_service.py](file://b3-qoder-backend/tests/unit/test_turn_service.py)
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
This document explains the Business Tools framework that enables custom business logic execution within AI conversations. It covers how tools are defined, discovered, executed, and secured; how caller scoping and permissions work; how results are made durable; and how external business APIs are integrated. Practical guidance is included for creating custom tools, handling parameters and responses, managing permissions, and addressing security, error handling, logging, and performance.

## Project Structure
The Business Tools feature spans a small set of focused modules:
- tools: business client and executor pipeline
- mcp_bridge: MCP server exposing caller-scoped business tools
- store: durable outbox used to make tool execution crash-safe
- tests: unit tests validating behavior, scoping, and durability

```mermaid
graph TB
subgraph "Tools"
TInit["tools/__init__.py"]
TBus["tools/business.py"]
TExec["tools/executor.py"]
end
subgraph "MCP Bridge"
MCPSrv["mcp_bridge/server.py"]
end
subgraph "Persistence"
Repo["store/repos.py"]
end
subgraph "Tests"
TestCustom["tests/unit/test_custom_tools.py"]
TestTurn["tests/unit/test_turn_service.py"]
end
MCPSrv --> TBus
TExec --> TBus
TExec --> Repo
TestCustom --> TExec
TestCustom --> TBus
TestTurn --> TExec
```

**Diagram sources**
- [tools/business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [tools/executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [mcp_bridge/server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [store/repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)
- [tests/unit/test_custom_tools.py:1-201](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L1-L201)
- [tests/unit/test_turn_service.py:230-270](file://b3-qoder-backend/tests/unit/test_turn_service.py#L230-L270)

**Section sources**
- [tools/__init__.py:1-1](file://b3-qoder-backend/src/b3_backend/tools/__init__.py#L1-L1)
- [tools/business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [tools/executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [mcp_bridge/server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [store/repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)
- [tests/unit/test_custom_tools.py:1-201](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L1-L201)
- [tests/unit/test_turn_service.py:230-270](file://b3-qoder-backend/tests/unit/test_turn_service.py#L230-L270)

## Core Components
- BusinessClient: Caller-scoped HTTP client for internal business APIs with authorization headers and ownership checks.
- CustomToolExecutor: Orchestrates tool invocation, input validation, permission enforcement, durable result storage, and posting of results back into the conversation.
- ToolContext: Immutable context carrying identity, session, caller scoping, conversation, and optional outreach callback.
- OutboxRepo: Durable outbox ensuring exactly-once semantics for tool actions and idempotent result posting.
- MCP Server: Exposes business tools over Streamable HTTP with caller scoping via authenticated token claims.

Key responsibilities:
- Define and discover tools (MCP registration).
- Enforce caller scoping and permissions.
- Validate inputs and normalize errors.
- Persist results before posting to ensure crash safety.
- Post results back into the conversation with idempotency keys.

**Section sources**
- [tools/business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)
- [tools/executor.py:32-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L32-L110)
- [store/repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)
- [mcp_bridge/server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)

## Architecture Overview
The framework supports two integration paths:
- In-conversation custom tools: The agent emits an “agent.custom_tool_use” event; the executor runs the tool, persists the result, and posts “user.custom_tool_result”.
- MCP bridge: A Streamable HTTP MCP service exposes business tools to external clients with caller scoping based on authentication claims.

```mermaid
sequenceDiagram
participant Agent as "Agent"
participant Executor as "CustomToolExecutor"
participant Outbox as "OutboxRepo"
participant Biz as "BusinessClient"
participant Forward as "ForwardClient"
Agent->>Executor : "agent.custom_tool_use(name,input)"
Executor->>Outbox : "claim(event_id, session_id, name)"
alt Already completed
Outbox-->>Executor : "done + result"
else First time
Executor->>Biz : "execute tool with caller scope"
Biz-->>Executor : "result or error"
Executor->>Outbox : "complete(event_id, result)"
end
Executor->>Forward : "submit_event(user.custom_tool_result, idempotency_key)"
Forward-->>Agent : "user.custom_tool_result"
```

**Diagram sources**
- [tools/executor.py:60-77](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L77)
- [store/repos.py:254-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L254-L283)
- [tools/business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

## Detailed Component Analysis

### BusinessClient
Responsibilities:
- Build HTTP requests with optional bearer token.
- Call internal business endpoints with caller scoping.
- Normalize HTTP status codes into domain errors.
- Enforce ownership checks locally to prevent data leakage.

Security and correctness:
- Always attaches caller’s external_id to requests.
- Rejects responses where returned owner differs from caller.
- Maps 403 to permission denial and non-200 to business errors.

```mermaid
classDiagram
class BusinessClient {
-http
-base_url
-token
+lookup_order(external_id, order_id) dict
+search_kb(external_id, query) dict
-_headers() dict
}
```

**Diagram sources**
- [tools/business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [tools/business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)

### CustomToolExecutor
Responsibilities:
- Claim an outbox row per tool event to guarantee exactly-once action execution.
- Validate tool inputs and dispatch to the correct handler.
- Enforce caller scoping using ToolContext.external_id.
- Persist results before posting to ensure crash recovery replays only the post.
- Post results with idempotency keys to avoid duplicate replies.

Error handling:
- Invalid inputs return structured error results.
- PermissionDeniedError maps to permission_denied.
- BusinessError maps to business_error.
- Transport failures leave the row pending for redelivery.

```mermaid
flowchart TD
Start(["__call__(event)"]) --> Claim["Outbox.claim(event.id, session_id, name)"]
Claim --> DoneCheck{"Row status == done?"}
DoneCheck --> |Yes| UseResult["Use persisted result"]
DoneCheck --> |No| Execute["_execute(event)"]
Execute --> Validate["Validate inputs by tool name"]
Validate --> Dispatch{"Tool name"}
Dispatch --> |lookup_order| BizLookup["BusinessClient.lookup_order(caller, order_id)"]
Dispatch --> |search_kb| BizSearch["BusinessClient.search_kb(caller, query)"]
Dispatch --> |send_whatsapp_message| Outreach["outreach(text, stable_key)"]
Dispatch --> |unknown| ErrUnknown["Return unknown_tool error"]
BizLookup --> Complete["Outbox.complete(event.id, result)"]
BizSearch --> Complete
Outreach --> Complete
Complete --> Post["Forward.submit_event(user.custom_tool_result, idempotency_key)"]
UseResult --> Post
Post --> End(["Done"])
```

**Diagram sources**
- [tools/executor.py:60-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L110)
- [store/repos.py:254-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L254-L283)

**Section sources**
- [tools/executor.py:32-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L32-L110)

### ToolContext
Immutable context passed to the executor:
- identity_id: identity used to post results.
- session_id: conversation session identifier.
- external_id: caller’s customer identity used for scoping.
- conversation: conversation handle.
- outreach: optional callback for sending outbound messages bound to the caller’s channel.

Usage:
- All tool calls must use ToolContext.external_id, never trust arguments for scoping.
- send_whatsapp_message uses outreach bound by the adapter; recipient cannot be overridden by arguments.

**Section sources**
- [tools/executor.py:32-38](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L32-L38)

### MCP Bridge Server
Exposes business tools over Streamable HTTP:
- Registers lookup_order and search_kb as MCP tools.
- Resolves effective customer from authenticated token claims.
- Identity credentials bind to external_id; workspace credentials require explicit customer_id.
- Wraps BusinessClient calls and converts domain errors to MCP ToolError.

```mermaid
sequenceDiagram
participant Client as "MCP Client"
participant Server as "MCPServer"
participant Auth as "Auth Context"
participant Biz as "BusinessClient"
Client->>Server : "tool call : lookup_order(order_id, customer_id?)"
Server->>Auth : "get_access_token()"
Auth-->>Server : "claims (kind, external_id)"
Server->>Server : "_scoped_customer(customer_id)"
Server->>Biz : "lookup_order(caller, order_id)"
Biz-->>Server : "order or error"
Server-->>Client : "result or ToolError"
```

**Diagram sources**
- [mcp_bridge/server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [tools/business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

**Section sources**
- [mcp_bridge/server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)

### OutboxRepo
Durable outbox for tool events:
- claim inserts a pending row if new and returns it; if already done, returns the stored result.
- complete marks the row done and stores the result.
- Used by CustomToolExecutor to ensure crash safety: persist result before posting.

```mermaid
stateDiagram-v2
[*] --> Pending : "claim(tool_event_id)"
Pending --> Done : "complete(tool_event_id, result)"
Done --> Done : "replay POST only"
```

**Diagram sources**
- [store/repos.py:254-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L254-L283)

**Section sources**
- [store/repos.py:242-283](file://b3-qoder-backend/src/b3_backend/store/repos.py#L242-L283)

## Dependency Analysis
High-level dependencies:
- CustomToolExecutor depends on OutboxRepo, ForwardClient, BusinessClient, and ToolContext.
- BusinessClient depends on httpx and raises domain errors.
- MCP Server depends on BusinessClient and auth context middleware.
- Tests validate executor behavior, scoping rules, and error mapping.

```mermaid
graph LR
Exec["CustomToolExecutor"] --> Biz["BusinessClient"]
Exec --> Outbox["OutboxRepo"]
Exec --> Forward["ForwardClient"]
Exec --> Ctx["ToolContext"]
MCP["MCPServer"] --> Biz
Tests["Unit Tests"] --> Exec
Tests --> Biz
```

**Diagram sources**
- [tools/executor.py:16-24](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L16-L24)
- [tools/business.py:9-18](file://b3-qoder-backend/src/b3_backend/tools/business.py#L9-L18)
- [mcp_bridge/server.py:18-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L18-L25)
- [tests/unit/test_custom_tools.py:14-18](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L14-L18)

**Section sources**
- [tools/executor.py:16-24](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L16-L24)
- [tools/business.py:9-18](file://b3-qoder-backend/src/b3_backend/tools/business.py#L9-L18)
- [mcp_bridge/server.py:18-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L18-L25)
- [tests/unit/test_custom_tools.py:14-18](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L14-L18)

## Performance Considerations
- Exactly-once semantics: Outbox claim prevents re-execution of business actions after crashes; only the POST is replayed.
- Idempotent posting: Results are posted with idempotency keys derived from tool event IDs.
- Input validation: Early validation avoids unnecessary network calls.
- Error normalization: Domain errors are mapped quickly to structured results without extra retries.
- Stateless MCP transport: Each request runs under its own task so caller context remains available without long-lived state.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unknown tool name: Ensure the tool name matches one of the registered handlers.
- Missing or invalid parameters: Validate required fields before invoking business APIs.
- Permission denied: Verify caller scoping; do not rely on arguments for customer identity.
- Business API errors: Check HTTP status codes and response payloads; map to business_error.
- Outreach unavailable: Ensure a WhatsApp session is bound to the turn before calling send_whatsapp_message.
- Crash recovery: If a transport failure occurs, the outbox row remains pending; redelivery will retry safely.

Validation references:
- Parameter validation and error mapping are covered by tests.
- Scoping and ownership checks are validated against real HTTP interactions.

**Section sources**
- [tools/executor.py:79-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L110)
- [tests/unit/test_custom_tools.py:102-114](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L102-L114)
- [tests/unit/test_custom_tools.py:145-168](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L145-L168)
- [tests/unit/test_custom_tools.py:170-187](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L170-L187)
- [tests/unit/test_custom_tools.py:189-201](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L189-L201)

## Conclusion
The Business Tools framework provides a secure, durable, and scalable way to execute custom business logic within AI conversations. It enforces caller scoping, validates inputs, normalizes errors, and ensures crash safety through an outbox pattern. The MCP bridge extends these capabilities to external clients with robust authentication and scoping. By following the patterns shown here, teams can add new tools safely while maintaining strong security and reliability guarantees.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Creating a New Custom Tool
Steps:
- Add a handler branch in the executor’s _execute method with parameter validation.
- Use ToolContext.external_id for scoping; never trust arguments for identity.
- Call BusinessClient methods or other scoped services.
- Return structured results or error dicts.
- Update tests to cover success, invalid input, permission, and business error cases.

References:
- Executor dispatch and validation: [tools/executor.py:79-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L110)
- Business client usage examples: [tools/business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)
- Test patterns for validation and error mapping: [tests/unit/test_custom_tools.py:102-114](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L102-L114), [tests/unit/test_custom_tools.py:170-187](file://b3-qoder-backend/tests/unit/test_custom_tools.py#L170-L187)

### Managing Tool Permissions
Guidelines:
- Resolve effective customer from authenticated context (MCP) or ToolContext.external_id (in-conversation).
- Reject mismatched customer_id for identity-scoped calls.
- Enforce ownership checks in BusinessClient before returning data.
- Map permission errors to structured results.

References:
- MCP scoping: [mcp_bridge/server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- Ownership check in BusinessClient: [tools/business.py:46-50](file://b3-qoder-backend/src/b3_backend/tools/business.py#L46-L50)
- Permission error mapping: [tools/executor.py:104-106](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L104-L106)

### Logging and Observability
- Log permission denials at warning level with tool name and caller.
- Include tool event IDs in logs to correlate with outbox rows.
- Use structured error codes for downstream monitoring.

References:
- Permission denial logging: [tools/executor.py:104-106](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L104-L106)

### Security Considerations
- Never trust tool arguments for scoping; always use context or authenticated claims.
- Enforce ownership checks locally even if upstream APIs might allow access.
- Use bearer tokens for business API calls when configured.
- Restrict MCP allowed hosts and origins when mounting the service.

References:
- Caller scoping assumptions: [tools/business.py:1-7](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L7)
- Bearer header construction: [tools/business.py:28-31](file://b3-qoder-backend/src/b3_backend/tools/business.py#L28-L31)
- MCP transport security settings: [mcp_bridge/server.py:96-104](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L96-L104)
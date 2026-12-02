# Tool Registration and Definition

<cite>
**Referenced Files in This Document**
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [__init__.py](file://b3-qoder-backend/src/b3_backend/tools/__init__.py)
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [turn.py](file://b3-qoder-backend/src/b3_backend/forward/turn.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [test_turn_service.py](file://b3-qoder-backend/tests/unit/test_turn_service.py)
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
This document explains how business tools are defined, registered, and discovered within the conversation context. It covers:
- How custom tools are executed inside a turn via `CustomToolExecutor`.
- How business APIs are accessed through `BusinessClient`, including initialization parameters, HTTP client configuration, base URL setup, and authentication token handling.
- Error handling patterns using `BusinessError` and `PermissionDeniedError`.
- MCP-based tool registration for external discovery and invocation with caller scoping and permission enforcement.
- Practical examples of defining custom tools, configuring authentication tokens, and setting up business API endpoints.

## Project Structure
The tooling system spans several modules:
- Tools layer: business client and executor.
- MCP bridge: server that registers business tools and enforces caller scope.
- Forward integration: turn service wires tools into the conversation flow.
- Application composition: initializes clients, configures MCP, and mounts the MCP endpoint.
- Configuration: environment-driven settings for business API base URL and token.

```mermaid
graph TB
subgraph "Tools"
Biz["BusinessClient<br/>business.py"]
Exec["CustomToolExecutor<br/>executor.py"]
end
subgraph "MCP Bridge"
MCPSrv["MCPServer + build_server<br/>mcp_bridge/server.py"]
end
subgraph "Conversation Flow"
Turn["TurnService<br/>forward/turn.py"]
Fwd["ForwardClient<br/>forward/client.py"]
end
subgraph "App Composition"
App["run() / build_app()<br/>app.py"]
Cfg["Settings<br/>config.py"]
end
App --> Biz
App --> MCPSrv
App --> Turn
Turn --> Exec
Exec --> Biz
MCPSrv --> Biz
Turn --> Fwd
App --> Cfg
```

**Diagram sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [app.py:73-137](file://b3-qoder-backend/src/b3_backend/app.py#L73-L137)
- [config.py:46-47](file://b3-qoder-backend/src/b3_backend/config.py#L46-L47)

**Section sources**
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [turn.py:1-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L1-L187)
- [app.py:1-177](file://b3-qoder-backend/src/b3_backend/app.py#L1-L177)
- [config.py:1-78](file://b3-qoder-backend/src/b3_backend/config.py#L1-L78)

## Core Components
- BusinessClient: HTTP client wrapper around internal business APIs with caller-scoped authorization and error mapping.
- CustomToolExecutor: Executes agent-requested tools during a turn, persists durable results, and posts results back to the conversation.
- MCP Server (build_server): Registers business tools as MCP tools with caller scoping and permission checks.
- TurnService: Wires tools into the conversation lifecycle, integrating RequiresActionHandler and CustomToolExecutor.
- Settings: Provides business API base URL and optional bearer token.

Key responsibilities:
- Define and call business endpoints safely.
- Enforce caller identity and ownership at runtime.
- Provide durable execution and idempotent result posting.
- Expose tools via MCP for discovery and invocation.

**Section sources**
- [business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)
- [executor.py:32-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L32-L110)
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [config.py:46-47](file://b3-qoder-backend/src/b3_backend/config.py#L46-L47)

## Architecture Overview
The system supports two ways to use business tools:
1. In-conversation custom tools: The agent requests a tool; TurnService executes it via CustomToolExecutor and posts the result back to the session.
2. MCP tools: External callers invoke business tools over Streamable HTTP with bearer authentication and caller scoping.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant MCP as "MCPServer"
participant Biz as "BusinessClient"
participant Turn as "TurnService"
participant Exec as "CustomToolExecutor"
participant Fwd as "ForwardClient"
Note over MCP,Biz : MCP path
Caller->>MCP : Invoke tool (e.g., lookup_order)
MCP->>Biz : Call with scoped customer_id
Biz-->>MCP : Result or error
Note over Turn,Exec : Conversation path
Caller->>Turn : user.message
Turn->>Fwd : submit_event(user.message)
Fwd-->>Turn : SSE events (requires_action)
Turn->>Exec : Execute requested tool
Exec->>Biz : Call business API
Biz-->>Exec : Result or error
Exec->>Fwd : submit_event(user.custom_tool_result)
Fwd-->>Turn : SSE events (agent.message, end_turn)
Turn-->>Caller : Final reply text
```

**Diagram sources**
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)
- [turn.py:119-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L119-L187)
- [executor.py:60-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L110)
- [client.py:221-241](file://b3-qoder-backend/src/b3_backend/forward/client.py#L221-L241)

## Detailed Component Analysis

### BusinessClient: Initialization, HTTP, Base URL, and Authentication
Responsibilities:
- Wrap an async HTTP client with a configurable base URL.
- Attach optional Bearer token to requests.
- Provide caller-scoped methods for order lookup and knowledge base search.
- Map HTTP status codes to domain errors.

Initialization parameters:
- http: shared httpx.AsyncClient instance.
- base_url: internal business API base URL.
- token: optional bearer token string.

HTTP behavior:
- GET orders/{id} with query parameter customer_id set to the caller’s external_id.
- POST kb/search with JSON body containing query and customer_id.
- Authorization header is added only when a token is configured.

Error mapping:
- 403 -> PermissionDeniedError.
- 404 -> BusinessError("order_not_found").
- Other non-200 -> BusinessError with HTTP code.
- Ownership check: if returned owner differs from caller’s external_id, raise PermissionDeniedError.

```mermaid
classDiagram
class BusinessClient {
-http AsyncClient
-base str
-token str?
+lookup_order(external_id, order_id) dict
+search_kb(external_id, query) dict
-_headers() dict
}
class BusinessError {
}
class PermissionDeniedError {
}
BusinessError <|-- PermissionDeniedError
BusinessClient --> BusinessError : raises
BusinessClient --> PermissionDeniedError : raises
```

**Diagram sources**
- [business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)

**Section sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

### CustomToolExecutor: Tool Execution and Durable Results
Responsibilities:
- Implement the custom tool execution hook for requires_action flows.
- Claim an outbox entry to ensure exactly-once execution per tool event.
- Dispatch known tools by name and validate inputs.
- Persist results before posting them back to the conversation.
- Post user.custom_tool_result events with stable idempotency keys.

Execution flow:
- Lookup order: validates order_id, calls BusinessClient.lookup_order with caller’s external_id.
- Search KB: validates query, calls BusinessClient.search_kb with caller’s external_id.
- Send WhatsApp message: validates text, uses outreach callback bound to the caller’s conversation, and sends with a stable client_msg_id derived from the tool event id.

Error handling:
- PermissionDeniedError -> returns a structured error response indicating permission denial.
- BusinessError -> returns a structured error response with details.
- Unknown tool names -> returns invalid_input-like error.

```mermaid
flowchart TD
Start(["Event received"]) --> Claim["Claim outbox entry"]
Claim --> DoneCheck{"Already done?"}
DoneCheck --> |Yes| Replay["Replay posted result"]
DoneCheck --> |No| Dispatch["Dispatch by tool name"]
Dispatch --> Validate["Validate inputs"]
Validate --> CallBiz["Call BusinessClient"]
CallBiz --> HandleErr{"Error?"}
HandleErr --> |PermissionDenied| ErrPerm["Return permission_denied"]
HandleErr --> |BusinessError| ErrBiz["Return business_error"]
HandleErr --> |Success| Persist["Persist result"]
Persist --> Post["Post user.custom_tool_result"]
Post --> End(["Done"])
Replay --> End
ErrPerm --> End
ErrBiz --> End
```

**Diagram sources**
- [executor.py:60-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L110)

**Section sources**
- [executor.py:32-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L32-L110)

### MCP Server: Tool Registration and Caller Scoping
Responsibilities:
- Register business tools on an MCPServer instance.
- Resolve effective customer from authenticated caller claims.
- Enforce caller scoping: identity credentials must match customer_id; workspace credentials require explicit customer_id.
- Translate BusinessError and PermissionDeniedError into MCP ToolError responses.

Registration:
- build_server(business) creates MCPServer and decorates functions with @server.tool.
- lookup_order and search_kb accept optional customer_id and enforce scoping.

Security:
- get_access_token provides the current access token claims.
- Identity-scoped tokens bind to external_id; mismatched customer_id is rejected.
- Workspace-scoped tokens do not have implicit caller; customer_id is mandatory.

```mermaid
sequenceDiagram
participant Client as "MCP Client"
participant Auth as "AuthContextMiddleware"
participant Srv as "MCPServer"
participant Scoped as "_scoped_customer"
participant Biz as "BusinessClient"
Client->>Srv : Call tool (lookup_order/search_kb)
Srv->>Auth : get_access_token()
Auth-->>Srv : Access token claims
Srv->>Scoped : Resolve customer_id
Scoped-->>Srv : Effective caller
Srv->>Biz : Invoke method with caller
Biz-->>Srv : Result or error
Srv-->>Client : Response or ToolError
```

**Diagram sources**
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

**Section sources**
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)

### TurnService: Integrating Tools into Conversations
Responsibilities:
- Manage identity/session lifecycle and silence window rollover.
- Submit user messages and consume SSE events until idle/end_turn.
- When business tools are enabled, construct ToolContext and CustomToolExecutor.
- Integrate RequiresActionHandler to resolve requires_action events and execute custom tools.

Integration points:
- If business and outbox are provided, create ToolContext with identity_id, session_id, external_id, conversation, and optional outreach callback.
- Pass CustomToolExecutor to RequiresActionHandler so agent-requested tools are executed in-turn.

```mermaid
sequenceDiagram
participant User as "User"
participant Turn as "TurnService"
participant Fwd as "ForwardClient"
participant RA as "RequiresActionHandler"
participant Exec as "CustomToolExecutor"
User->>Turn : run_turn(text)
Turn->>Fwd : submit_event(USER_MESSAGE)
Fwd-->>Turn : SSE events
alt requires_action
Turn->>RA : handle(event)
RA->>Exec : __call__(event)
Exec->>Fwd : submit_event(USER_CUSTOM_TOOL_RESULT)
end
Fwd-->>Turn : agent.message, end_turn
Turn-->>User : reply text
```

**Diagram sources**
- [turn.py:119-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L119-L187)
- [executor.py:60-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L60-L110)

**Section sources**
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)

### Application Composition: Initializing Clients and Mounting MCP
Responsibilities:
- Build shared httpx.AsyncClient.
- Initialize TokenManager, AdminClient, ForwardClient.
- Conditionally initialize BusinessClient when b3_business_api_base_url is set.
- Build and mount MCP app when business API is available.
- Wire TurnService with business and outbox.

Configuration usage:
- Business API base URL: b3_business_api_base_url.
- Business API token: b3_business_api_token (optional).

```mermaid
flowchart TD
Start(["Startup"]) --> InitHTTP["Create shared httpx.AsyncClient"]
InitHTTP --> InitTokens["Initialize TokenManager"]
InitTokens --> InitClients["AdminClient, ForwardClient"]
InitClients --> BizCheck{"Business API configured?"}
BizCheck --> |Yes| BizInit["Build BusinessClient"]
BizInit --> MCPSrv["Build MCPServer + MCP app"]
BizCheck --> |No| SkipBiz["Skip business tools"]
MCPSrv --> Mount["Mount MCP at mcp_mount_path"]
SkipBiz --> TurnInit["Build TurnService without business"]
Mount --> TurnInit
TurnInit --> Serve["Start HTTP server"]
Serve --> End(["Running"])
```

**Diagram sources**
- [app.py:73-137](file://b3-qoder-backend/src/b3_backend/app.py#L73-L137)
- [config.py:46-47](file://b3-qoder-backend/src/b3_backend/config.py#L46-L47)

**Section sources**
- [app.py:73-137](file://b3-qoder-backend/src/b3_backend/app.py#L73-L137)
- [config.py:46-47](file://b3-qoder-backend/src/b3_backend/config.py#L46-L47)

## Dependency Analysis
- BusinessClient depends on httpx.AsyncClient and exposes domain-specific methods.
- CustomToolExecutor depends on OutboxRepo, ForwardClient, BusinessClient, and ToolContext.
- MCP Server depends on MCPServer, auth middleware, and BusinessClient.
- TurnService depends on AdminClient, ForwardClient, MappingRepo, DedupRepo, CursorRepo, Settings, BusinessClient, OutboxRepo, and CustomToolExecutor.
- App composition ties everything together and conditionally enables MCP based on configuration.

```mermaid
graph LR
Config["Settings"] --> App["app.run"]
App --> Biz["BusinessClient"]
App --> MCP["MCPServer"]
App --> Turn["TurnService"]
Turn --> Exec["CustomToolExecutor"]
Exec --> Biz
MCP --> Biz
Turn --> Fwd["ForwardClient"]
```

**Diagram sources**
- [app.py:73-137](file://b3-qoder-backend/src/b3_backend/app.py#L73-L137)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [app.py:73-137](file://b3-qoder-backend/src/b3_backend/app.py#L73-L137)
- [turn.py:59-187](file://b3-qoder-backend/src/b3_backend/forward/turn.py#L59-L187)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

## Performance Considerations
- Shared HTTP client: A single httpx.AsyncClient is reused across components to reduce connection overhead.
- Idempotency: ForwardClient uses Idempotency-Key headers for retries and crash recovery; CustomToolExecutor persists results before posting to avoid re-execution of business actions.
- Retry strategy: ForwardClient implements exponential backoff for transient errors (429/5xx) and SAT refresh on 401.
- Timeout control: TurnService enforces forward_turn_timeout_seconds to prevent long-running turns.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Permission denied: Occurs when caller lacks access to a resource or when order ownership does not match the caller’s external_id. Check caller scoping and ensure correct customer_id in MCP calls.
- Order not found: Business API returns 404; verify order_id and customer_id alignment.
- Unknown tool: CustomToolExecutor returns an error for unrecognized tool names; confirm tool name matches supported operations.
- Outreach unavailable: send_whatsapp_message requires an outreach callback bound to the caller’s conversation; ensure the adapter binds it correctly.
- MCP unauthenticated: _scoped_customer raises ToolError if no access token is present; verify bearer authentication and token registry configuration.

Operational checks:
- Verify b3_business_api_base_url and b3_business_api_token are set when enabling business tools.
- Confirm MCP allowed_hosts and transport security settings are configured appropriately for DNS rebinding protection.
- Inspect logs for tool denials and business errors surfaced by CustomToolExecutor.

**Section sources**
- [executor.py:79-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L110)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

## Conclusion
The tool registration and definition system combines in-conversation custom tools with MCP-based tool discovery. BusinessClient encapsulates safe, caller-scoped access to internal APIs, while CustomToolExecutor ensures durable, idempotent execution within turns. The MCP server enforces strict caller scoping and permission checks, translating domain errors into MCP ToolError responses. Proper configuration of business API endpoints and tokens enables secure, scalable tool usage across both conversational and external contexts.

[No sources needed since this section summarizes without analyzing specific files]
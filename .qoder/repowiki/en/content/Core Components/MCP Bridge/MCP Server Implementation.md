# MCP Server Implementation

<cite>
**Referenced Files in This Document**   
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py)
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
This document explains the MCP server implementation that exposes Streamable HTTP endpoints for business tools, with caller-scoped authorization and secure transport configuration. It covers:
- MCPServer initialization and tool registration via decorators
- The build_server function that registers lookup_order and search_kb
- Stateless HTTP configuration and JSON response handling
- Transport security settings (DNS rebinding protection, allowed hosts and origins)
- Bearer authentication and identity/workspace scoping
- Integration with BusinessClient and error handling patterns
- Performance considerations for concurrent tool execution

## Project Structure
The MCP bridge is implemented under mcp_bridge and integrates with the main FastAPI application or runs standalone. Key files:
- mcp_bridge/server.py: MCPServer creation, tool decorators, Streamable HTTP app builder
- mcp_bridge/auth.py: Bearer token registry and ASGI middleware to set authenticated context
- tools/business.py: BusinessClient wrapper around internal APIs with permission checks
- tools/executor.py: Custom tool executor for a different flow (SSE-based), included for context
- app.py: Composition root wiring BusinessClient and mounting the MCP app
- config.py: Settings including MCP tokens, allowed hosts, and mount path
- mcp_bridge/__main__.py: Standalone entrypoint for running the MCP service alone

```mermaid
graph TB
subgraph "MCP Bridge"
S["mcp_bridge/server.py<br/>MCPServer + Streamable HTTP"]
A["mcp_bridge/auth.py<br/>Bearer auth + TokenRegistry"]
end
subgraph "Business Layer"
B["tools/business.py<br/>BusinessClient"]
E["tools/executor.py<br/>CustomToolExecutor (context)"]
end
subgraph "Application"
APP["app.py<br/>FastAPI composition"]
CFG["config.py<br/>Settings"]
MAIN["mcp_bridge/__main__.py<br/>Standalone entrypoint"]
end
APP --> S
APP --> B
APP --> CFG
MAIN --> S
MAIN --> CFG
S --> A
S --> B
E --> B
```

**Diagram sources**
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [config.py:36-47](file://b3-qoder-backend/src/b3_backend/config.py#L36-L47)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)

**Section sources**
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [app.py:1-177](file://b3-qoder-backend/src/b3_backend/app.py#L1-L177)
- [config.py:1-78](file://b3-qoder-backend/src/b3_backend/config.py#L1-L78)
- [__main__.py:1-58](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L1-L58)

## Core Components
- MCPServer and Streamable HTTP: Created by build_server and configured via streamable_http_app with stateless HTTP and JSON responses.
- Tool decorators: @server.tool registers lookup_order and search_kb with descriptions and parameter validation.
- Authentication: McpAuthASGI validates Authorization: Bearer tokens using TokenRegistry and sets AuthContextMiddleware scope.
- Business integration: BusinessClient wraps internal HTTP calls with permission checks and error mapping.
- Configuration: Settings define MCP mount path, workspace and identity tokens, and allowed hosts.

Key responsibilities:
- server.py: Tool registration, scoping helper, Streamable HTTP app builder
- auth.py: Bearer token resolution and ASGI middleware
- business.py: Business API client with permission enforcement
- app.py: Wiring BusinessClient and mounting MCP app into FastAPI
- __main__.py: Standalone server lifecycle and session manager management

**Section sources**
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [app.py:103-126](file://b3-qoder-backend/src/b3_backend/app.py#L103-L126)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)

## Architecture Overview
The MCP server provides Streamable HTTP endpoints guarded by bearer authentication. Requests are processed statelessly; each request resolves the caller from the access token claims and enforces customer scoping before invoking BusinessClient methods.

```mermaid
sequenceDiagram
participant Client as "Qoder Client"
participant ASGI as "McpAuthASGI"
participant SDK as "MCPServer.streamable_http_app"
participant Tools as "lookup_order / search_kb"
participant Biz as "BusinessClient"
Client->>ASGI : HTTP request with Authorization : Bearer <token>
ASGI->>ASGI : Resolve token -> CallerScope
ASGI->>SDK : Set scope["user"] = AuthenticatedUser(access)
SDK->>Tools : Invoke tool with parameters
Tools->>Tools : _scoped_customer(customer_id)
Tools->>Biz : Call business method (caller-scoped)
Biz-->>Tools : Return data or raise PermissionDeniedError/BusinessError
Tools-->>SDK : Return dict or raise ToolError
SDK-->>Client : JSON response
```

**Diagram sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

## Detailed Component Analysis

### MCPServer Initialization and Tool Registration
- build_server constructs an MCPServer instance and registers two tools:
  - lookup_order(order_id, customer_id=None): Looks up an order for the calling customer. Identity credentials bind external_id; workspace credentials require explicit customer_id.
  - search_kb(query, customer_id=None): Searches the knowledge base for the calling customer with the same scoping rules.
- Each tool uses a description string and validates inputs implicitly via Python typing and explicit checks inside the tool bodies. Errors from BusinessClient are mapped to ToolError.

```mermaid
flowchart TD
Start(["build_server"]) --> CreateServer["Create MCPServer('b3-business-tools')"]
CreateServer --> RegisterLookup["Register 'lookup_order' tool"]
CreateServer --> RegisterSearch["Register 'search_kb' tool"]
RegisterLookup --> ScopedCustomer["_scoped_customer(customer_id)"]
RegisterSearch --> ScopedCustomer
ScopedCustomer --> ValidateClaims{"Identity or Workspace?"}
ValidateClaims --> |Identity| BindExternal["Bind external_id from claims"]
ValidateClaims --> |Workspace| RequireCust["Require explicit customer_id"]
BindExternal --> CallBusiness["Call BusinessClient"]
RequireCust --> CallBusiness
CallBusiness --> MapErrors["Map PermissionDeniedError/BusinessError to ToolError"]
MapErrors --> End(["Return MCPServer"])
```

**Diagram sources**
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

**Section sources**
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)

### Stateless HTTP Configuration and JSON Responses
- The Streamable HTTP app is created with:
  - stateless_http=True: Each request runs the server in a task spawned under the request context, ensuring the caller contextvar reaches the tool call.
  - json_response=True: Responses are returned as JSON objects.
  - transport_security: Optional DNS rebinding protection and allowed hosts/origins when allowed_hosts is provided.

```mermaid
flowchart TD
BuildApp["build_mcp_app(server, registry, path, allowed_hosts)"] --> SecurityCheck{"allowed_hosts provided?"}
SecurityCheck --> |Yes| ConfigureSecurity["TransportSecuritySettings(enable_dns_rebinding_protection=True,<br/>allowed_hosts, allowed_origins)"]
SecurityCheck --> |No| NoSecurity["security = None"]
ConfigureSecurity --> StreamableHTTP["server.streamable_http_app(stateless_http=True,<br/>json_response=True, transport_security=security)"]
NoSecurity --> StreamableHTTP
StreamableHTTP --> WrapAuth["Wrap with McpAuthASGI(AuthContextMiddleware(app), registry)"]
WrapAuth --> ReturnApp["Return ASGIApp"]
```

**Diagram sources**
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

**Section sources**
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

### Transport Security Settings
- When allowed_hosts is set, TransportSecuritySettings enables DNS rebinding protection and defines allowed_origins derived from allowed_hosts for both http and https schemes.
- If not set, security remains None, relying on default behavior.

```mermaid
classDiagram
class TransportSecuritySettings {
+bool enable_dns_rebinding_protection
+list allowed_hosts
+list allowed_origins
}
```

**Diagram sources**
- [server.py:96-104](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L96-L104)

**Section sources**
- [server.py:96-104](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L96-L104)

### Bearer Authentication and Scoping
- TokenRegistry maps static bearer tokens to CallerScope:
  - workspace: shared service credential without external_id
  - identity: per-end-user credential with external_id bound to the user
- McpAuthASGI validates Authorization headers, returns 401 if invalid, otherwise sets scope["user"] with AuthenticatedUser containing AccessToken and claims.
- get_access_token() in tools reads the access token from the context to enforce scoping rules.

```mermaid
classDiagram
class TokenRegistry {
+resolve(authorization) CallerScope?
}
class CallerScope {
+string kind
+string token
+string external_id
}
class McpAuthASGI {
+__call__(scope, receive, send)
}
class AuthenticatedUser {
+AccessToken access
}
TokenRegistry --> CallerScope : "returns"
McpAuthASGI --> AuthenticatedUser : "sets scope['user']"
```

**Diagram sources**
- [auth.py:31-63](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L63)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)

**Section sources**
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)

### BusinessClient Integration and Error Handling
- BusinessClient wraps HTTP requests to internal APIs:
  - lookup_order: GET /orders/{order_id}?customer_id={external_id}; enforces ownership by checking returned customer_id
  - search_kb: POST /kb/search with query and customer_id
- Error mapping:
  - HTTP 403 -> PermissionDeniedError
  - HTTP 404 -> BusinessError("order_not_found")
  - Other non-200 -> BusinessError with status code
- In MCP tools, BusinessError and PermissionDeniedError are converted to ToolError for consistent MCP error reporting.

```mermaid
flowchart TD
ToolCall["Tool invocation (lookup_order/search_kb)"] --> ScopeCheck["_scoped_customer(customer_id)"]
ScopeCheck --> BizCall["BusinessClient.method(external_id, params)"]
BizCall --> StatusCheck{"HTTP status"}
StatusCheck --> |200| ParseBody["Parse JSON body"]
StatusCheck --> |403| RaisePerm["Raise PermissionDeniedError"]
StatusCheck --> |404| RaiseNotFound["Raise BusinessError('order_not_found')"]
StatusCheck --> |Other| RaiseBizErr["Raise BusinessError(failed: HTTP ...)"]
ParseBody --> OwnershipCheck{"owner == external_id?"}
OwnershipCheck --> |No| RaisePerm
OwnershipCheck --> |Yes| ReturnData["Return data"]
RaisePerm --> MapToToolErr["Map to ToolError('permission_denied: ...')"]
RaiseBizErr --> MapToToolErr
ReturnData --> ToolResult["Return dict"]
```

**Diagram sources**
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)
- [server.py:57-79](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L57-L79)

**Section sources**
- [business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)
- [server.py:57-79](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L57-L79)

### Tool Definition Examples and Parameter Validation
- lookup_order:
  - Parameters: order_id (required string), customer_id (optional string)
  - Description: Lookup one order by id for the calling customer; identity credentials bound to customer; workspace credentials must pass customer_id explicitly.
  - Validation: Implicit via type hints; explicit check in executor for order_id presence and type.
- search_kb:
  - Parameters: query (required string), customer_id (optional string)
  - Description: Search the permissioned knowledge base for the calling customer; same caller scoping as lookup_order.
  - Validation: Implicit via type hints; explicit check in executor for query presence and non-empty.

Note: The MCP tools rely on Python typing and the scoping helper; the executor demonstrates explicit validation patterns used elsewhere in the system.

**Section sources**
- [server.py:50-79](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L50-L79)
- [executor.py:79-103](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L79-L103)

### Application Wiring and Lifecycle
- app.py composes the application:
  - Creates BusinessClient if b3_business_api_base_url is set
  - Builds MCPServer and Streamable HTTP app with registry_from_settings and allowed_hosts
  - Mounts the MCP app at settings.mcp_mount_path
  - Ensures the session manager runs within the lifespan when mounted
- __main__.py provides a standalone entrypoint:
  - Requires B3_BUSINESS_API_BASE_URL
  - Creates BusinessClient and mounts the MCP app
  - Runs the session manager in the lifespan

```mermaid
sequenceDiagram
participant App as "FastAPI app"
participant MCP as "MCP ASGIApp"
participant SM as "StreamableHTTPSessionManager"
App->>MCP : Mount at mcp_mount_path
Note over App,MCP : Mount skips sub-app lifespan
App->>SM : run() in lifespan
SM-->>App : Session manager active during lifespan
```

**Diagram sources**
- [app.py:46-63](file://b3-qoder-backend/src/b3_backend/app.py#L46-L63)
- [app.py:119-126](file://b3-qoder-backend/src/b3_backend/app.py#L119-L126)
- [__main__.py:27-50](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L50)

**Section sources**
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [app.py:119-126](file://b3-qoder-backend/src/b3_backend/app.py#L119-L126)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)

## Dependency Analysis
The MCP server depends on:
- mcp.server.mcpserver.MCPServer for tool registration and Streamable HTTP
- mcp.server.auth.middleware.auth_context for get_access_token
- starlette.types.ASGIApp for mounting
- b3_backend.mcp_bridge.auth for bearer auth and token registry
- b3_backend.tools.business.BusinessClient for business operations

```mermaid
graph LR
MCPServer["MCPServer"] --> StreamableHTTP["streamable_http_app"]
StreamableHTTP --> McpAuthASGI["McpAuthASGI"]
McpAuthASGI --> TokenRegistry["TokenRegistry"]
StreamableHTTP --> BusinessClient["BusinessClient"]
BusinessClient --> HTTPX["httpx.AsyncClient"]
```

**Diagram sources**
- [server.py:18-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L18-L25)
- [server.py:105-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L105-L116)
- [business.py:9-31](file://b3-qoder-backend/src/b3_backend/tools/business.py#L9-L31)

**Section sources**
- [server.py:18-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L18-L25)
- [business.py:9-31](file://b3-qoder-backend/src/b3_backend/tools/business.py#L9-L31)

## Performance Considerations
- Stateless HTTP: stateless_http=True ensures each request runs independently, avoiding shared mutable state across requests and enabling concurrency safety.
- Concurrent tool execution: Since tools are async and stateless, multiple requests can be handled concurrently without contention on server state.
- BusinessClient uses a shared httpx.AsyncClient, which is efficient for connection pooling and reduces overhead under load.
- Error mapping to ToolError avoids raising unhandled exceptions, allowing the MCP framework to manage retries and backpressure appropriately.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unauthorized requests: Ensure Authorization: Bearer token matches a registered workspace or identity token. Check TokenRegistry configuration and environment variables.
- Customer ID mismatch: For identity credentials, customer_id must match the bound external_id; otherwise, a ToolError is raised.
- Permission denied: BusinessClient raises PermissionDeniedError for 403 responses or ownership mismatches; verify caller permissions and resource ownership.
- Missing business API: If b3_business_api_base_url is not set, the MCP app will not be mounted; configure the setting or use the standalone entrypoint with required env vars.

**Section sources**
- [auth.py:50-63](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L50-L63)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)
- [app.py:116-126](file://b3-qoder-backend/src/b3_backend/app.py#L116-L126)

## Conclusion
The MCP server implementation provides a secure, stateless Streamable HTTP interface for business tools with robust caller scoping and error handling. It integrates seamlessly with the main FastAPI application or runs standalone, leveraging bearer authentication and transport security settings to protect against common threats. The design emphasizes clarity, safety, and performance through stateless processing and efficient HTTP client usage.

[No sources needed since this section summarizes without analyzing specific files]
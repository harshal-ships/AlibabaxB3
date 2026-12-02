# MCP Bridge & Protocol Integration

<cite>
**Referenced Files in This Document**
- [__main__.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py)
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [business.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [executor.py](file://b3-qoder-backend/src/b3_backend/tools/executor.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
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
This document explains the Model Context Protocol (MCP) bridge implementation that exposes business tools over Streamable HTTP. It covers server setup, tool registration, authentication scoping for workspace and identity callers, standalone versus mounted deployment options, session management, integration with the business tools framework, protocol features such as tool discovery, parameter validation, and result serialization, client integration patterns, security considerations, and performance and monitoring guidance.

## Project Structure
The MCP bridge is implemented under the `mcp_bridge` package and integrates with the main application lifecycle and the business tools layer.

```mermaid
graph TB
subgraph "MCP Bridge"
A["mcp_bridge/__main__.py<br/>Standalone entrypoint"]
B["mcp_bridge/server.py<br/>MCPServer + Streamable HTTP app"]
C["mcp_bridge/auth.py<br/>Bearer auth + TokenRegistry"]
end
subgraph "Business Tools"
D["tools/business.py<br/>BusinessClient"]
E["tools/executor.py<br/>CustomToolExecutor"]
end
subgraph "App Lifecycle"
F["app.py<br/>build_app + run"]
G["config.py<br/>Settings"]
end
A --> B
A --> C
A --> D
B --> C
B --> D
F --> B
F --> C
F --> D
G --> A
G --> F
```

**Diagram sources**
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

**Section sources**
- [__main__.py:1-58](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L1-L58)
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [app.py:1-177](file://b3-qoder-backend/src/b3_backend/app.py#L1-L177)
- [config.py:1-78](file://b3-qoder-backend/src/b3_backend/config.py#L1-L78)

## Core Components
- Standalone entrypoint: launches a FastAPI process, mounts the MCP ASGI app at a configurable path, constructs the BusinessClient, builds the MCPServer, and runs the session manager during lifespan.
- Server builder: creates an MCPServer instance, registers tools, and builds a bearer-guarded Streamable HTTP app with optional host allowlist and DNS rebinding protection.
- Authentication: resolves static Vault bearer tokens into caller scopes (workspace or identity), sets access token claims, and injects them into the request scope so tools can read authenticated context.
- Business client: calls internal business endpoints with caller-scoped parameters and enforces ownership checks before returning results.
- App composition: mounts the MCP app inside the main application and ensures the session manager is started; conditionally enables MCP when the business API base URL is configured.
- Configuration: provides environment-driven settings for mount path, allowed hosts, workspace and identity tokens, and business API connectivity.

**Section sources**
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [config.py:36-47](file://b3-qoder-backend/src/b3_backend/config.py#L36-L47)

## Architecture Overview
The MCP bridge exposes a single Streamable HTTP endpoint guarded by bearer authentication. Tools are registered on an MCPServer and call into a BusinessClient. The same server can be mounted inside the main application or run standalone.

```mermaid
sequenceDiagram
participant Client as "MCP Client"
participant Mount as "FastAPI / Mount"
participant Auth as "McpAuthASGI"
participant SDK as "MCPServer Streamable HTTP"
participant Tool as "Registered Tool"
participant Biz as "BusinessClient"
Client->>Mount : HTTP request to mcp_mount_path
Mount->>Auth : Forward ASGI scope
Auth->>Auth : Resolve Bearer token -> CallerScope
Auth->>SDK : Inject AccessToken into scope
SDK->>Tool : Invoke tool with validated params
Tool->>Biz : Call business API with caller external_id
Biz-->>Tool : Result or error
Tool-->>SDK : Structured content or ToolError
SDK-->>Client : JSON response per MCP Streamable HTTP
```

**Diagram sources**
- [__main__.py:27-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L54)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

## Detailed Component Analysis

### MCP Server Setup and Tool Registration
- An MCPServer is created with a service name and two tools: order lookup and knowledge base search.
- Each tool validates inputs, resolves the effective customer from the authenticated context, and delegates to the BusinessClient.
- Errors from the business layer are converted to MCP ToolError responses.

```mermaid
flowchart TD
Start(["Tool Entry"]) --> Validate["Validate input parameters"]
Validate --> Scope["Resolve caller from auth context"]
Scope --> CallBiz["Call BusinessClient"]
CallBiz --> BizOK{"Business OK?"}
BizOK --> |Yes| Serialize["Serialize structured content"]
BizOK --> |No| MapErr["Map to ToolError"]
Serialize --> End(["Return MCP result"])
MapErr --> End
```

**Diagram sources**
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)

### Authentication Scoping: Workspace vs Identity
- Static Vault bearer tokens are resolved into a CallerScope:
  - Workspace token: shared service scope; tools must receive an explicit customer_id.
  - Identity token: bound to an external_id; mismatching customer_id is rejected.
- The resolved token becomes an AccessToken with kind and external_id claims, injected into the ASGI scope so tools can access it via the MCP auth context.

```mermaid
classDiagram
class TokenRegistry {
+resolve(authorization) CallerScope
}
class CallerScope {
+kind : "workspace" | "identity"
+token : string
+external_id : string?
}
class McpAuthASGI {
+__call__(scope, receive, send)
}
TokenRegistry --> CallerScope : "returns"
McpAuthASGI --> TokenRegistry : "uses"
```

**Diagram sources**
- [auth.py:31-63](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L63)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)

**Section sources**
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)

### Deployment Options: Standalone vs Mounted
- Standalone: the module entrypoint starts a FastAPI process, mounts the MCP app at a configurable path, and runs the session manager during lifespan.
- Mounted: the main application composes the MCP app and passes the session manager to ensure it is started; MCP is enabled only when the business API base URL is set.

```mermaid
flowchart LR
A["Standalone __main__"] --> M["Mount MCP at mcp_mount_path"]
M --> S["Run session_manager.run()"]
B["Main app build_app"] --> N["Mount MCP at mcp_mount_path"]
N --> O["Pass session_manager to lifespan"]
```

**Diagram sources**
- [__main__.py:27-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L54)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)

**Section sources**
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)

### Session Management for MCP Connections
- The Streamable HTTP server uses a session manager. Because Starlette’s Mount skips the sub-app lifespan, the mounting application must explicitly start the session manager.
- In standalone mode, the lifespan wraps the session manager around the mounted app.
- In mounted mode, the main app receives the session manager and starts it during its own lifespan.

**Section sources**
- [__main__.py:27-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L54)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [server.py:91-95](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L91-L95)

### Integration with the Business Tools Framework
- Tools delegate to BusinessClient, which sends caller-scoped requests to internal business endpoints.
- Ownership checks are enforced locally: if the returned resource belongs to another customer, a permission error is raised.
- The executor layer demonstrates how custom tool events map to business actions, validate inputs, persist durable results, and post results back to the agent channel.

```mermaid
sequenceDiagram
participant Tool as "MCP Tool"
participant Biz as "BusinessClient"
participant Internal as "Internal Business API"
Tool->>Biz : lookup_order(external_id, order_id)
Biz->>Internal : GET /orders/{order_id}?customer_id=...
Internal-->>Biz : 200 + owner check
Biz-->>Tool : Order data or PermissionDeniedError
```

**Diagram sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)

**Section sources**
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)

### Protocol-Specific Features
- Tool discovery: provided by the MCP SDK through the MCPServer; clients can enumerate tools exposed by the service.
- Parameter validation: performed in each tool wrapper before calling the business layer; invalid inputs return structured errors.
- Result serialization: MCP Streamable HTTP returns JSON responses with structured content for successful calls or ToolError for failures.

**Section sources**
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)
- [server.py:105-112](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L105-L112)

### MCP Client Integration and Invocation Patterns
- Clients connect using the MCP Streamable HTTP client against the mounted or standalone endpoint.
- Calls include the Authorization header with a valid Vault static_bearer token.
- For identity-scoped calls, no customer_id should be passed or it must match the token’s external_id; for workspace-scoped calls, customer_id must be provided.

```mermaid
sequenceDiagram
participant Client as "MCP Client"
participant Server as "MCP Streamable HTTP"
participant Auth as "TokenRegistry"
participant Tool as "lookup_order"
participant Biz as "BusinessClient"
Client->>Server : POST /mcp/ with Bearer token
Server->>Auth : Resolve token
Auth-->>Server : CallerScope
Server->>Tool : Invoke with validated args
Tool->>Biz : Call with caller external_id
Biz-->>Tool : Result
Tool-->>Client : Structured content
```

**Diagram sources**
- [__main__.py:27-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L54)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

### Security Considerations for MCP Endpoints
- Bearer-only authentication with constant-time comparison for tokens.
- Workspace tokens require explicit customer_id; identity tokens bind to external_id and reject mismatches.
- Optional transport security: DNS rebinding protection and allowed hosts/origins when deployed behind a public domain.
- No token configuration defaults to 401 unauthorized for all requests.

**Section sources**
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [server.py:96-104](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L96-L104)
- [config.py:36-47](file://b3-qoder-backend/src/b3_backend/config.py#L36-L47)

## Dependency Analysis
The MCP bridge depends on configuration, authentication registry, MCP SDK components, and the business client.

```mermaid
graph TB
CFG["config.py<br/>Settings"]
AUTH["auth.py<br/>TokenRegistry + McpAuthASGI"]
SRV["server.py<br/>build_server + build_mcp_app"]
BUS["business.py<br/>BusinessClient"]
APP["app.py<br/>build_app + run"]
MAIN["__main__.py<br/>standalone entrypoint"]
CFG --> AUTH
CFG --> APP
CFG --> MAIN
AUTH --> SRV
SRV --> BUS
APP --> SRV
MAIN --> SRV
MAIN --> BUS
```

**Diagram sources**
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)

**Section sources**
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)

## Performance Considerations
- Stateless HTTP mode: each request runs the server in a task spawned under the request context, ensuring the caller contextvar reaches the tool call without long-lived per-request state.
- Shared httpx client: both standalone and mounted modes construct a single httpx.AsyncClient for business calls to reduce connection overhead.
- Constant-time token comparison: avoids timing side channels while resolving tokens.
- Host allowlist and DNS rebinding protection: reduces risk of SSRF-like attacks when exposing the endpoint publicly.
- Monitoring recommendations:
  - Instrument business API latency and error rates upstream.
  - Log tool invocations, permission denials, and mapping of ToolError details.
  - Track session manager lifecycle events and startup/shutdown durations.
  - Add metrics for bearer resolution success/failure and allowed-host rejections.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
- Unauthorized requests: verify Authorization header scheme is “Bearer” and the token matches a registered workspace or identity token.
- Missing customer_id for workspace calls: ensure workspace-scoped tokens pass customer_id explicitly.
- Identity mismatch: do not pass a customer_id that differs from the token’s external_id; remove it or use the correct value.
- Business errors: check upstream business API status codes and ownership checks; local permission errors surface as structured errors.
- Mount lifespan issues: confirm the mounting application starts the session manager; otherwise MCP sessions may fail to initialize.

**Section sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [__main__.py:27-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L54)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)

## Conclusion
The MCP bridge provides a secure, scalable way to expose business tools over MCP Streamable HTTP. It supports both standalone and mounted deployments, enforces strict caller scoping for workspace and identity credentials, and integrates cleanly with the business tools framework. With proper configuration of tokens, allowed hosts, and session manager lifecycle, teams can safely integrate MCP clients, discover tools, validate parameters, and serialize results while maintaining strong security and observability.
# MCP Bridge

<cite>
**Referenced Files in This Document**
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [__main__.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py)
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
The Model Context Protocol (MCP) Bridge exposes business tools through the MCP standard so that Qoder Cloud Agents can call them as MCP servers. The bridge provides:
- A Streamable HTTP MCP server with bearer authentication.
- Tool registration and discovery for order lookup and knowledge-base search.
- Caller scoping based on workspace or identity credentials.
- Two deployment modes: mounted inside the main application and standalone.
- Translation of MCP requests into secure, caller-scoped tool executions.
- Isolation of tool context per request using stateless MCP sessions.

This document explains how the bridge is built, how it authenticates callers, how tools are scoped and executed, and how to deploy, integrate, and troubleshoot it.

## Project Structure
The MCP Bridge lives under `b3_backend.mcp_bridge` and integrates with the business tool layer and the main application lifecycle.

```mermaid
graph TB
subgraph "MCP Bridge"
S["mcp_bridge.server<br/>MCPServer + tools"]
A["mcp_bridge.auth<br/>Bearer guard + TokenRegistry"]
M["mcp_bridge.__main__<br/>Standalone entrypoint"]
end
subgraph "Business Layer"
B["tools.business.BusinessClient<br/>HTTP client + ownership check"]
E["tools.executor.CustomToolExecutor<br/>Custom tool handler"]
end
subgraph "Application"
APP["app.build_app / app.run<br/>Mounts MCP at mcp_mount_path"]
CFG["config.Settings<br/>mcp_* settings"]
end
CFG --> APP
CFG --> M
APP --> S
M --> S
S --> A
S --> B
E --> B
```

**Diagram sources**
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [config.py:36-47](file://b3-qoder-backend/src/b3_backend/config.py#L36-L47)

**Section sources**
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [__main__.py:1-58](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L1-L58)
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [app.py:1-177](file://b3-qoder-backend/src/b3_backend/app.py#L1-L177)
- [config.py:1-78](file://b3-qoder-backend/src/b3_backend/config.py#L1-L78)

## Core Components
- MCP Server and Tools
  - Builds an MCPServer named `b3-business-tools`.
  - Registers `lookup_order` and `search_kb`, both enforcing caller scoping before calling the business client.
  - Uses stateless HTTP mode so each request runs under its own task and access token context.

- Authentication and Scoping
  - `TokenRegistry` matches a static `Authorization: Bearer <token>` against a workspace token or per-user identity tokens.
  - `McpAuthASGI` wraps the MCP app, sets `scope["user"]` with an `AccessToken`, and forwards to the SDK’s `AuthContextMiddleware`.
  - `_scoped_customer` enforces identity binding via claims and requires explicit `customer_id` for workspace calls.

- Business Client
  - Calls internal business endpoints with the caller’s `external_id`.
  - Enforces ownership checks and maps HTTP errors to domain errors surfaced to agents.

- Custom Tool Executor
  - Executes custom tools outside the MCP path when invoked by the agent loop.
  - Persists results before posting back, ensuring crash-safe replay semantics.

- Deployment Modes
  - Mounted: the main app mounts the MCP ASGI app at `settings.mcp_mount_path` and runs the session manager in the parent lifespan.
  - Standalone: `python -m b3_backend.mcp_bridge` builds the same server and mounts it under a FastAPI process.

**Section sources**
- [server.py:28-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L116)
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)
- [executor.py:32-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L32-L110)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)

## Architecture Overview
The bridge sits between Qoder Cloud Agents and internal business systems. Agents connect over Streamable HTTP; the bridge authenticates the caller, resolves the effective customer, and executes tools safely.

```mermaid
sequenceDiagram
participant Agent as "Qoder Agent"
participant Bridge as "MCP Bridge (Streamable HTTP)"
participant Auth as "McpAuthASGI + TokenRegistry"
participant Server as "MCPServer + Tools"
participant Biz as "BusinessClient"
Agent->>Bridge : "HTTP request with Authorization : Bearer <token>"
Bridge->>Auth : "Validate bearer token"
Auth-->>Bridge : "Set scope['user'] with AccessToken"
Bridge->>Server : "Route to streamable_http_path"
Server->>Server : "_scoped_customer(customer_id)"
alt Identity credential
Server->>Server : "Reject if customer_id != external_id"
else Workspace credential
Server->>Server : "Require customer_id"
end
Server->>Biz : "Call business API with caller.external_id"
Biz-->>Server : "Result or error"
Server-->>Agent : "Structured MCP result or ToolError"
```

**Diagram sources**
- [server.py:28-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L116)
- [auth.py:50-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L50-L101)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

## Detailed Component Analysis

### MCP Server and Tool Registration
- `build_server(business)` creates the MCPServer and registers two tools:
  - `lookup_order(order_id, customer_id?)`
  - `search_kb(query, customer_id?)`
- Each tool resolves the caller via `_scoped_customer`, then delegates to `BusinessClient`.
- Errors from the business layer are converted to MCP `ToolError` values.

```mermaid
flowchart TD
Start(["Tool Call"]) --> Resolve["Resolve caller via _scoped_customer"]
Resolve --> CheckKind{"Credential kind?"}
CheckKind --> |identity| BindCheck["Verify customer_id == external_id"]
CheckKind --> |workspace| RequireCid["Require customer_id"]
BindCheck --> CallBiz["Call BusinessClient"]
RequireCid --> CallBiz
CallBiz --> Result{"Success?"}
Result --> |Yes| Return["Return structured content"]
Result --> |No| MapErr["Map to ToolError"]
MapErr --> Return
```

**Diagram sources**
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

**Section sources**
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)

### Authentication and Caller Scoping
- `TokenRegistry.resolve(authorization)` parses the bearer token and returns a `CallerScope`:
  - `kind="workspace"` for the shared service token.
  - `kind="identity"` with `external_id` for per-user tokens.
- `McpAuthASGI` rejects unauthenticated requests with 401 and injects an `AccessToken` into `scope["user"]`.
- `_scoped_customer` enforces:
  - Identity tokens must match the requested `customer_id`.
  - Workspace tokens require explicit `customer_id`.

```mermaid
classDiagram
class TokenRegistry {
+resolve(authorization) CallerScope
}
class McpAuthASGI {
+__call__(scope, receive, send)
}
class CallerScope {
+kind : "workspace" | "identity"
+token : str
+external_id : str?
}
class AccessToken {
+token : str
+client_id : str
+scopes : list
+claims : dict
}
McpAuthASGI --> TokenRegistry : "validates bearer"
TokenRegistry --> CallerScope : "returns"
McpAuthASGI --> AccessToken : "creates"
```

**Diagram sources**
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)

**Section sources**
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)

### Business Client and Ownership Enforcement
- `BusinessClient` sends the caller’s `external_id` to internal APIs.
- It converts HTTP responses into domain errors:
  - `PermissionDeniedError` for 403 or mismatched ownership.
  - `BusinessError` for other failures.
- Ownership is enforced locally even if upstream behavior changes.

```mermaid
flowchart TD
In(["lookup_order(external_id, order_id)"]) --> Request["GET /orders/{order_id}?customer_id=external_id"]
Request --> Status{"HTTP status"}
Status --> |200| OwnerCheck["Compare response.customer_id == external_id"]
OwnerCheck --> |Match| Ok["Return body"]
OwnerCheck --> |Mismatch| Deny["Raise PermissionDeniedError"]
Status --> |403| Deny
Status --> |404| NotFound["Raise BusinessError"]
Status --> |Other| Fail["Raise BusinessError"]
```

**Diagram sources**
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)

**Section sources**
- [business.py:12-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L12-L62)

### Custom Tool Execution Path
Although not part of the MCP server, the custom tool executor demonstrates the broader execution model used by the backend:
- Claims an outbox row to ensure exactly-once execution.
- Executes the tool with the caller’s `external_id` bound from context.
- Persists the result before posting back to the agent.
- Maps permission and business errors to stable error codes.

```mermaid
sequenceDiagram
participant Agent as "Agent Loop"
participant Exec as "CustomToolExecutor"
participant Outbox as "OutboxRepo"
participant Biz as "BusinessClient"
participant Forward as "ForwardClient"
Agent->>Exec : "agent.custom_tool_use(event)"
Exec->>Outbox : "claim(event.id, session_id, name)"
alt Already done
Outbox-->>Exec : "result"
else New
Exec->>Biz : "Execute tool with context.external_id"
Biz-->>Exec : "result or error"
Exec->>Outbox : "complete(event.id, result)"
end
Exec->>Forward : "submit_event(USER_CUSTOM_TOOL_RESULT, idempotency_key)"
```

**Diagram sources**
- [executor.py:45-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L45-L110)

**Section sources**
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)

### Deployment Modes

#### Mounted Mode
- The main application builds the MCP server and wraps it with `build_mcp_app`.
- The MCP ASGI app is mounted at `settings.mcp_mount_path`.
- The parent lifespan runs `server.session_manager.run()` because mounting skips the sub-app lifespan.

```mermaid
flowchart TD
Main["app.run()"] --> Build["build_server + build_mcp_app"]
Build --> Mount["FastAPI.mount(mcp_mount_path, mcp_app)"]
Mount --> Lifespan["Parent lifespan runs session_manager.run()"]
Lifespan --> Serve["uvicorn.serve()"]
```

**Diagram sources**
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [app.py:117-146](file://b3-qoder-backend/src/b3_backend/app.py#L117-L146)

**Section sources**
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [app.py:117-146](file://b3-qoder-backend/src/b3_backend/app.py#L117-L146)

#### Standalone Mode
- `python -m b3_backend.mcp_bridge` starts a separate FastAPI process.
- It constructs the same MCP server and mounts it at `settings.mcp_mount_path`.
- It also runs the session manager in the lifespan.

```mermaid
flowchart TD
Entry["__main__.main()"] --> Settings["get_settings()"]
Settings --> Client["BusinessClient(httpx, base_url, token)"]
Client --> Server["build_server(business)"]
Server --> App["build_mcp_app(server, registry, allowed_hosts)"]
App --> Mount["FastAPI.mount(mcp_mount_path, app)"]
Mount --> Run["uvicorn.run(FastAPI(lifespan))"]
```

**Diagram sources**
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)

**Section sources**
- [__main__.py:1-58](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L1-L58)

### Configuration
Key settings control deployment and security:
- `mcp_mount_path`: URL path where the MCP service is exposed.
- `mcp_workspace_token`: Shared service bearer token.
- `mcp_identity_tokens`: Mapping of identity bearer token to `external_id`.
- `mcp_allowed_hosts`: Host header allowlist for DNS-rebinding protection.
- `b3_business_api_base_url` and `b3_business_api_token`: Internal business API endpoint and optional auth.

**Section sources**
- [config.py:36-47](file://b3-qoder-backend/src/b3_backend/config.py#L36-L47)

## Dependency Analysis
The bridge depends on the MCP SDK, Starlette ASGI types, and the business client. The main app composes these components and ensures the session manager is started.

```mermaid
graph LR
CFG["config.Settings"] --> AUTH["mcp_bridge.auth.TokenRegistry"]
CFG --> MAIN["mcp_bridge.__main__"]
CFG --> APP["app.build_app / run"]
SERVER["mcp_bridge.server.MCPServer"] --> BUS["tools.business.BusinessClient"]
AUTH --> SERVER
MAIN --> SERVER
APP --> SERVER
BUS --> NET["httpx.AsyncClient"]
```

**Diagram sources**
- [config.py:36-47](file://b3-qoder-backend/src/b3_backend/config.py#L36-L47)
- [server.py:16-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L16-L25)
- [auth.py:28-29](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L28-L29)
- [__main__.py:15-18](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L15-L18)
- [app.py:27-28](file://b3-qoder-backend/src/b3_backend/app.py#L27-L28)
- [business.py:9-10](file://b3-qoder-backend/src/b3_backend/tools/business.py#L9-L10)

**Section sources**
- [server.py:16-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L16-L25)
- [auth.py:28-29](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L28-L29)
- [__main__.py:15-18](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L15-L18)
- [app.py:27-28](file://b3-qoder-backend/src/b3_backend/app.py#L27-L28)
- [business.py:9-10](file://b3-qoder-backend/src/b3_backend/tools/business.py#L9-L10)

## Performance Considerations
- Stateless MCP HTTP mode reduces per-request overhead and keeps caller context isolated per task.
- Static token comparison uses constant-time comparison to avoid timing leaks.
- Business client performs minimal validation and ownership checks before returning results.
- Custom tool execution persists results before posting, enabling safe replay without re-executing side effects.
- Allowed hosts configuration mitigates DNS rebinding risks when deployed behind public domains.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unauthorized (401):
  - Ensure `Authorization: Bearer <token>` is present and matches either the workspace token or an identity token.
  - Verify `mcp_workspace_token` and `mcp_identity_tokens` are configured correctly.

- Customer ID mismatches:
  - Identity credentials require `customer_id` to match the token’s `external_id`.
  - Workspace credentials must pass `customer_id` explicitly.

- Business API errors:
  - 403 indicates permission denied for the caller.
  - 404 indicates the resource was not found.
  - Other statuses are mapped to generic business errors.

- Session manager not running:
  - When mounting, ensure the parent lifespan runs `server.session_manager.run()`.
  - In standalone mode, the lifespan already runs the session manager.

- Host header validation:
  - If deployed behind a public domain, set `mcp_allowed_hosts` to include expected hostnames.

**Section sources**
- [auth.py:50-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L50-L101)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)
- [__main__.py:27-50](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L50)
- [app.py:46-53](file://b3-qoder-backend/src/b3_backend/app.py#L46-L53)

## Conclusion
The MCP Bridge provides a secure, scalable way to expose business tools to Qoder Cloud Agents via the MCP standard. It enforces strict caller scoping, supports both mounted and standalone deployments, and translates MCP requests into safe, auditable tool executions. Proper configuration of bearer tokens, host allowlists, and business API endpoints ensures reliable operation across environments.

[No sources needed since this section summarizes without analyzing specific files]
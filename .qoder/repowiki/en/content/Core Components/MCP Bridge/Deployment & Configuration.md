# Deployment & Configuration

<cite>
**Referenced Files in This Document**
- [__main__.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py)
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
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
This document explains how to deploy the MCP bridge in two modes:
- Standalone execution via `python -m b3_backend.mcp_bridge`.
- Mounted operation inside the main FastAPI application.

It covers the `build_mcp_app` function, ASGI app composition, lifespan management requirements, path configuration, DNS rebinding protection through `allowed_hosts`, CORS behavior, security best practices, environment variables, monitoring considerations, and troubleshooting steps for common deployment issues.

## Project Structure
The MCP bridge is implemented under `b3_backend/mcp_bridge` and integrated into the main application through `b3_backend/app.py`. The key files are:
- `mcp_bridge/__main__.py`: standalone entrypoint that builds and runs a dedicated FastAPI server with the MCP bridge mounted at a configurable path.
- `mcp_bridge/server.py`: creates the MCP server, registers tools, and composes the Streamable HTTP ASGI app with bearer authentication and optional transport security.
- `mcp_bridge/auth.py`: resolves static bearer tokens from settings into caller scopes and exposes authenticated context to tools.
- `app.py`: composes the main FastAPI application, mounts the MCP app when business API is configured, and ensures the session manager lifecycle is correctly managed.
- `config.py`: defines all environment-backed settings including mount path, allowed hosts, and token configuration.

```mermaid
graph TB
A["FastAPI App<br/>build_app()"] --> B["MCP Bridge ASGI<br/>build_mcp_app()"]
B --> C["MCPServer<br/>Streamable HTTP"]
B --> D["Auth Context Middleware"]
D --> E["McpAuthASGI<br/>Bearer Guard"]
E --> F["TokenRegistry<br/>Workspace + Identity Tokens"]
C --> G["BusinessClient<br/>Order/Knowledge Tools"]
```

**Diagram sources**
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)

**Section sources**
- [__main__.py:1-58](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L1-L58)
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [app.py:1-177](file://b3-qoder-backend/src/b3_backend/app.py#L1-L177)
- [config.py:1-78](file://b3-qoder-backend/src/b3_backend/config.py#L1-L78)

## Core Components
- **Standalone entrypoint**: constructs a FastAPI instance, mounts the MCP app at `settings.mcp_mount_path`, starts the MCP session manager in the lifespan, and runs uvicorn on `http_host`/`http_port`. It requires `B3_BUSINESS_API_BASE_URL` to be set.
- **MCP app builder**: composes the Streamable HTTP app with stateless mode, JSON responses, optional transport security (DNS rebinding protection and allowed origins), and wraps it with bearer authentication middleware.
- **Authentication layer**: validates `Authorization: Bearer <token>` against workspace and identity tokens, sets `scope["user"]` as an authenticated user, and exposes claims to tools via `get_access_token()`.
- **Main app integration**: conditionally builds the MCP app when business API is configured, mounts it at `mcp_mount_path`, and ensures the session manager runs within the main app’s lifespan.

Key responsibilities:
- Path configuration via `mcp_mount_path`.
- Security via `mcp_allowed_hosts` enabling DNS rebinding protection and derived allowed origins.
- Lifecycle correctness by running the session manager outside the sub-app due to Starlette Mount skipping sub-app lifespans.

**Section sources**
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [config.py:33-47](file://b3-qoder-backend/src/b3_backend/config.py#L33-L47)

## Architecture Overview
The MCP bridge can run either as a separate process or as a mounted sub-application. Both paths share the same auth and tooling logic.

```mermaid
sequenceDiagram
participant Client as "MCP Client"
participant MainApp as "FastAPI App"
participant Mount as "Starlette Mount"
participant Auth as "McpAuthASGI"
participant MCPServer as "MCPServer Streamable HTTP"
participant Business as "BusinessClient"
Client->>MainApp : HTTP request to mcp_mount_path
MainApp->>Mount : Forward to mounted sub-app
Mount->>Auth : Invoke bearer guard
Auth-->>Client : 401 if no valid token
Auth->>MCPServer : Pass authenticated scope
MCPServer->>Business : Tool call (order lookup / KB search)
Business-->>MCPServer : Result or error
MCPServer-->>Client : JSON response
```

**Diagram sources**
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)

## Detailed Component Analysis

### build_mcp_app Function
`build_mcp_app` returns an ASGI app ready to be mounted at `mcp_mount_path`. It:
- Optionally enables transport security when `allowed_hosts` is provided, turning on DNS rebinding protection and deriving allowed origins for both http and https schemes.
- Creates the Streamable HTTP app with stateless mode and JSON responses.
- Wraps the app with `AuthContextMiddleware` and `McpAuthASGI` to expose authenticated context to tools.

Important notes:
- The mounting app must run `server.session_manager.run()` in its lifespan because Starlette Mount skips the sub-app’s lifespan.
- Stateless mode ensures each request runs the server in a task under the request context so the caller contextvar reaches the tool call.

```mermaid
flowchart TD
Start(["build_mcp_app(server, registry, path, allowed_hosts)"]) --> CheckHosts{"allowed_hosts provided?"}
CheckHosts --> |Yes| Security["Create TransportSecuritySettings<br/>enable_dns_rebinding_protection=True<br/>allowed_origins from allowed_hosts"]
CheckHosts --> |No| NoSecurity["No transport security"]
Security --> BuildHTTP["server.streamable_http_app(stateless_http=True, json_response=True, transport_security=security)"]
NoSecurity --> BuildHTTP
BuildHTTP --> WrapAuth["Wrap with AuthContextMiddleware"]
WrapAuth --> ReturnApp["Return McpAuthASGI(app, registry)"]
```

**Diagram sources**
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

**Section sources**
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

### ASGI App Composition
Composition differs between standalone and mounted modes:

- **Standalone (`__main__.py`)**:
  - Builds a FastAPI instance with a custom lifespan.
  - Mounts the MCP app at `settings.mcp_mount_path`.
  - Starts the MCP session manager within the lifespan.
  - Runs uvicorn using `http_host` and `http_port`.

- **Mounted (`app.py`)**:
  - Conditionally builds the MCP app when `b3_business_api_base_url` is set.
  - Mounts the MCP app at `settings.mcp_mount_path`.
  - Ensures the session manager runs in the main app’s lifespan.

```mermaid
classDiagram
class FastAPI {
+mount(path, app)
+lifespan(context)
}
class McpAuthASGI {
+__call__(scope, receive, send)
}
class MCPServer {
+streamable_http_app(...)
+session_manager
}
class TokenRegistry {
+resolve(authorization)
}
class BusinessClient {
+lookup_order(customer_id, order_id)
+search_kb(customer_id, query)
}
FastAPI --> McpAuthASGI : "wraps"
McpAuthASGI --> MCPServer : "delegates"
MCPServer --> BusinessClient : "tools call"
McpAuthASGI --> TokenRegistry : "validates bearer"
```

**Diagram sources**
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)

**Section sources**
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)

### Lifespan Management Requirements
- Starlette Mount skips the sub-app’s lifespan; therefore, the session manager must be started in the mounting app’s lifespan.
- In standalone mode, the lifespan explicitly runs `server.session_manager.run()`.
- In mounted mode, the main app’s lifespan conditionally runs the session manager if provided.

```mermaid
stateDiagram-v2
[*] --> Idle
Idle --> Running : "start lifespan"
Running --> SessionActive : "session_manager.run()"
SessionActive --> Running : "yield"
Running --> Stopped : "shutdown"
Stopped --> [*]
```

**Diagram sources**
- [__main__.py:27-50](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L50)
- [app.py:46-53](file://b3-qoder-backend/src/b3_backend/app.py#L46-L53)

**Section sources**
- [__main__.py:27-50](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L27-L50)
- [app.py:46-53](file://b3-qoder-backend/src/b3_backend/app.py#L46-L53)

### Path Configuration Options
- `mcp_mount_path` controls where the MCP bridge is mounted. Default is `/mcp`.
- In standalone mode, the mount path comes from settings.
- In mounted mode, the path is passed to `build_app` and used to mount the MCP app.

Configuration fields:
- `mcp_mount_path`: string path prefix for the MCP service.
- `mcp_allowed_hosts`: list of hostnames for DNS rebinding protection and CORS origin derivation.

**Section sources**
- [config.py:33-47](file://b3-qoder-backend/src/b3_backend/config.py#L33-L47)
- [app.py:40-63](file://b3-qoder-backend/src/b3_backend/app.py#L40-L63)
- [__main__.py:40-46](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L40-L46)

### Allowed Hosts and CORS Settings
- When `allowed_hosts` is provided, `TransportSecuritySettings` enables DNS rebinding protection and derives `allowed_origins` for both http and https schemes from the hostlist.
- If `allowed_hosts` is empty, the SDK defaults to localhost-only behavior.
- CORS behavior is controlled by the derived `allowed_origins`; ensure only trusted domains are included.

Best practices:
- Set `mcp_allowed_hosts` to explicit domain names behind a public ingress.
- Avoid wildcard entries unless necessary; prefer specific hostnames.
- Ensure reverse proxy headers are correct so the host check matches expected values.

**Section sources**
- [server.py:96-104](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L96-L104)
- [config.py:42-44](file://b3-qoder-backend/src/b3_backend/config.py#L42-L44)

### Security Best Practices
- Require a valid `Authorization: Bearer <token>` header; requests without a recognized token receive 401.
- Use workspace tokens for shared service calls and identity tokens bound to end users.
- Enforce scoping rules:
  - Identity credentials are bound to their `external_id`; mismatched `customer_id` arguments are rejected.
  - Workspace credentials must name `customer_id` explicitly.
- Keep `mcp_allowed_hosts` minimal and accurate to prevent DNS rebinding attacks.
- Use secrets backend (env or AWS) for sensitive tokens; validate strong admin tokens and TTL constraints.

**Section sources**
- [auth.py:38-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L38-L101)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [config.py:53-72](file://b3-qoder-backend/src/b3_backend/config.py#L53-L72)

## Dependency Analysis
The MCP bridge depends on:
- `mcp.server.mcpserver.MCPServer` for Streamable HTTP transport.
- `mcp.server.auth.middleware.auth_context.AuthContextMiddleware` for exposing authenticated context.
- `starlette.types.ASGIApp` for ASGI composition.
- `b3_backend.tools.business.BusinessClient` for business operations.
- `b3_backend.config.Settings` for environment-backed configuration.

```mermaid
graph LR
Server["server.py"] --> MCP["mcp.server.mcpserver"]
Server --> AuthCtx["mcp.server.auth.middleware.auth_context"]
Server --> Starlette["starlette.types.ASGIApp"]
Server --> Business["tools.business.BusinessClient"]
Server --> Config["config.Settings"]
Auth["auth.py"] --> Registry["TokenRegistry"]
App["app.py"] --> Server
Entrypoint["__main__.py"] --> Server
```

**Diagram sources**
- [server.py:16-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L16-L25)
- [auth.py:18-29](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L18-L29)
- [app.py:21-35](file://b3-qoder-backend/src/b3_backend/app.py#L21-L35)
- [__main__.py:15-18](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L15-L18)

**Section sources**
- [server.py:16-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L16-L25)
- [auth.py:18-29](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L18-L29)
- [app.py:21-35](file://b3-qoder-backend/src/b3_backend/app.py#L21-L35)
- [__main__.py:15-18](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L15-L18)

## Performance Considerations
- Stateless HTTP mode reduces per-request overhead by spawning tasks under the request context, ensuring proper context propagation without long-lived server instances.
- JSON responses simplify client parsing and reduce payload complexity.
- Shared `httpx.AsyncClient` usage minimizes connection overhead for business API calls.
- Monitor session manager lifecycle to avoid resource leaks during shutdown.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing business API base URL in standalone mode:
  - Symptom: startup exits with an error requiring `B3_BUSINESS_API_BASE_URL`.
  - Resolution: set `B3_BUSINESS_API_BASE_URL` before running the standalone entrypoint.
- Unauthorized requests:
  - Symptom: 401 responses for all MCP calls.
  - Resolution: ensure `Authorization: Bearer <token>` is present and registered in `mcp_workspace_token` or `mcp_identity_tokens`.
- DNS rebinding errors:
  - Symptom: requests blocked due to host validation.
  - Resolution: configure `mcp_allowed_hosts` with exact hostnames matching the ingress/domain.
- Session manager not running:
  - Symptom: MCP calls fail due to missing session context.
  - Resolution: ensure the mounting app’s lifespan runs `server.session_manager.run()`.
- Scoping mismatches:
  - Symptom: tool calls reject `customer_id` for identity tokens or require it for workspace tokens.
  - Resolution: follow scoping rules; identity tokens bind to `external_id`, workspace tokens must pass `customer_id`.

Operational checks:
- Verify environment variables: `B3_BUSINESS_API_BASE_URL`, `B3_BUSINESS_API_TOKEN`, `MCP_MOUNT_PATH`, `MCP_ALLOWED_HOSTS`, `HTTP_HOST`, `HTTP_PORT`.
- Confirm health endpoint `/healthz` responds successfully in mounted mode.
- Inspect logs for startup messages indicating cleared processing leases and shutdown ordering.

**Section sources**
- [__main__.py:21-25](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L25)
- [auth.py:85-92](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L85-L92)
- [server.py:96-104](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L96-L104)
- [app.py:57-63](file://b3-qoder-backend/src/b3_backend/app.py#L57-L63)
- [config.py:33-47](file://b3-qoder-backend/src/b3_backend/config.py#L33-L47)

## Conclusion
The MCP bridge supports both standalone and mounted deployments with consistent authentication, scoping, and security behavior. Correctly configuring `mcp_mount_path` and `mcp_allowed_hosts`, ensuring the session manager lifecycle is managed, and following scoping rules will result in a secure and reliable deployment. Monitoring startup logs, validating environment variables, and adhering to DNS rebinding protections are essential for operational success.

[No sources needed since this section summarizes without analyzing specific files]
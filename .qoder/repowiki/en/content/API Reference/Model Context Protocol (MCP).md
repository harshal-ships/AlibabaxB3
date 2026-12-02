# Model Context Protocol (MCP)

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
This document explains the Model Context Protocol (MCP) integration used by the B3 Networks Qoder Integration Backend to expose programmatic tools over a Streamable HTTP transport. It covers:
- MCP server implementation and mounting strategies
- Connection protocols, message patterns, and authentication scoping
- Tool registration and execution flows
- Standalone versus mounted deployment modes
- Performance, connection pooling, monitoring, and troubleshooting guidance

The MCP bridge exposes business tools such as order lookup and knowledge base search with strict caller scoping based on SAT tokens issued from Workspace or Identity Vaults.

## Project Structure
The MCP-related code is organized under `src/b3_backend/mcp_bridge` and integrates with shared tooling and application wiring:
- `mcp_bridge/server.py`: Builds the MCP server, registers tools, and creates the Streamable HTTP ASGI app with bearer guard and optional host allowlist.
- `mcp_bridge/auth.py`: Implements static bearer token resolution into caller scope and injects authenticated context for tools.
- `mcp_bridge/__main__.py`: Standalone entrypoint that runs the MCP service independently.
- `tools/business.py`: Internal client to the B3 business API with caller-scoped authorization enforcement.
- `tools/executor.py`: Custom tool executor for non-MCP flows; included here to clarify scoping and error handling patterns.
- `app.py`: Composition root that mounts the MCP app inside the main FastAPI process and manages lifecycle.
- `config.py`: Settings for MCP mount path, bearer tokens, allowed hosts, and business API configuration.

```mermaid
graph TB
Client["MCP Client"] --> Mount["FastAPI Mount<br/>/mcp"]
Mount --> McpAuth["McpAuthASGI<br/>Bearer Guard"]
McpAuth --> Server["MCPServer<br/>Streamable HTTP"]
Server --> Tools["Registered Tools<br/>lookup_order / search_kb"]
Tools --> Business["BusinessClient<br/>HTTP calls"]
Business --> BizAPI["B3 Business API"]
```

**Diagram sources**
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)

**Section sources**
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [__main__.py:1-58](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L1-L58)
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [executor.py:1-110](file://b3-qoder-backend/src/b3_backend/tools/executor.py#L1-L110)
- [app.py:1-175](file://b3-qoder-backend/src/b3_backend/app.py#L1-L175)
- [config.py:1-77](file://b3-qoder-backend/src/b3_backend/config.py#L1-L77)

## Core Components
- MCPServer and Streamable HTTP: The MCP server is created via `build_server`, which registers tools. `build_mcp_app` wraps it with Streamable HTTP settings, JSON responses, stateless mode, and optional transport security.
- Authentication middleware: `McpAuthASGI` validates the Authorization header against a static registry and injects an authenticated user context for tools.
- Caller scoping: `_scoped_customer` enforces identity vs workspace scoping rules before calling business logic.
- Business client: `BusinessClient` performs HTTP calls to internal APIs and enforces ownership checks.

Key responsibilities:
- Tool registration and description metadata
- Request/response mapping for Streamable HTTP
- Bearer token validation and claims injection
- Scoping enforcement and permission errors surfaced as tool errors

**Section sources**
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

## Architecture Overview
The MCP bridge can be deployed in two ways:
- Mounted: The MCP app is mounted at a configurable path within the main FastAPI process.
- Standalone: A separate process serves only the MCP app.

Both modes share the same authentication and scoping behavior.

```mermaid
sequenceDiagram
participant Client as "MCP Client"
participant FastAPI as "FastAPI App"
participant Mount as "Mount /mcp"
participant Auth as "McpAuthASGI"
participant Server as "MCPServer"
participant Tool as "Tool Handler"
participant Biz as "BusinessClient"
participant API as "B3 Business API"
Client->>FastAPI : HTTP request to mount path
FastAPI->>Mount : Route to sub-app
Mount->>Auth : Validate Authorization header
Auth-->>Mount : Inject AuthenticatedUser
Mount->>Server : Streamable HTTP handler
Server->>Tool : Invoke registered tool
Tool->>Biz : Call business method with caller scope
Biz->>API : HTTP call with customer_id
API-->>Biz : Response or error
Biz-->>Tool : Result or exception
Tool-->>Server : Structured content or ToolError
Server-->>Client : JSON response
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

## Detailed Component Analysis

### MCP Server and Tool Registration
- `build_server` creates an `MCPServer` instance and registers tools with descriptions.
- Each tool resolves the effective caller using `_scoped_customer`, then delegates to `BusinessClient`.
- Errors are mapped to `ToolError` so clients receive structured failures.

```mermaid
flowchart TD
Start(["Tool Invocation"]) --> Resolve["Resolve Caller Scope"]
Resolve --> CheckIdentity{"Is identity credential?"}
CheckIdentity --> |Yes| BoundCheck["Validate external_id matches customer_id"]
CheckIdentity --> |No| WorkspaceCheck["Require explicit customer_id"]
BoundCheck --> CallBusiness["Call BusinessClient"]
WorkspaceCheck --> CallBusiness
CallBusiness --> Success{"Success?"}
Success --> |Yes| ReturnResult["Return structured content"]
Success --> |No| MapError["Map to ToolError"]
MapError --> ReturnError["Return error result"]
```

**Diagram sources**
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)

**Section sources**
- [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)

### Authentication and Caller Scoping
- `TokenRegistry` compares presented bearer tokens against configured workspace and identity tokens using constant-time comparison.
- `McpAuthASGI` extracts the Authorization header, resolves the caller, constructs an `AccessToken` with scopes and claims, and sets `scope["user"]`.
- `_scoped_customer` enforces:
  - Identity credentials must have a bound `external_id`; mismatched `customer_id` arguments are rejected.
  - Workspace credentials require explicit `customer_id`.

```mermaid
classDiagram
class TokenRegistry {
+resolve(authorization) CallerScope
-_workspace str
-_identities dict
}
class CallerScope {
+kind string
+token string
+external_id string
}
class McpAuthASGI {
+__call__(scope, receive, send) void
-_registry TokenRegistry
}
class AccessToken {
+token string
+client_id string
+scopes list
+claims dict
}
TokenRegistry --> CallerScope : "returns"
McpAuthASGI --> TokenRegistry : "uses"
McpAuthASGI --> AccessToken : "creates"
```

**Diagram sources**
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)

**Section sources**
- [auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)

### Business Client and Permission Enforcement
- `BusinessClient` sends HTTP requests to the B3 business API with optional bearer token and includes `customer_id` for scoping.
- Responses are validated:
  - 403 maps to `PermissionDeniedError`.
  - 404 maps to `BusinessError`.
  - Ownership check ensures the returned resource belongs to the caller.

```mermaid
flowchart TD
Entry(["BusinessClient Method"]) --> BuildRequest["Build URL + Params + Headers"]
BuildRequest --> Send["Send HTTP Request"]
Send --> Status{"Status Code"}
Status --> |200| Parse["Parse JSON Body"]
Status --> |403| Deny["Raise PermissionDeniedError"]
Status --> |404| NotFound["Raise BusinessError"]
Status --> |Other| Fail["Raise BusinessError"]
Parse --> OwnerCheck{"Owner == Caller?"}
OwnerCheck --> |Yes| Return["Return Data"]
OwnerCheck --> |No| Deny
```

**Diagram sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

### Deployment Modes: Mounted vs Standalone
- Mounted:
  - The MCP app is mounted at `settings.mcp_mount_path` inside the main FastAPI process.
  - The session manager is run in the lifespan because Starlette Mount skips sub-app lifespans.
- Standalone:
  - The entrypoint `__main__.py` builds the same server and mounts it under its own FastAPI app.
  - Requires `B3_BUSINESS_API_BASE_URL`; otherwise exits early.

```mermaid
graph LR
MainApp["Main FastAPI App"] --> Mount["Mount at /mcp"]
Mount --> McpApp["MCP ASGI App"]
Standalone["Standalone Process"] --> StandaloneApp["FastAPI App"]
StandaloneApp --> Mount2["Mount at /mcp"]
Mount2 --> McpApp
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)

**Section sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [__main__.py:21-54](file://b3-qoder-backend/src/b3_backend/mcp_bridge/__main__.py#L21-L54)

### Configuration and Security Settings
- `mcp_mount_path`: Path where the MCP app is mounted.
- `mcp_workspace_token`: Shared service credential for workspace-scoped calls.
- `mcp_identity_tokens`: Mapping of per-user identity tokens to `external_id`.
- `mcp_allowed_hosts`: Host allowlist for DNS-rebinding protection when behind a public domain.
- Business API settings: `b3_business_api_base_url` and optional `b3_business_api_token`.

**Section sources**
- [config.py:35-46](file://b3-qoder-backend/src/b3_backend/config.py#L35-L46)

## Dependency Analysis
The MCP bridge depends on:
- MCP SDK components (`MCPServer`, `AuthContextMiddleware`, `TransportSecuritySettings`)
- Starlette ASGI types and headers
- Business client for downstream HTTP calls
- Settings provider for runtime configuration

```mermaid
graph TB
Config["Settings"] --> Registry["TokenRegistry"]
Registry --> Auth["McpAuthASGI"]
Auth --> Server["MCPServer"]
Server --> Tools["Tools"]
Tools --> Business["BusinessClient"]
Business --> HTTP["httpx.AsyncClient"]
HTTP --> BizAPI["B3 Business API"]
```

**Diagram sources**
- [config.py:35-46](file://b3-qoder-backend/src/b3_backend/config.py#L35-L46)
- [auth.py:66-74](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L66-L74)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- [business.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

**Section sources**
- [server.py:1-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L1-L116)
- [auth.py:1-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L1-L101)
- [business.py:1-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L1-L62)
- [config.py:1-77](file://b3-qoder-backend/src/b3_backend/config.py#L1-L77)

## Performance Considerations
- Stateless HTTP mode: The MCP server runs each request in a task spawned under the request context, ensuring the caller contextvar reaches the tool call without long-lived sessions.
- Transport security: Optional DNS rebinding protection and allowed origins/hosts reduce attack surface and improve reliability in public deployments.
- Connection reuse: The main app shares one `httpx.AsyncClient` across admin, forward, and business paths; the standalone entrypoint uses a scoped client per lifespan.
- Monitoring: Log permission denials and business errors; instrument HTTP status codes and latency at the business client layer.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Unauthorized responses:
  - Ensure the Authorization header uses the Bearer scheme and presents a configured token.
  - Verify `mcp_workspace_token` or entries in `mcp_identity_tokens` match the presented token.
- Customer ID mismatches:
  - Identity credentials require matching `external_id`; workspace credentials must pass explicit `customer_id`.
- Business API errors:
  - 403 indicates permission denied; 404 indicates not found; other codes raise generic business errors.
- Mount skipping lifespan:
  - When mounting, ensure the session manager is started in the parent lifespan.

**Section sources**
- [auth.py:77-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L77-L101)
- [server.py:28-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L81)
- [business.py:33-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L62)
- [app.py:45-52](file://b3-qoder-backend/src/b3_backend/app.py#L45-L52)

## Conclusion
The MCP bridge provides a secure, caller-scoped interface to B3 business tools over Streamable HTTP. It supports both mounted and standalone deployments, enforces strict authentication and scoping rules, and surfaces clear errors to clients. Proper configuration of bearer tokens, allowed hosts, and business API endpoints is essential for reliable operation. Monitoring and logging should focus on permission denials and business errors to aid troubleshooting.

[No sources needed since this section summarizes without analyzing specific files]
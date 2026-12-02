# API Reference

<cite>
**Referenced Files in This Document**
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [server.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py)
- [mcp_auth.py](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py)
- [business_tools.py](file://b3-qoder-backend/src/b3_backend/tools/business.py)
- [sse_consumer.py](file://b3-qoder-backend/src/b3_backend/forward/sse.py)
- [forward_client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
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
This document describes the B3 Networks Qoder Integration Backend interfaces exposed to administrators, agents, and MCP tool consumers. It covers:
- HTTP REST endpoints for admin management under `/admin`.
- Authentication mechanisms for admin routes and the MCP service.
- The Model Context Protocol (MCP) interface for programmatic tool access with caller scoping.
- Server-Sent Events (SSE) streaming behavior used by the integration pipeline.
- Error handling patterns, security considerations, configuration, and operational guidance.

The backend is a FastAPI application that mounts:
- An admin router guarded by a static bearer token.
- A Streamable HTTP MCP service for business tools, optionally mounted at a configurable path.

## Project Structure
The repository implements a single-process FastAPI application with these relevant layers:
- Application composition and lifecycle: `app.py`
- Admin HTTP API: `http_api/admin.py`, `http_api/auth.py`
- MCP bridge: `mcp_bridge/server.py`, `mcp_bridge/auth.py`
- Business tools client: `tools/business.py`
- Forward integration (Qoder API): `forward/client.py`, `forward/sse.py`
- Configuration: `config.py`

```mermaid
graph TB
Client["Admin / MCP Clients"] --> App["FastAPI App<br/>app.py"]
App --> AdminRouter["/admin Router<br/>http_api/admin.py"]
App --> McpApp["MCP Streamable HTTP<br/>mcp_bridge/server.py"]
AdminRouter --> AdminAuth["Bearer Guard<br/>http_api/auth.py"]
McpApp --> McpAuth["MCP Bearer + Scope<br/>mcp_bridge/auth.py"]
McpApp --> Tools["Business Tools<br/>tools/business.py"]
AdminRouter --> AdminClient["AdminClient<br/>admin/client.py"]
App --> ForwardClient["ForwardClient<br/>forward/client.py"]
App --> SSEConsumer["SSE Consumer<br/>forward/sse.py"]
App --> Config["Settings<br/>config.py"]
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [business_tools.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse_consumer.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [config.py:8-47](file://b3-qoder-backend/src/b3_backend/config.py#L8-L47)

**Section sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [config.py:8-47](file://b3-qoder-backend/src/b3_backend/config.py#L8-L47)

## Core Components
- Admin REST API (`/admin/*`)
  - Template bootstrap
  - Identity ensure
  - File upload
- MCP Bridge
  - Streamable HTTP MCP server
  - Caller-scoped tools: order lookup, knowledge base search
- Forward Integration
  - Qoder session/event APIs via `ForwardClient`
  - SSE consumer with crash-safe replay and cursor management
- Security
  - Admin bearer guard
  - MCP bearer auth with workspace vs identity scopes
- Configuration
  - Environment-driven settings for tokens, hosts, timeouts, and feature toggles

**Section sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse_consumer.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)

## Architecture Overview
The backend composes services at startup:
- Creates shared HTTP client, token manager, repositories, and clients.
- Mounts the MCP app when business API is configured.
- Includes the admin router with bearer dependency.
- Runs HTTP server and telecom integration concurrently.

```mermaid
sequenceDiagram
participant Proc as "Process"
participant App as "FastAPI App"
participant Admin as "/admin Router"
participant MCP as "MCP App"
participant Q as "Qoder Forward API"
Proc->>App : build_app()
App->>MCP : mount(mcp_mount_path)
App->>Admin : include_router(dependencies=[require_bearer])
Admin->>Q : AdminClient calls (/templates, /identities)
MCP->>Q : Business tools call internal APIs
Note over App,Q : Shared httpx client; token refresh on 401
```

**Diagram sources**
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)

## Detailed Component Analysis

### Admin REST API
Base path: `/admin`
Authentication: Static bearer token validated against `ADMIN_API_TOKEN`.

Endpoints:
- POST `/admin/templates/bootstrap`
  - Purpose: Ensure a template exists using configured environment/model/template name.
  - Request body: None.
  - Success response: `{ "template_id": "<string>" }`
  - Errors:
    - 400: Missing required configuration (`QODER_ENVIRONMENT_ID`, `QODER_MODEL`).
    - 502: Admin client error from upstream.
- POST `/admin/identities`
  - Purpose: Ensure an identity exists and return its ID.
  - Request body:
    - `external_id`: string (required)
    - `name`: string (optional)
    - `metadata`: object (optional)
  - Success response: `{ "identity_id": "<string>" }`
  - Errors:
    - 502: Admin client error from upstream.
- POST `/admin/files`
  - Purpose: Upload a file under an identity and receive a file ID.
  - Content type: `multipart/form-data`
  - Form fields:
    - `identity_id`: string (required)
    - `file`: binary file (required)
    - `name`: string (optional; filename fallback)
  - Size limit: 500 MiB enforced.
  - Success response: `{ "file_id": "<string>" }`
  - Errors:
    - 503: File upload not configured.
    - 413: File exceeds size limit.
    - 502: Upstream upload error.

Authentication details:
- Header: `Authorization: Bearer <ADMIN_API_TOKEN>`
- Constant-time comparison prevents timing attacks.
- If missing or invalid: 401 Unauthorized.

Example request/response references:
- Bootstrap template: see [admin.py:25-40](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L40)
- Ensure identity: see [admin.py:42-50](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L42-L50)
- Upload file: see [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)
- Bearer guard: see [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)

Error codes summary:
- 400: Misconfiguration during template bootstrap.
- 401: Unauthorized (missing/invalid bearer).
- 413: Payload too large (file upload).
- 502: Bad gateway (upstream admin errors).
- 503: Service unavailable (feature not configured).

**Section sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)

### Authentication for Admin Routes
Mechanism:
- Route-level dependency `require_bearer` validates `Authorization: Bearer <token>`.
- Token value comes from settings `admin_api_token`.
- Comparison uses constant-time HMAC compare.

Behavior:
- Invalid or missing header returns 401.
- No default token; settings validation enforces minimum length.

ASGI wrapper:
- `BearerAuthASGI` provides equivalent protection for mounted sub-applications where route dependencies are bypassed.

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [config.py:59-64](file://b3-qoder-backend/src/b3_backend/config.py#L59-L64)

### Model Context Protocol (MCP) Interface
Overview:
- Streamable HTTP MCP server exposing business tools.
- Mounted at configurable path (default `/mcp`).
- Authenticated via bearer tokens resolved to caller scope:
  - Workspace token: shared service scope; tools require explicit `customer_id`.
  - Identity token: per-user scope; `customer_id` must match the bound external ID.

Connection protocol:
- Streamable HTTP over standard HTTP with JSON responses.
- Stateless HTTP mode enabled; each request runs in its own task context.
- Optional DNS rebinding protection and allowed hosts/origins via transport security settings.

Authentication:
- Bearer token presented as `Authorization: Bearer <token>`.
- Tokens resolved by `TokenRegistry`:
  - Workspace token: recognized if matches configured workspace token.
  - Identity tokens: map token to `external_id`; one per end user.
- On success, sets authenticated user context for tools via `get_access_token()`.

Tools:
- `lookup_order(order_id, customer_id?)`
  - For identity callers: `customer_id` must be omitted or equal to bound external ID.
  - For workspace callers: `customer_id` is required.
  - Returns order data scoped to the caller.
- `search_kb(query, customer_id?)`
  - Same scoping rules as `lookup_order`.
  - Searches permissioned knowledge base for the caller.

Error mapping:
- Permission issues raise tool errors with `permission_denied` prefix.
- Other business errors surface as tool errors.

Example usage references:
- Server construction and tools: [server.py:47-81](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L81)
- App builder and security: [server.py:84-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L84-L116)
- Token registry and ASGI guard: [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- Business client implementation: [business_tools.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

Scoping flow:
```mermaid
flowchart TD
Start(["MCP Tool Call"]) --> GetCtx["Resolve Access Token Claims"]
GetCtx --> Kind{"Caller Kind"}
Kind --> |identity| CheckBound["Validate customer_id matches external_id"]
CheckBound --> ValidBound{"Match?"}
ValidBound --> |No| ErrMismatch["ToolError: mismatch"]
ValidBound --> |Yes| UseBound["Use bound external_id"]
Kind --> |workspace| RequireCid["Require explicit customer_id"]
RequireCid --> HasCid{"customer_id provided?"}
HasCid --> |No| ErrMissing["ToolError: missing customer_id"]
HasCid --> |Yes| UseExplicit["Use provided customer_id"]
UseBound --> CallBiz["Call Business Client"]
UseExplicit --> CallBiz
CallBiz --> End(["Return Result or ToolError"])
```

**Diagram sources**
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [mcp_auth.py:50-63](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L50-L63)

**Section sources**
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [business_tools.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)

### Server-Sent Events (SSE) Streaming
Purpose:
- Consumes event streams from the Qoder Forward API for real-time conversation responses.
- Provides crash-safe processing with deduplication and cursor advancement.

Protocol:
- Uses SSE stream endpoint with optional `Last-Event-ID` for resumption.
- Subscribes to agent message deltas via query parameter `event_deltas[]=agent.message`.

Processing model:
- Deduplication: claims event IDs before processing; releases on failure to allow immediate retry.
- Cursor management: advances monotonically using CAS; never rewinds.
- Recovery:
  - Premature EOF reconnects with stored cursor and gap-fills via history endpoint.
  - 401 triggers SAT refresh and reconnect.
  - Transport errors trigger bounded backoff retries.

Event format:
- Each SSE frame contains JSON with at least `id`; optional `type`, `session_id`, `processed_at`, and arbitrary `data`.

Operational notes:
- One consumer task per active session.
- Graceful stop finishes in-flight events then exits loop.

References:
- SSE consumer class and logic: [sse_consumer.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- Forward client SSE stream method: [forward_client.py:230-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L230-L244)

**Section sources**
- [sse_consumer.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)
- [forward_client.py:230-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L230-L244)

### Forward Integration (Qoder API)
Responsibilities:
- Session creation, event submission, file upload, event listing, and SSE streaming.
- Retries and error classification for robustness.

Key behaviors:
- Retries 429/5xx with exponential backoff (1s, 2s, 4s), up to three attempts, preserving idempotency keys.
- On 401, invalidates identity token and retries once.
- Specialized exceptions:
  - `SessionBusyError` for 409 while processing.
  - `IdentityDisabledError` for terminal 409 identity_disabled.
  - `BudgetExceededError` for budget-related 400 errors.

API contract highlights:
- Base path: `/api/v1/forward`
- Create session: `POST /sessions`
- Submit events: `POST /sessions/{id}/events`
- List events: `GET /sessions/{id}/events`
- Stream events: `GET /sessions/{id}/events/stream`
- Upload file: `POST /files`

References:
- Forward client implementation: [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)

**Section sources**
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)

### WebSocket APIs
There is no WebSocket API in this codebase. Real-time communication is implemented via SSE for downstream event consumption and Streamable HTTP for MCP tool calls.

[No sources needed since this section clarifies absence of WebSocket]

## Dependency Analysis
High-level component relationships:

```mermaid
classDiagram
class FastAPI_App {
+build_app()
+lifespan()
}
class AdminRouter {
+bootstrap_template()
+ensure_identity()
+upload_file()
}
class BearerGuard {
+require_bearer()
+BearerAuthASGI()
}
class McpServer {
+build_server()
+build_mcp_app()
}
class McpAuth {
+TokenRegistry()
+McpAuthASGI()
}
class BusinessClient {
+lookup_order()
+search_kb()
}
class ForwardClient {
+create_session()
+submit_event()
+list_events()
+stream()
+upload_file()
}
class SseConsumer {
+run()
+_process()
}
FastAPI_App --> AdminRouter : "includes"
AdminRouter --> BearerGuard : "depends on"
FastAPI_App --> McpServer : "mounts"
McpServer --> McpAuth : "wraps"
McpServer --> BusinessClient : "calls"
FastAPI_App --> ForwardClient : "uses"
FastAPI_App --> SseConsumer : "consumes"
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [business_tools.py:20-62](file://b3-qoder-backend/src/b3_backend/tools/business.py#L20-L62)
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse_consumer.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)

**Section sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [server.py:47-116](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L47-L116)
- [mcp_auth.py:31-101](file://b3-qoder-backend/src/b3_backend/mcp_bridge/auth.py#L31-L101)
- [forward_client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)
- [sse_consumer.py:55-129](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L55-L129)

## Performance Considerations
- Shared HTTP client: The application constructs a single `httpx.AsyncClient` reused across admin, forward, and business integrations to reduce connection overhead.
- Retry policies: Both admin and forward clients implement bounded exponential backoff for transient failures (429/5xx).
- SSE resilience: The SSE consumer uses deduplication and monotonic cursors to avoid duplicate processing and enable fast recovery after failures.
- Stateless MCP: MCP requests run statelessly per request, simplifying scaling but requiring proper token scoping per call.

Recommendations:
- Tune retry delays and timeouts based on upstream latency characteristics.
- Monitor SSE reconnection rates and dedup release counts to detect handler instability.
- Keep MCP allowed hosts minimal to reduce attack surface and improve DNS-rebinding protection.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Admin 401 Unauthorized
  - Cause: Missing or incorrect `Authorization: Bearer <ADMIN_API_TOKEN>`.
  - Resolution: Verify token matches `ADMIN_API_TOKEN` and use constant-time comparison semantics.
  - References: [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)
- Admin 400 on template bootstrap
  - Cause: Missing `QODER_ENVIRONMENT_ID` or `QODER_MODEL`.
  - Resolution: Set required environment variables.
  - References: [admin.py:25-31](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L31)
- Admin 502
  - Cause: Upstream admin API failure.
  - Resolution: Inspect upstream status and retry with idempotency keys.
  - References: [admin.py:32-40](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L32-L40)
- SSE 401
  - Cause: Expired or invalid identity token.
  - Resolution: Refresh identity SAT and reconnect; consumer handles this automatically.
  - References: [sse_consumer.py:89-92](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L89-L92)
- SSE premature EOF
  - Cause: Stream ended without terminal event.
  - Resolution: Consumer reconnects with last known cursor and gap-fills via history endpoint.
  - References: [sse_consumer.py:102-103](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L102-L103)
- MCP permission denied
  - Cause: Mismatch between caller scope and `customer_id`, or insufficient permissions.
  - Resolution: Ensure correct token type and provide matching `customer_id` for workspace calls.
  - References: [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44), [business_tools.py:33-50](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L50)

**Section sources**
- [auth.py:11-25](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L25)
- [admin.py:25-40](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L40)
- [sse_consumer.py:89-103](file://b3-qoder-backend/src/b3_backend/forward/sse.py#L89-L103)
- [server.py:28-44](file://b3-qoder-backend/src/b3_backend/mcp_bridge/server.py#L28-L44)
- [business_tools.py:33-50](file://b3-qoder-backend/src/b3_backend/tools/business.py#L33-L50)

## Conclusion
The B3 Networks Qoder Integration Backend exposes:
- A secure admin REST API for template and identity management and file uploads.
- A Streamable HTTP MCP service with strict caller scoping for business tools.
- Robust SSE-based event streaming with crash-safe replay and deduplication.

Integration best practices:
- Always present valid bearer tokens appropriate to the scope (admin, workspace, identity).
- Use idempotency keys for write operations to handle retries safely.
- Handle specialized errors such as session busy, identity disabled, and budget exceeded.
- Monitor SSE reconnections and dedup behavior to maintain ordering and durability.

[No sources needed since this section summarizes without analyzing specific files]
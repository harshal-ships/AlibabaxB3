# HTTP API Layer

<cite>
**Referenced Files in This Document**
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/admin/client.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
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
This document describes the HTTP API Layer for the B3 Networks Qoder Integration Backend. It focuses on the FastAPI-based REST endpoints under /admin, authentication using bearer tokens, request and response schemas, error handling patterns, security considerations, router structure, middleware usage, and integration with the broader system. Practical examples are provided to illustrate common use cases such as template bootstrap, identity management, and file uploads.

## Project Structure
The HTTP API layer is composed of:
- Application composition and server lifecycle in the application root.
- A FastAPI app that mounts an MCP sub-app and includes a guarded admin router.
- An admin router exposing template bootstrap, identity ensure, and file upload endpoints.
- Authentication helpers enforcing bearer token validation via constant-time comparison.
- Clients that call external services (Qoder Forward and Admin APIs) with retries, idempotency, and auth refresh.

```mermaid
graph TB
Client["HTTP Client"] --> App["FastAPI App<br/>build_app()"]
App --> Health["GET /healthz"]
App --> Mount["Mount /mcp (optional)"]
App --> AdminRouter["Include Router /admin/*<br/>dependencies=[require_bearer]"]
AdminRouter --> Bootstrap["POST /admin/templates/bootstrap"]
AdminRouter --> Identity["POST /admin/identities"]
AdminRouter --> Upload["POST /admin/files"]
Bootstrap --> AdminClient["AdminClient"]
Identity --> AdminClient
Upload --> ForwardClient["ForwardClient"]
AdminClient --> QoderAPI["Qoder Admin API"]
ForwardClient --> QoderForward["Qoder Forward API"]
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [app.py:138-157](file://b3-qoder-backend/src/b3_backend/app.py#L138-L157)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)

**Section sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [app.py:138-157](file://b3-qoder-backend/src/b3_backend/app.py#L138-L157)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)

## Core Components
- FastAPI application builder and health endpoint.
- Admin router with three endpoints:
  - POST /admin/templates/bootstrap
  - POST /admin/identities
  - POST /admin/files
- Bearer authentication dependency and ASGI wrapper for mounted sub-apps.
- Admin client for template and identity operations with retry and idempotency.
- Forward client for session, event, and file operations with SSE streaming.

Key responsibilities:
- Input validation via Pydantic models and FastAPI parameter annotations.
- Security via constant-time bearer token comparison and required settings.
- Error translation from domain errors to HTTP responses.
- Integration with external Qoder APIs through httpx clients.

**Section sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [admin.py:14-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L14-L78)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)

## Architecture Overview
The HTTP API layer sits behind a FastAPI server process. The admin router is included with a global dependency requiring a valid bearer token. Optional MCP sub-application can be mounted at a configurable path; when mounted, bearer guard must wrap the ASGI app because route dependencies do not apply to mounted apps.

```mermaid
sequenceDiagram
participant C as "Client"
participant F as "FastAPI App"
participant D as "require_bearer"
participant R as "Admin Router"
participant AC as "AdminClient"
participant FC as "ForwardClient"
participant QA as "Qoder Admin API"
participant QF as "Qoder Forward API"
C->>F : "POST /admin/templates/bootstrap"
F->>D : "Validate Authorization header"
D-->>F : "OK or 401"
F->>R : "Route handler"
R->>AC : "ensure_template(...)"
AC->>QA : "POST /templates (Bearer SAT)"
QA-->>AC : "200 or 409"
AC-->>R : "template_id"
R-->>C : "200 {template_id}"
C->>F : "POST /admin/files"
F->>D : "Validate Authorization header"
F->>R : "Route handler"
R->>FC : "upload_file(identity_id, content, name)"
FC->>QF : "POST /files (Bearer identity SAT)"
QF-->>FC : "200/201 {id}"
FC-->>R : "file_id"
R-->>C : "200 {file_id}"
```

**Diagram sources**
- [app.py:138-157](file://b3-qoder-backend/src/b3_backend/app.py#L138-L157)
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)
- [admin.py:25-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L76)
- [client.py:80-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L139)
- [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

## Detailed Component Analysis

### Admin Endpoints
- POST /admin/templates/bootstrap
  - Validates configuration presence for environment ID and model.
  - Calls AdminClient.ensure_template with idempotency key based on template name.
  - Returns template_id on success; translates AdminError to 502.
- POST /admin/identities
  - Accepts external_id, optional name and metadata.
  - Calls AdminClient.ensure_identity with idempotency key based on external_id.
  - Returns identity_id on success; translates AdminError to 502.
- POST /admin/files
  - Requires multipart form fields identity_id and file, optional name.
  - Enforces MAX_UPLOAD_BYTES limit (500 MiB).
  - Calls ForwardClient.upload_file; returns file_id; translates ForwardError to 502.

Request/response schemas:
- IdentityIn:
  - external_id: string (required)
  - name: string | null
  - metadata: dict | null
- POST /admin/templates/bootstrap
  - Request: none
  - Response: { template_id: string }
- POST /admin/identities
  - Request: IdentityIn
  - Response: { identity_id: string }
- POST /admin/files
  - Request: multipart/form-data
    - identity_id: string
    - file: binary
    - name: string (optional)
  - Response: { file_id: string }

Error handling:
- Missing configuration: 400 for bootstrap.
- File too large: 413.
- Not configured: 503 for file upload if forward client is None.
- External failures: 502 with detail from domain errors.

Security:
- All endpoints protected by require_bearer dependency.
- Constant-time token comparison prevents timing attacks.
- Settings enforce minimum length for admin_api_token.

Practical examples:
- Bootstrap template:
  - curl -X POST https://host:port/admin/templates/bootstrap -H "Authorization: Bearer <ADMIN_TOKEN>"
- Ensure identity:
  - curl -X POST https://host:port/admin/identities -H "Authorization: Bearer <ADMIN_TOKEN>" -H "Content-Type: application/json" -d '{"external_id":"user-1","name":"User One"}'
- Upload file:
  - curl -X POST https://host:port/admin/files -H "Authorization: Bearer <ADMIN_TOKEN>" -F "identity_id=user-1" -F "file=@document.pdf" -F "name=document.pdf"

**Section sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:19-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L42)
- [config.py:59-71](file://b3-qoder-backend/src/b3_backend/config.py#L59-L71)
- [client.py:80-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L139)
- [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

### Authentication Mechanism
- Bearer token validation:
  - require_bearer reads Authorization header, expects scheme "bearer", compares token using constant-time comparison against configured admin_api_token.
  - On failure, raises HTTPException 401.
- ASGI wrapper for mounted sub-apps:
  - BearerAuthASGI inspects headers for mounted routes where route dependencies do not apply.
  - Returns 401 PlainTextResponse on unauthorized.

Configuration:
- admin_api_token must be set and at least 16 characters; otherwise startup fails.

Usage:
- Applied globally to admin router via dependencies=[Depends(require_bearer)].
- For mounted MCP sub-app, wrap with BearerAuthASGI.

```mermaid
flowchart TD
Start(["Incoming Request"]) --> CheckHeader["Extract Authorization header"]
CheckHeader --> Scheme{"Scheme == 'bearer'?"}
Scheme --> |No| Unauthorized["Return 401 unauthorized"]
Scheme --> |Yes| Compare["Constant-time compare token vs admin_api_token"]
Compare --> Match{"Match?"}
Match --> |No| Unauthorized
Match --> |Yes| Proceed["Allow request"]
```

**Diagram sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [config.py:59-71](file://b3-qoder-backend/src/b3_backend/config.py#L59-L71)

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [config.py:59-71](file://b3-qoder-backend/src/b3_backend/config.py#L59-L71)

### Admin Client
Responsibilities:
- Manage Administrator SAT tokens via TokenManager.
- Call Qoder Admin API endpoints for templates and identities.
- Implement retry logic for transient errors (429/5xx) with exponential backoff.
- Handle 401 by invalidating cached token and retrying once.
- Provide idempotency keys for create-like operations.
- Resolve conflicts (409) by listing resources and matching by name or external_id.

Key methods:
- ensure_template(name, model, environment_id): POST /templates; resolve existing on 409.
- ensure_identity(external_id, name?, metadata?): POST /identities; cache mapping locally; resolve on 409.

Error handling:
- AdminError raised after retries or unresolved conflict.
- HTTP status codes propagated to callers for translation to HTTP responses.

```mermaid
classDiagram
class AdminClient {
+__init__(http, tokens, mapping, base_url, retry_delays)
+_request(method, path, json, params, idempotency_key)
+ensure_template(name, model, environment_id)
+ensure_identity(external_id, name, metadata)
+_find_identity_by_external_id(external_id)
}
class MappingRepo {
+get_identity_id(external_id)
+save_identity(external_id, identity_id)
}
class TokenManager {
+admin_sat()
+invalidate()
}
AdminClient --> MappingRepo : "uses"
AdminClient --> TokenManager : "uses"
```

**Diagram sources**
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)

**Section sources**
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)

### Forward Client
Responsibilities:
- Manage Identity SAT tokens via token provider callback.
- Call Qoder Forward API for sessions, events, and files.
- Implement retry logic for transient errors (429/5xx) with exponential backoff.
- Handle 401 by refreshing identity token once.
- Parse error codes to raise specific exceptions:
  - SessionBusyError (409 processing)
  - IdentityDisabledError (409 identity_disabled)
  - BudgetExceededError (400 budget exceeded)
- Support SSE streaming for event deltas.

Key methods:
- create_session(identity_id, template_id, budget?, file_ids?, idempotency_key)
- upload_file(identity_id, content, filename, content_type?, idempotency_key?)
- submit_event(identity_id, session_id, event_type, payload, idempotency_key)
- list_events(identity_id, session_id, after_id?)
- stream(identity_id, session_id, last_event_id?)

Upload limits:
- MAX_UPLOAD_BYTES = 500 MiB enforced both in admin endpoint and client.

SSE streaming:
- Uses httpx-sse EventSource to subscribe to agent.message deltas.

```mermaid
classDiagram
class ForwardClient {
+__init__(http, token_provider, base_url, on_auth_error, retry_delays)
+refresh_auth(identity_id)
+_request(method, path, identity_id, json, params, idempotency_key, files, form)
+create_session(identity_id, template_id, budget, file_ids, idempotency_key)
+upload_file(identity_id, content, filename, content_type, idempotency_key)
+submit_event(identity_id, session_id, event_type, payload, idempotency_key)
+list_events(identity_id, session_id, after_id)
+stream(identity_id, session_id, last_event_id)
}
class ForwardError {
+status_code
+code
}
class SessionBusyError
class IdentityDisabledError
class BudgetExceededError
ForwardError <|-- SessionBusyError
ForwardError <|-- IdentityDisabledError
ForwardError <|-- BudgetExceededError
```

**Diagram sources**
- [client.py:33-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L50)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)

**Section sources**
- [client.py:33-50](file://b3-qoder-backend/src/b3_backend/forward/client.py#L33-L50)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)

### Application Composition and Lifecycle
- build_app creates FastAPI instance, defines /healthz, optionally mounts MCP sub-app.
- run initializes shared resources (engine, repos, clients), sets up signal handlers, starts HTTP server, and coordinates shutdown.
- Admin router is included with require_bearer dependency.
- MCP sub-app is mounted only when business API is configured.

```mermaid
sequenceDiagram
participant Main as "run()"
participant App as "build_app()"
participant Router as "build_admin_router()"
participant Server as "uvicorn.Server"
Main->>App : "Create FastAPI, lifespan"
App-->>Main : "FastAPI instance"
Main->>Router : "Build admin router"
Router-->>Main : "APIRouter"
Main->>Server : "Serve with host/port"
Server-->>Main : "Running"
```

**Diagram sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)

**Section sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [app.py:72-175](file://b3-qoder-backend/src/b3_backend/app.py#L72-L175)

## Dependency Analysis
- FastAPI depends on:
  - Admin router built with AdminClient and ForwardClient.
  - Auth dependency require_bearer applied globally to admin routes.
- AdminClient depends on:
  - TokenManager for administrator SAT.
  - MappingRepo for local identity caching.
- ForwardClient depends on:
  - Token provider for identity SAT.
  - httpx-sse for streaming.

External integrations:
- Qoder Admin API for templates and identities.
- Qoder Forward API for sessions, events, and files.

Potential coupling:
- Admin router tightly couples to AdminClient and ForwardClient interfaces.
- Auth dependency is decoupled but requires consistent header format across all entry points.

```mermaid
graph LR
App["FastAPI App"] --> AdminRouter["Admin Router"]
AdminRouter --> AdminClient["AdminClient"]
AdminRouter --> ForwardClient["ForwardClient"]
AdminClient --> TokenManager["TokenManager"]
AdminClient --> MappingRepo["MappingRepo"]
ForwardClient --> TokenProvider["Identity Token Provider"]
AdminClient --> QoderAdmin["Qoder Admin API"]
ForwardClient --> QoderForward["Qoder Forward API"]
```

**Diagram sources**
- [app.py:138-157](file://b3-qoder-backend/src/b3_backend/app.py#L138-L157)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)

**Section sources**
- [app.py:138-157](file://b3-qoder-backend/src/b3_backend/app.py#L138-L157)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py:76-244](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L244)

## Performance Considerations
- Retries: Both AdminClient and ForwardClient implement bounded retries with exponential backoff for 429/5xx.
- Idempotency: Idempotency-Key headers used for create-like operations to avoid duplicate side effects.
- Upload size limit: 500 MiB enforced at API boundary and client level to prevent excessive memory usage.
- Streaming: SSE streaming avoids polling overhead for event deltas.
- Settings validation: Startup-time validation prevents misconfiguration that could degrade performance or cause runtime errors.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- 401 unauthorized:
  - Ensure Authorization header uses scheme "bearer" and matches admin_api_token.
  - Verify admin_api_token meets minimum length requirement.
- 400 bad request:
  - Template bootstrap requires QODER_ENVIRONMENT_ID and QODER_MODEL to be configured.
- 413 payload too large:
  - File exceeds 500 MiB limit; split or compress before upload.
- 502 bad gateway:
  - External Qoder API returned an error; check AdminError or ForwardError details.
- 503 service unavailable:
  - File upload not configured; ensure ForwardClient is available.

Debugging tips:
- Inspect logs for startup messages about cleared leases and server binding.
- Validate settings values (e.g., admin_api_token length, SAT TTL bounds).
- Confirm external API connectivity and token validity; clients auto-refresh on 401 once.

**Section sources**
- [admin.py:25-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L76)
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [config.py:59-71](file://b3-qoder-backend/src/b3_backend/config.py#L59-L71)
- [client.py:80-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L139)
- [client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

## Conclusion
The HTTP API Layer provides secure, validated, and resilient admin endpoints for template bootstrap, identity management, and file uploads. Authentication is enforced via bearer tokens with constant-time comparison, and error handling maps domain errors to appropriate HTTP statuses. Integration with Qoder Admin and Forward APIs leverages retries, idempotency, and streaming for robust operation. Proper configuration and adherence to upload limits ensure reliable performance and security.

[No sources needed since this section summarizes without analyzing specific files]
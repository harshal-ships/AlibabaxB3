# HTTP REST API

<cite>
**Referenced Files in This Document**
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [client.py](file://b3-qoder-backend/src/b3_backend/admin/client.py)
- [forward_client.py](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [test_files.py](file://b3-qoder-backend/tests/unit/test_files.py)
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
This document describes the HTTP REST API surface for the B3 Networks Qoder Integration Backend admin endpoints. It focuses on:
- Template bootstrap
- Identity management
- File upload

It specifies HTTP methods, URL patterns, request/response schemas using Pydantic models, authentication requirements (Bearer token), and error codes. It also includes concrete curl examples, request/response payloads, and error handling patterns. Security considerations, rate limiting strategies, and common integration patterns are included to help client implementations integrate reliably.

## Project Structure
The admin endpoints are mounted under /admin with a global Bearer token guard. The FastAPI application composes routers and dependencies during startup.

```mermaid
graph TB
A["FastAPI app<br/>build_app()"] --> B["include_router('/admin',<br/>dependencies=[Depends(require_bearer)])"]
B --> C["POST /admin/templates/bootstrap"]
B --> D["POST /admin/identities"]
B --> E["POST /admin/files"]
C --> F["AdminClient.ensure_template()"]
D --> G["AdminClient.ensure_identity()"]
E --> H["ForwardClient.upload_file()"]
```

**Diagram sources**
- [app.py:140-148](file://b3-qoder-backend/src/b3_backend/app.py#L140-L148)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)

**Section sources**
- [app.py:39-62](file://b3-qoder-backend/src/b3_backend/app.py#L39-L62)
- [app.py:138-148](file://b3-qoder-backend/src/b3_backend/app.py#L138-L148)

## Core Components
- Authentication guard: require_bearer enforces a constant-time comparison against an admin API token configured via settings. All /admin/* routes depend on this dependency.
- Admin router: defines three POST endpoints under /admin with JSON or multipart/form-data bodies.
- Admin client: calls upstream Qoder Forward APIs with retries, idempotency keys, and 401 refresh logic.
- Forward client: handles file uploads, session creation, events, and SSE streaming; enforces a hard 500 MiB upload limit.

Key behaviors:
- Bearer token is required for all /admin/* routes.
- Template bootstrap requires environment configuration; otherwise returns 400.
- Identity ensure caches external_id to identity_id mapping locally and uses idempotency keys.
- File upload validates size, forwards as multipart/form-data, and returns a file_id.

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [admin.py:14-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L14-L78)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [forward_client.py:30-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L30-L192)

## Architecture Overview
The admin endpoints act as a secure gateway to upstream Qoder services. They validate inputs, enforce auth, and delegate work to AdminClient and ForwardClient.

```mermaid
sequenceDiagram
participant Client as "HTTP Client"
participant App as "FastAPI /admin"
participant Guard as "require_bearer"
participant Admin as "AdminClient"
participant Forward as "ForwardClient"
participant Upstream as "Qoder Forward API"
Client->>App : POST /admin/{endpoint} + Authorization : Bearer <token>
App->>Guard : Validate bearer token
Guard-->>App : OK or 401 unauthorized
App->>Admin : ensure_template / ensure_identity
Admin->>Upstream : POST /templates or /identities (with Idempotency-Key)
Upstream-->>Admin : 200/201 or 409/4xx/5xx
Admin-->>App : template_id or identity_id
App-->>Client : {template_id|identity_id}
Note over App,Forward : For /admin/files
App->>Forward : upload_file(identity_id, content, filename, content_type)
Forward->>Upstream : POST /files multipart/form-data
Upstream-->>Forward : {id : file_...}
Forward-->>App : file_id
App-->>Client : {file_id}
```

**Diagram sources**
- [admin.py:25-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L76)
- [client.py:80-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L139)
- [forward_client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

## Detailed Component Analysis

### Authentication: Bearer Token Guard
- Requirement: Every /admin/* route requires Authorization: Bearer <token>.
- Validation: Constant-time comparison against the configured admin API token. Missing or invalid tokens return 401.
- Scope: Applied via FastAPI dependency on the admin router.

Example:
- curl -H "Authorization: Bearer YOUR_ADMIN_TOKEN" http://host/admin/healthz-equivalent-admin-route

Error codes:
- 401 Unauthorized: missing or invalid Bearer token.

Security notes:
- Use HTTPS in production.
- Store the admin token securely (e.g., secrets manager).
- Avoid logging the token.

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [app.py:145-148](file://b3-qoder-backend/src/b3_backend/app.py#L145-L148)

### Endpoint: POST /admin/templates/bootstrap
Purpose: Ensure a Qoder template exists by name and model within an environment. Returns a template_id.

Request:
- Method: POST
- Path: /admin/templates/bootstrap
- Headers: Authorization: Bearer <token>
- Body: none

Response:
- 200 OK: {"template_id": "<string>"}
- 400 Bad Request: when required environment variables are not configured
- 502 Bad Gateway: when upstream admin operation fails

Validation rules:
- Requires qoder_environment_id and qoder_model to be set; otherwise returns 400.

Idempotency:
- Upstream call uses an idempotency key derived from the template name.

Example:
- curl -X POST -H "Authorization: Bearer YOUR_ADMIN_TOKEN" http://host/admin/templates/bootstrap

Error handling:
- 400 indicates misconfiguration; fix environment variables.
- 502 indicates upstream failure; retry with backoff.

**Section sources**
- [admin.py:25-40](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L40)
- [client.py:80-98](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L98)

### Endpoint: POST /admin/identities
Purpose: Ensure an identity exists for a given external_id and return its identity_id. Accepts optional name and metadata.

Request:
- Method: POST
- Path: /admin/identities
- Headers: Authorization: Bearer <token>
- Content-Type: application/json
- Body schema (Pydantic): IdentityIn
  - external_id: string (required)
  - name: string | null (optional)
  - metadata: dict | null (optional)

Response:
- 200 OK: {"identity_id": "<string>"}
- 502 Bad Gateway: when upstream admin operation fails

Validation rules:
- external_id must be present and non-null.
- name and metadata are optional.

Idempotency:
- Upstream call uses an idempotency key derived from external_id.

Caching:
- Local mapping stores external_id -> identity_id to avoid repeated upstream calls.

Example:
- curl -X POST -H "Authorization: Bearer YOUR_ADMIN_TOKEN" -H "Content-Type: application/json" -d '{"external_id":"wa_123","name":"WhatsApp User","metadata":{"region":"us-east"}}' http://host/admin/identities

Error handling:
- 502 indicates upstream failure; retry with backoff.

**Section sources**
- [admin.py:14-50](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L14-L50)
- [client.py:100-130](file://b3-qoder-backend/src/b3_backend/admin/client.py#L100-L130)

### Endpoint: POST /admin/files
Purpose: Upload a file under an identity and receive a file_id. The returned id can be bound to sessions, templates, or identity files.

Request:
- Method: POST
- Path: /admin/files
- Headers: Authorization: Bearer <token>
- Content-Type: multipart/form-data
- Fields:
  - identity_id: string (required)
  - file: binary (required)
  - name: string | null (optional; if omitted, falls back to file.filename)

Size limits:
- Hard limit enforced at 500 MiB. Exceeding returns 413.

Content type handling:
- If file.content_type is absent, defaults to application/octet-stream.

Response:
- 200 OK: {"file_id": "<string>"}
- 413 Payload Too Large: when file exceeds 500 MiB
- 502 Bad Gateway: when upstream upload fails
- 503 Service Unavailable: when forward client is not configured

Example:
- curl -X POST -H "Authorization: Bearer YOUR_ADMIN_TOKEN" -F "identity_id=idn_1" -F "name=kb.pdf" -F "file=@report.pdf;type=application/pdf" http://host/admin/files

Error handling:
- 413: reduce payload size.
- 502: retry with backoff; check upstream availability.
- 503: ensure forward client is wired at runtime.

**Section sources**
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)
- [forward_client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- [test_files.py:135-195](file://b3-qoder-backend/tests/unit/test_files.py#L135-L195)

### IdentityIn Model and Validation Rules
Fields:
- external_id: str (required)
- name: str | None (optional)
- metadata: dict | None (optional)

Behavior:
- FastAPI validates presence of external_id.
- Optional fields may be omitted; they are passed through only when provided.

Use cases:
- Provide name for human-readable labeling.
- Attach arbitrary metadata for routing or tagging.

**Section sources**
- [admin.py:14-18](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L14-L18)

### File Upload Process Flow
```mermaid
flowchart TD
Start(["POST /admin/files"]) --> CheckConfig{"Forward client configured?"}
CheckConfig --> |No| Err503["Return 503 Service Unavailable"]
CheckConfig --> |Yes| ReadFile["Read file bytes"]
ReadFile --> SizeCheck{"len(content) <= 500 MiB?"}
SizeCheck --> |No| Err413["Return 413 Payload Too Large"]
SizeCheck --> |Yes| DetermineName{"name provided?"}
DetermineName --> |Yes| UseName["Use 'name'"]
DetermineName --> |No| UseFilename["Use file.filename or 'upload.bin'"]
UseName --> Upload["ForwardClient.upload_file(...)"]
UseFilename --> Upload
Upload --> Success["Return {file_id}"]
Upload --> |ForwardError| Err502["Return 502 Bad Gateway"]
```

**Diagram sources**
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)
- [forward_client.py:166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

## Dependency Analysis
The admin endpoints depend on:
- Authentication dependency (require_bearer)
- AdminClient for template and identity operations
- ForwardClient for file uploads
- Settings for configuration checks

```mermaid
graph LR
Router["/admin Router"] --> Auth["require_bearer"]
Router --> AdminClient["AdminClient"]
Router --> ForwardClient["ForwardClient"]
AdminClient --> Upstream["Qoder Forward API"]
ForwardClient --> Upstream
```

**Diagram sources**
- [app.py:145-148](file://b3-qoder-backend/src/b3_backend/app.py#L145-L148)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [client.py:34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [forward_client.py:76-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L192)

**Section sources**
- [app.py:138-148](file://b3-qoder-backend/src/b3_backend/app.py#L138-L148)
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)

## Performance Considerations
- Retries: Both AdminClient and ForwardClient implement bounded retries for 429/5xx with exponential backoff (1s, 2s, 4s) and reuse the same Idempotency-Key.
- Idempotency: Use stable idempotency keys for create/upload operations to safely retry.
- Streaming: For event consumption, use SSE stream endpoints rather than polling.
- Memory: File upload reads into memory; ensure clients respect the 500 MiB limit and chunk large payloads where possible.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- 401 Unauthorized:
  - Cause: Missing or invalid Authorization header.
  - Fix: Include Authorization: Bearer <configured_admin_token>.
- 400 Bad Request (template bootstrap):
  - Cause: Missing qoder_environment_id or qoder_model.
  - Fix: Configure both environment variables before calling bootstrap.
- 413 Payload Too Large:
  - Cause: File exceeds 500 MiB.
  - Fix: Reduce file size or split content.
- 502 Bad Gateway:
  - Cause: Upstream admin or forward API failure.
  - Fix: Retry with backoff; verify upstream health.
- 503 Service Unavailable:
  - Cause: Forward client not configured.
  - Fix: Ensure forward client is wired at runtime.

Rate limiting and resilience:
- Clients should implement exponential backoff and jitter for retries.
- Use Idempotency-Key headers for safe retries on create/upload operations.
- Monitor 429 responses and adapt retry intervals accordingly.

**Section sources**
- [auth.py:11-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L42)
- [admin.py:25-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L76)
- [client.py:50-79](file://b3-qoder-backend/src/b3_backend/admin/client.py#L50-L79)
- [forward_client.py:97-131](file://b3-qoder-backend/src/b3_backend/forward/client.py#L97-L131)

## Conclusion
The admin endpoints provide a secure, idempotent, and resilient interface for bootstrapping templates, ensuring identities, and uploading files. Clients should:
- Always include a valid Bearer token.
- Respect the 500 MiB upload limit.
- Use idempotency keys for create/upload operations.
- Implement retries with exponential backoff for transient errors.
- Handle specific error codes (401, 400, 413, 502, 503) appropriately.

[No sources needed since this section summarizes without analyzing specific files]
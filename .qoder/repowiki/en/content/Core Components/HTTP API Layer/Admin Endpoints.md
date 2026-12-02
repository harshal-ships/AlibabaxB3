# Admin Endpoints

<cite>
**Referenced Files in This Document**
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [client.py (AdminClient)](file://b3-qoder-backend/src/b3_backend/admin/client.py)
- [client.py (ForwardClient)](file://b3-qoder-backend/src/b3_backend/forward/client.py)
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
This document describes the Admin API surface exposed by the B3 Networks Qoder Integration Backend. It focuses on three administrative endpoints:
- Template bootstrap: POST /admin/templates/bootstrap
- Identity management: POST /admin/identities
- File upload: POST /admin/files

For each endpoint, we specify HTTP methods, URL patterns, request/response schemas, authentication requirements, error handling, and practical examples. We also explain how these endpoints integrate with the broader system through the AdminClient and ForwardClient services, configuration dependencies, validation rules, and security considerations.

## Project Structure
The admin endpoints are defined in the FastAPI router under http_api/admin.py. The router is mounted into the application with a global bearer guard that validates requests using a shared secret token. The endpoints delegate to:
- AdminClient for template and identity operations against the Qoder forward admin API
- ForwardClient for file uploads to the Qoder forward API

```mermaid
graph TB
Client["Admin Client"] --> Router["FastAPI Router<br/>/admin/*"]
Router --> Guard["Bearer Auth Guard<br/>require_bearer"]
Router --> Bootstrap["POST /templates/bootstrap"]
Router --> Identities["POST /identities"]
Router --> Upload["POST /files"]
Bootstrap --> AdminClient["AdminClient"]
Identities --> AdminClient
Upload --> ForwardClient["ForwardClient"]
AdminClient --> QoderAdmin["Qoder Admin API"]
ForwardClient --> QoderForward["Qoder Forward API"]
```

**Diagram sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)
- [app.py:147-150](file://b3-qoder-backend/src/b3_backend/app.py#L147-L150)
- [client.py (AdminClient):34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py (ForwardClient):76-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L192)

**Section sources**
- [admin.py:1-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L78)
- [auth.py:1-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L1-L42)
- [app.py:140-150](file://b3-qoder-backend/src/b3_backend/app.py#L140-L150)

## Core Components
- Admin API Router: Defines the three endpoints and their request/response contracts.
- Bearer Authentication Guard: Validates the Authorization header using a constant-time comparison against a configured secret.
- AdminClient: Handles template and identity bootstrap with retries, idempotency keys, and local mapping cache.
- ForwardClient: Handles file uploads and session operations with retries, idempotency keys, and typed errors.

Key responsibilities:
- Validation: Request body fields and size limits enforced at the API layer.
- Security: Bearer token required; internal tokens managed via TokenManager.
- Resilience: Retries and idempotency for external calls.
- Configuration: Settings control base URLs, model names, environment IDs, and upload limits.

**Section sources**
- [admin.py:14-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L14-L78)
- [auth.py:11-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L26)
- [client.py (AdminClient):20-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L20-L139)
- [client.py (ForwardClient):30-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L30-L192)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

## Architecture Overview
The admin endpoints sit behind a FastAPI router protected by a bearer dependency. They call downstream services:
- AdminClient communicates with the Qoder forward admin API (/api/v1/forward/templates, /api/v1/forward/identities).
- ForwardClient communicates with the Qoder forward API (/api/v1/forward/files) for file uploads.

```mermaid
sequenceDiagram
participant Caller as "Admin Caller"
participant FastAPI as "FastAPI Router"
participant Guard as "Bearer Guard"
participant AdminSvc as "AdminClient"
participant FwdSvc as "ForwardClient"
participant Qoder as "Qoder API"
Caller->>FastAPI : POST /admin/templates/bootstrap
FastAPI->>Guard : validate Authorization
Guard-->>FastAPI : ok or 401
FastAPI->>AdminSvc : ensure_template(...)
AdminSvc->>Qoder : POST /templates (idempotent)
Qoder-->>AdminSvc : {id} or conflict
AdminSvc-->>FastAPI : template_id
FastAPI-->>Caller : {template_id}
Caller->>FastAPI : POST /admin/identities
FastAPI->>Guard : validate Authorization
Guard-->>FastAPI : ok or 401
FastAPI->>AdminSvc : ensure_identity(...)
AdminSvc->>Qoder : POST /identities (idempotent)
Qoder-->>AdminSvc : {id} or conflict
AdminSvc-->>FastAPI : identity_id
FastAPI-->>Caller : {identity_id}
Caller->>FastAPI : POST /admin/files (multipart)
FastAPI->>Guard : validate Authorization
Guard-->>FastAPI : ok or 401
FastAPI->>FwdSvc : upload_file(identity_id, content, filename)
FwdSvc->>Qoder : POST /files (multipart)
Qoder-->>FwdSvc : {id}
FwdSvc-->>FastAPI : file_id
FastAPI-->>Caller : {file_id}
```

**Diagram sources**
- [admin.py:25-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L76)
- [client.py (AdminClient):80-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L139)
- [client.py (ForwardClient):166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)

## Detailed Component Analysis

### Endpoint: POST /admin/templates/bootstrap
- Purpose: Ensure a Qoder template exists for the configured environment and model, returning its ID.
- Authentication: Required. Bearer token validated by require_bearer.
- Request: None (configuration-driven).
- Response: JSON object with template_id.
- Configuration dependencies:
  - qoder_environment_id
  - qoder_model
  - qoder_template_name
  - qoder_api_base_url
- Error handling:
  - 400 if required settings are missing.
  - 502 if AdminClient raises an error (e.g., upstream failure or conflict resolution failure).

Practical example:
- Request:
  - Method: POST
  - Path: /admin/templates/bootstrap
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
- Response:
  - 200 OK: {"template_id": "<string>"}
  - 400 Bad Request: detail indicates missing configuration
  - 502 Bad Gateway: detail from AdminError

Validation rules:
- Requires qoder_environment_id and qoder_model to be set; otherwise returns 400.

Security considerations:
- Protected by bearer guard.
- Internal calls use Administrator SAT via TokenManager.

**Section sources**
- [admin.py:25-40](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L40)
- [client.py (AdminClient):80-98](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L98)
- [config.py:24-30](file://b3-qoder-backend/src/b3_backend/config.py#L24-L30)

### Endpoint: POST /admin/identities
- Purpose: Ensure an identity exists for a given external_id, optionally setting name and metadata, and return its ID.
- Authentication: Required. Bearer token validated by require_bearer.
- Request schema:
  - external_id: string (required)
  - name: string | null (optional)
  - metadata: dict | null (optional)
- Response: JSON object with identity_id.
- Error handling:
  - 502 if AdminClient raises an error (e.g., upstream failure or lookup failure after conflict).

Practical example:
- Request:
  - Method: POST
  - Path: /admin/identities
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
  - Body: {"external_id": "ext-123", "name": "Alice", "metadata": {"role": "user"}}
- Response:
  - 200 OK: {"identity_id": "<string>"}
  - 502 Bad Gateway: detail from AdminError

Validation rules:
- external_id must be present.
- Optional fields can be omitted.

Security considerations:
- Protected by bearer guard.
- Uses local mapping cache to avoid redundant calls.

**Section sources**
- [admin.py:42-50](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L42-L50)
- [client.py (AdminClient):100-130](file://b3-qoder-backend/src/b3_backend/admin/client.py#L100-L130)

### Endpoint: POST /admin/files
- Purpose: Upload a file under an identity and return a file ID suitable for binding in sessions or templates.
- Authentication: Required. Bearer token validated by require_bearer.
- Request schema (multipart/form-data):
  - identity_id: string (required)
  - file: binary file (required)
  - name: string | null (optional; used as filename if provided)
- Response: JSON object with file_id.
- Size limit: Enforced client-side before forwarding; 500 MiB maximum.
- Error handling:
  - 503 if ForwardClient is not configured.
  - 413 if file exceeds the upload limit.
  - 502 if ForwardClient raises an error.

Practical example:
- Request:
  - Method: POST
  - Path: /admin/files
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
  - Form fields:
    - identity_id: "idn-abc"
    - file: <binary payload>
    - name: "report.pdf"
- Response:
  - 200 OK: {"file_id": "file_xyz"}
  - 503 Service Unavailable: detail indicates upload not configured
  - 413 Payload Too Large: detail indicates exceeding limit
  - 502 Bad Gateway: detail from ForwardError

Validation rules:
- Content length checked against MAX_UPLOAD_BYTES.
- Filename defaults to provided name, file.filename, or "upload.bin".

Security considerations:
- Protected by bearer guard.
- ForwardClient uses identity-specific tokens for authenticated uploads.

**Section sources**
- [admin.py:52-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L52-L76)
- [client.py (ForwardClient):166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- [config.py:30-31](file://b3-qoder-backend/src/b3_backend/config.py#L30-L31)

## Dependency Analysis
The admin endpoints depend on:
- FastAPI router and bearer guard for routing and authentication.
- AdminClient for template and identity operations.
- ForwardClient for file uploads.
- Settings for configuration values.

```mermaid
classDiagram
class AdminRouter {
+bootstrap_template()
+ensure_identity(body)
+upload_file(identity_id, file, name)
}
class BearerGuard {
+require_bearer(authorization)
}
class AdminClient {
+ensure_template(name, model, environment_id)
+ensure_identity(external_id, name, metadata)
}
class ForwardClient {
+upload_file(identity_id, content, filename, content_type)
}
class Settings {
+qoder_environment_id
+qoder_model
+qoder_template_name
+qoder_api_base_url
}
AdminRouter --> BearerGuard : "uses"
AdminRouter --> AdminClient : "delegates"
AdminRouter --> ForwardClient : "delegates"
AdminRouter --> Settings : "reads"
```

**Diagram sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)
- [client.py (AdminClient):34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py (ForwardClient):76-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L192)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

**Section sources**
- [admin.py:20-78](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L20-L78)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)
- [client.py (AdminClient):34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py (ForwardClient):76-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L192)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

## Performance Considerations
- Retries and backoff: Both AdminClient and ForwardClient implement retry loops for transient failures (429/5xx) with exponential delays.
- Idempotency: Requests include idempotency keys to safely retry without side effects.
- Local caching: AdminClient caches identity mappings to reduce remote calls.
- Upload limits: Hard limit enforced to prevent oversized payloads.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Missing configuration for template bootstrap:
  - Symptom: 400 with detail indicating missing QODER_ENVIRONMENT_ID or QODER_MODEL.
  - Resolution: Set required settings in environment or .env.
- Unauthorized access:
  - Symptom: 401 unauthorized.
  - Resolution: Provide a valid Bearer token matching ADMIN_API_TOKEN.
- Upstream failures:
  - Symptom: 502 Bad Gateway with details from AdminError or ForwardError.
  - Resolution: Check Qoder API availability and credentials; inspect logs for retry behavior.
- File upload not configured:
  - Symptom: 503 with detail indicating upload is not configured.
  - Resolution: Ensure ForwardClient is initialized and qoder_api_base_url is set.
- File too large:
  - Symptom: 413 Payload Too Large.
  - Resolution: Reduce file size below 500 MiB.

**Section sources**
- [admin.py:25-76](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L25-L76)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)
- [client.py (AdminClient):80-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L139)
- [client.py (ForwardClient):166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)

## Conclusion
The Admin API provides secure, resilient endpoints for bootstrapping templates, managing identities, and uploading files within the B3 Networks Qoder Integration Backend. These endpoints integrate tightly with AdminClient and ForwardClient, leveraging retries, idempotency, and configuration-driven behavior. Proper authentication and configuration are essential for reliable operation.

[No sources needed since this section summarizes without analyzing specific files]
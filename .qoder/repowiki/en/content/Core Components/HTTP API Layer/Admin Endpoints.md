# Admin Endpoints

<cite>
**Referenced Files in This Document**
- [admin.py](file://b3-qoder-backend/src/b3_backend/http_api/admin.py)
- [auth.py](file://b3-qoder-backend/src/b3_backend/http_api/auth.py)
- [client.py (AdminClient)](file://b3-qoder-backend/src/b3_backend/admin/client.py)
- [lifecycle.py](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py)
- [client.py (ForwardClient)](file://b3-qoder-backend/src/b3_backend/forward/client.py)
- [app.py](file://b3-qoder-backend/src/b3_backend/app.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [reconcile.py](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py)
</cite>

## Update Summary
**Changes Made**
- Added documentation for new identity lifecycle endpoints (/admin/identities/{identity_id}/disable, /enable, /clear, DELETE /admin/identities/{identity_id})
- Added documentation for identity configuration endpoint (/admin/identities/{identity_id}/templates/{template_id}/config)
- Added documentation for usage reporting endpoints (/admin/usage/report, /admin/usage/stats)
- Updated architecture diagrams to include new components
- Enhanced troubleshooting section with new endpoint scenarios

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
This document describes the Admin API surface exposed by the B3 Networks Qoder Integration Backend. It focuses on administrative endpoints including:
- Template bootstrap: POST /admin/templates/bootstrap
- Identity management: POST /admin/identities
- File upload: POST /admin/files
- Identity lifecycle management: POST /admin/identities/{identity_id}/disable, /enable, /clear, DELETE /admin/identities/{identity_id}
- Identity configuration: POST /admin/identities/{identity_id}/templates/{template_id}/config
- Usage reporting: GET /admin/usage/report, GET /admin/usage/stats

For each endpoint, we specify HTTP methods, URL patterns, request/response schemas, authentication requirements, error handling, and practical examples. We also explain how these endpoints integrate with the broader system through the AdminClient, ForwardClient, IdentityLifecycle, and UsageReconciler services, configuration dependencies, validation rules, and security considerations.

## Project Structure
The admin endpoints are defined in the FastAPI router under http_api/admin.py. The router is mounted into the application with a global bearer guard that validates requests using a shared secret token. The endpoints delegate to:
- AdminClient for template and identity operations against the Qoder forward admin API
- ForwardClient for file uploads to the Qoder forward API
- IdentityLifecycle for identity state management operations
- UsageReconciler for usage data reconciliation and reporting

```mermaid
graph TB
Client["Admin Client"] --> Router["FastAPI Router<br/>/admin/*"]
Router --> Guard["Bearer Auth Guard<br/>require_bearer"]
Router --> Bootstrap["POST /templates/bootstrap"]
Router --> Identities["POST /identities"]
Router --> Upload["POST /files"]
Router --> Lifecycle["Identity Lifecycle<br/>/identities/{id}/disable,<br/>/enable, /clear, DELETE"]
Router --> Config["Identity Config<br/>/identities/{id}/templates/{tid}/config"]
Router --> UsageReport["Usage Report<br/>GET /usage/report,<br/>GET /usage/stats"]
Bootstrap --> AdminClient["AdminClient"]
Identities --> AdminClient
Upload --> ForwardClient["ForwardClient"]
Lifecycle --> IdentityLifecycle["IdentityLifecycle"]
Config --> IdentityLifecycle
UsageReport --> UsageReconciler["UsageReconciler"]
AdminClient --> QoderAdmin["Qoder Admin API"]
ForwardClient --> QoderForward["Qoder Forward API"]
```

**Diagram sources**
- [admin.py:44-160](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L44-L160)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)
- [app.py:193-198](file://b3-qoder-backend/src/b3_backend/app.py#L193-L198)
- [client.py (AdminClient):34-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L139)
- [client.py (ForwardClient):76-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L192)
- [lifecycle.py:25-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L25-L74)
- [reconcile.py:51-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L51-L171)

**Section sources**
- [admin.py:1-162](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L1-L162)
- [auth.py:1-42](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L1-L42)
- [app.py:140-198](file://b3-qoder-backend/src/b3_backend/app.py#L140-L198)

## Core Components
- Admin API Router: Defines all administrative endpoints and their request/response contracts.
- Bearer Authentication Guard: Validates the Authorization header using a constant-time comparison against a configured secret.
- AdminClient: Handles template and identity bootstrap with retries, idempotency keys, and local mapping cache.
- ForwardClient: Handles file uploads and session operations with retries, idempotency keys, and typed errors.
- IdentityLifecycle: Orchestrates identity state changes (disable, enable, clear, delete) with local state synchronization.
- UsageReconciler: Performs hourly usage reconciliation between local ledger and Qoder API, providing usage reports.

Key responsibilities:
- Validation: Request body fields and size limits enforced at the API layer.
- Security: Bearer token required; internal tokens managed via TokenManager.
- Resilience: Retries and idempotency for external calls.
- Configuration: Settings control base URLs, model names, environment IDs, and upload limits.
- State Management: Local state synchronization for identity lifecycle operations.
- Monitoring: Usage reconciliation and reporting capabilities.

**Section sources**
- [admin.py:16-160](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L16-L160)
- [auth.py:11-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L11-L26)
- [client.py (AdminClient):20-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L20-L139)
- [client.py (ForwardClient):30-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L30-L192)
- [lifecycle.py:25-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L25-L74)
- [reconcile.py:51-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L51-L171)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

## Architecture Overview
The admin endpoints sit behind a FastAPI router protected by a bearer dependency. They call downstream services:
- AdminClient communicates with the Qoder forward admin API (/api/v1/forward/templates, /api/v1/forward/identities).
- ForwardClient communicates with the Qoder forward API (/api/v1/forward/files) for file uploads.
- IdentityLifecycle orchestrates identity state changes with local state synchronization.
- UsageReconciler performs hourly usage reconciliation and provides usage reports.

```mermaid
sequenceDiagram
participant Caller as "Admin Caller"
participant FastAPI as "FastAPI Router"
participant Guard as "Bearer Guard"
participant AdminSvc as "AdminClient"
participant FwdSvc as "ForwardClient"
participant LifeSvc as "IdentityLifecycle"
participant UsageSvc as "UsageReconciler"
participant Qoder as "Qoder API"
Note over Caller,Qoder : Template Bootstrap Flow
Caller->>FastAPI : POST /admin/templates/bootstrap
FastAPI->>Guard : validate Authorization
Guard-->>FastAPI : ok or 401
FastAPI->>AdminSvc : ensure_template(...)
AdminSvc->>Qoder : POST /templates (idempotent)
Qoder-->>AdminSvc : {id} or conflict
AdminSvc-->>FastAPI : template_id
FastAPI-->>Caller : {template_id}
Note over Caller,Qoder : Identity Lifecycle Flow
Caller->>FastAPI : POST /admin/identities/{id}/disable
FastAPI->>Guard : validate Authorization
Guard-->>FastAPI : ok or 401
FastAPI->>LifeSvc : disable(identity_id)
LifeSvc->>AdminSvc : disable_identity(identity_id)
AdminSvc->>Qoder : POST /identities/{id}/disable
Qoder-->>AdminSvc : {id, enabled : false}
LifeSvc->>LifeSvc : sync local state + invalidate tokens
LifeSvc-->>FastAPI : response
FastAPI-->>Caller : {id, enabled : false}
Note over Caller,Qoder : Usage Reporting Flow
Caller->>FastAPI : GET /admin/usage/report
FastAPI->>Guard : validate Authorization
Guard-->>FastAPI : ok or 401
FastAPI->>UsageSvc : access last_report
UsageSvc-->>FastAPI : report data
FastAPI-->>Caller : usage report
```

**Diagram sources**
- [admin.py:44-160](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L44-L160)
- [client.py (AdminClient):80-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L139)
- [client.py (ForwardClient):166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- [lifecycle.py:33-59](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L33-L59)
- [reconcile.py:74-86](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L74-L86)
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
- [admin.py:44-59](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L44-L59)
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
- [admin.py:61-69](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L61-L69)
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
- [admin.py:71-95](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L71-L95)
- [client.py (ForwardClient):166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- [config.py:30-31](file://b3-qoder-backend/src/b3_backend/config.py#L30-L31)

### New Endpoint: POST /admin/identities/{identity_id}/disable
- Purpose: Disable an identity, preventing new sessions while preserving historical data.
- Authentication: Required. Bearer token validated by require_bearer.
- Request: None.
- Response: JSON object with identity status (typically includes id and enabled: false).
- Configuration dependencies:
  - IdentityLifecycle service must be configured.
- Error handling:
  - 503 if IdentityLifecycle is not configured.
  - 502 if AdminClient raises an error (e.g., upstream failure).

Practical example:
- Request:
  - Method: POST
  - Path: /admin/identities/idn-123/disable
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
- Response:
  - 200 OK: {"id": "idn-123", "enabled": false}
  - 503 Service Unavailable: detail indicates lifecycle not configured
  - 502 Bad Gateway: detail from AdminError

Behavior:
- Calls Qoder API to disable the identity.
- Updates local mapping to mark identity as disabled.
- Invalidates cached tokens for the identity.
- Returns the upstream response.

**Section sources**
- [admin.py:102-107](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L102-L107)
- [lifecycle.py:33-38](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L33-L38)
- [client.py (AdminClient):151-154](file://b3-qoder-backend/src/b3_backend/admin/client.py#L151-L154)

### New Endpoint: POST /admin/identities/{identity_id}/enable
- Purpose: Re-enable a previously disabled identity, allowing new sessions.
- Authentication: Required. Bearer token validated by require_bearer.
- Request: None.
- Response: JSON object with identity status (typically includes id and enabled: true).
- Configuration dependencies:
  - IdentityLifecycle service must be configured.
- Error handling:
  - 503 if IdentityLifecycle is not configured.
  - 502 if AdminClient raises an error (e.g., upstream failure).

Practical example:
- Request:
  - Method: POST
  - Path: /admin/identities/idn-123/enable
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
- Response:
  - 200 OK: {"id": "idn-123", "enabled": true}
  - 503 Service Unavailable: detail indicates lifecycle not configured
  - 502 Bad Gateway: detail from AdminError

Behavior:
- Calls Qoder API to enable the identity.
- Updates local mapping to mark identity as enabled.
- Invalidates cached tokens for the identity.
- Returns the upstream response.

**Section sources**
- [admin.py:109-114](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L109-L114)
- [lifecycle.py:40-45](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L40-L45)
- [client.py (AdminClient):156-158](file://b3-qoder-backend/src/b3_backend/admin/client.py#L156-L158)

### New Endpoint: POST /admin/identities/{identity_id}/clear
- Purpose: Clear identity data (configs, sessions, vaults, files) while keeping the identity itself.
- Authentication: Required. Bearer token validated by require_bearer.
- Request schema:
  - reason: string | null (optional; reason for clearing data)
- Response: JSON object with identity status.
- Configuration dependencies:
  - IdentityLifecycle service must be configured.
- Error handling:
  - 503 if IdentityLifecycle is not configured.
  - 502 if AdminClient raises an error (e.g., upstream failure).

Practical example:
- Request:
  - Method: POST
  - Path: /admin/identities/idn-123/clear
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
  - Body: {"reason": "data cleanup"}
- Response:
  - 200 OK: {"id": "idn-123"}
  - 503 Service Unavailable: detail indicates lifecycle not configured
  - 502 Bad Gateway: detail from AdminError

Behavior:
- Calls Qoder API to clear identity data.
- Archives local sessions for the identity.
- Invalidates cached tokens for the identity.
- Returns the upstream response.

**Section sources**
- [admin.py:116-123](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L116-L123)
- [lifecycle.py:47-52](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L47-L52)
- [client.py (AdminClient):160-170](file://b3-qoder-backend/src/b3_backend/admin/client.py#L160-L170)

### New Endpoint: DELETE /admin/identities/{identity_id}
- Purpose: Soft-delete an identity, preventing new sessions while preserving historical data.
- Authentication: Required. Bearer token validated by require_bearer.
- Request: None.
- Response: JSON object with deletion confirmation.
- Configuration dependencies:
  - IdentityLifecycle service must be configured.
- Error handling:
  - 503 if IdentityLifecycle is not configured.
  - 502 if AdminClient raises an error (e.g., upstream failure).

Practical example:
- Request:
  - Method: DELETE
  - Path: /admin/identities/idn-123
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
- Response:
  - 200 OK: {"id": "idn-123", "deleted": true}
  - 503 Service Unavailable: detail indicates lifecycle not configured
  - 502 Bad Gateway: detail from AdminError

Behavior:
- Calls Qoder API to delete the identity.
- Soft-deletes local mapping (tombstones the identity).
- Invalidates cached tokens for the identity.
- Returns the upstream response.

**Section sources**
- [admin.py:125-130](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L125-L130)
- [lifecycle.py:54-59](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L54-L59)
- [client.py (AdminClient):172-178](file://b3-qoder-backend/src/b3_backend/admin/client.py#L172-L178)

### New Endpoint: POST /admin/identities/{identity_id}/templates/{template_id}/config
- Purpose: Configure identity-specific overrides for a template's configuration.
- Authentication: Required. Bearer token validated by require_bearer.
- Request schema:
  - identity_config: dict (required; configuration overrides)
  - name: string | null (optional; override display name)
  - metadata: dict | null (optional; override metadata)
- Response: JSON object with configuration result.
- Configuration dependencies:
  - IdentityLifecycle service must be configured.
- Error handling:
  - 503 if IdentityLifecycle is not configured.
  - 502 if AdminClient raises an error (e.g., upstream failure).

Practical example:
- Request:
  - Method: POST
  - Path: /admin/identities/idn-123/templates/tpl-456/config
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
  - Body: {"identity_config": {"key": "value"}, "name": "Custom Name", "metadata": {"env": "prod"}}
- Response:
  - 200 OK: {"id": "config-id"}
  - 503 Service Unavailable: detail indicates lifecycle not configured
  - 502 Bad Gateway: detail from AdminError

Behavior:
- Calls Qoder API to upsert identity-specific configuration.
- No local state synchronization (Forward owns effective config).
- Returns the upstream response.

**Section sources**
- [admin.py:132-143](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L132-L143)
- [lifecycle.py:61-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L61-L74)
- [client.py (AdminClient):180-202](file://b3-qoder-backend/src/b3_backend/admin/client.py#L180-L202)

### New Endpoint: GET /admin/usage/report
- Purpose: Retrieve the latest hourly usage reconciliation report.
- Authentication: Required. Bearer token validated by require_bearer.
- Request: None.
- Response: JSON object containing usage reconciliation data.
- Configuration dependencies:
  - UsageReconciler service must be configured.
- Error handling:
  - 503 if UsageReconciler is not configured.
  - 404 if no reconciliation has completed yet.

Practical example:
- Request:
  - Method: GET
  - Path: /admin/usage/report
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
- Response:
  - 200 OK: {"start_at": "...", "end_at": "...", "identities": {...}, "mismatches": 0, "templates": [...], "session_totals": {...}}
  - 503 Service Unavailable: detail indicates usage reconciliation not configured
  - 404 Not Found: detail indicates no reconciliation has completed yet

Response structure:
- start_at/end_at: Time window boundaries
- identities: Per-identity credit reconciliation data
- mismatches: Count of identities with credit discrepancies
- templates: Template usage data (if configured)
- session_totals: Cumulative session usage snapshots

**Section sources**
- [admin.py:145-152](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L145-L152)
- [reconcile.py:74-86](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L74-L86)

### New Endpoint: GET /admin/usage/stats
- Purpose: Retrieve account-level current usage statistics directly from the Qoder API.
- Authentication: Required. Bearer token validated by require_bearer.
- Request: None.
- Response: JSON object with current account statistics.
- Error handling:
  - 502 if AdminClient raises an error (e.g., upstream failure).

Practical example:
- Request:
  - Method: GET
  - Path: /admin/usage/stats
  - Headers: Authorization: Bearer <ADMIN_API_TOKEN>
- Response:
  - 200 OK: {"total_credits": "...", "active_identities": "...", ...}
  - 502 Bad Gateway: detail from AdminError

**Section sources**
- [admin.py:154-160](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L154-L160)
- [client.py (AdminClient):261-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L261-L266)

## Dependency Analysis
The admin endpoints depend on:
- FastAPI router and bearer guard for routing and authentication.
- AdminClient for template and identity operations.
- ForwardClient for file uploads.
- IdentityLifecycle for identity state management.
- UsageReconciler for usage reconciliation and reporting.
- Settings for configuration values.

```mermaid
classDiagram
class AdminRouter {
+bootstrap_template()
+ensure_identity(body)
+upload_file(identity_id, file, name)
+disable_identity(identity_id)
+enable_identity(identity_id)
+clear_identity(identity_id, body)
+delete_identity(identity_id)
+upsert_config(identity_id, template_id, body)
+usage_report()
+usage_stats()
}
class BearerGuard {
+require_bearer(authorization)
}
class AdminClient {
+ensure_template(name, model, environment_id)
+ensure_identity(external_id, name, metadata)
+disable_identity(identity_id)
+enable_identity(identity_id)
+clear_identity(identity_id, reason)
+delete_identity(identity_id)
+upsert_identity_config(identity_id, template_id, identity_config, name, metadata)
+list_identity_usage(start_at, end_at, identity_ids, template_ids)
+list_template_usage(start_at, end_at, identity_ids, template_ids)
+identity_stats()
}
class ForwardClient {
+upload_file(identity_id, content, filename, content_type)
}
class IdentityLifecycle {
+disable(identity_id)
+enable(identity_id)
+clear(identity_id, reason)
+delete(identity_id)
+upsert_config(identity_id, template_id, identity_config, name, metadata)
}
class UsageReconciler {
+reconcile_hour(start, end)
+run(stop)
+last_report
}
class Settings {
+qoder_environment_id
+qoder_model
+qoder_template_name
+qoder_api_base_url
+usage_reconcile_enabled
+usage_reconcile_catchup_hours
}
AdminRouter --> BearerGuard : "uses"
AdminRouter --> AdminClient : "delegates"
AdminRouter --> ForwardClient : "delegates"
AdminRouter --> IdentityLifecycle : "delegates"
AdminRouter --> UsageReconciler : "delegates"
AdminRouter --> Settings : "reads"
```

**Diagram sources**
- [admin.py:34-160](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L34-L160)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)
- [client.py (AdminClient):34-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L266)
- [client.py (ForwardClient):76-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L192)
- [lifecycle.py:25-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L25-L74)
- [reconcile.py:51-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L51-L171)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

**Section sources**
- [admin.py:34-160](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L34-L160)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)
- [client.py (AdminClient):34-266](file://b3-qoder-backend/src/b3_backend/admin/client.py#L34-L266)
- [client.py (ForwardClient):76-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L76-L192)
- [lifecycle.py:25-74](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L25-L74)
- [reconcile.py:51-171](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L51-L171)
- [config.py:8-78](file://b3-qoder-backend/src/b3_backend/config.py#L8-L78)

## Performance Considerations
- Retries and backoff: Both AdminClient and ForwardClient implement retry loops for transient failures (429/5xx) with exponential delays.
- Idempotency: Requests include idempotency keys to safely retry without side effects.
- Local caching: AdminClient caches identity mappings to reduce remote calls.
- Upload limits: Hard limit enforced to prevent oversized payloads.
- Usage reconciliation: Hourly scheduled jobs with crash safety and catch-up capabilities.
- Token invalidation: Identity lifecycle operations automatically invalidate cached tokens to prevent stale authentication.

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
- Identity lifecycle not configured:
  - Symptom: 503 with detail indicating identity lifecycle is not configured.
  - Resolution: Ensure IdentityLifecycle service is properly wired when building the admin router.
- Usage reconciliation not configured:
  - Symptom: 503 with detail indicating usage reconciliation is not configured.
  - Resolution: Ensure UsageReconciler service is properly wired and usage_reconcile_enabled is set to true.
- No usage report available:
  - Symptom: 404 with detail indicating no reconciliation has completed yet.
  - Resolution: Wait for the first hourly reconciliation cycle to complete (scheduled at minute 10 Shanghai time).
- Identity state inconsistencies:
  - Symptom: Identity appears enabled locally but disabled upstream.
  - Resolution: Use the enable/disable endpoints to synchronize state; check logs for token invalidation events.

**Section sources**
- [admin.py:44-160](file://b3-qoder-backend/src/b3_backend/http_api/admin.py#L44-L160)
- [auth.py:19-26](file://b3-qoder-backend/src/b3_backend/http_api/auth.py#L19-L26)
- [client.py (AdminClient):80-139](file://b3-qoder-backend/src/b3_backend/admin/client.py#L80-L139)
- [client.py (ForwardClient):166-192](file://b3-qoder-backend/src/b3_backend/forward/client.py#L166-L192)
- [lifecycle.py:33-59](file://b3-qoder-backend/src/b3_backend/admin/lifecycle.py#L33-L59)
- [reconcile.py:74-86](file://b3-qoder-backend/src/b3_backend/usage/reconcile.py#L74-L86)

## Conclusion
The Admin API provides secure, resilient endpoints for bootstrapping templates, managing identities, uploading files, controlling identity lifecycles, configuring identity-specific settings, and monitoring usage within the B3 Networks Qoder Integration Backend. These endpoints integrate tightly with AdminClient, ForwardClient, IdentityLifecycle, and UsageReconciler, leveraging retries, idempotency, configuration-driven behavior, and comprehensive state management. Proper authentication and configuration are essential for reliable operation across all administrative functions.
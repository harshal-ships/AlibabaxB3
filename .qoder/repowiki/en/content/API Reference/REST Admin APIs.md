# REST Admin APIs

<cite>
**Referenced Files in This Document**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)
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
10. [Appendices](#appendices)

## Introduction
This document specifies the administrative REST API surface for the B3Networks Qoder Integration, focusing on:
- Template management
- Identity administration
- Usage analytics

It provides endpoint specifications (methods, URL patterns, headers, parameters), request/response schemas, authentication requirements, status codes, error responses, rate limiting policies, security considerations, and best practices for consuming the admin APIs. It also includes practical examples for common administrative operations such as creating templates, managing user identities, and retrieving usage metrics.

Where applicable, diagrams illustrate architecture, data flows, and state transitions to aid understanding.

## Project Structure
The repository contains a single architectural overview artifact that describes the integration’s components and their interactions. The admin API is exposed by an internal service layer that orchestrates template storage, identity providers, and analytics collectors.

```mermaid
graph TB
subgraph "Admin API"
A["Template Management"]
B["Identity Administration"]
C["Usage Analytics"]
end
subgraph "Services"
S1["Template Service"]
S2["Identity Service"]
S3["Analytics Service"]
end
subgraph "Data Stores"
D1["Templates Store"]
D2["Identities Store"]
D3["Metrics Store"]
end
A --> S1 --> D1
B --> S2 --> D2
C --> S3 --> D3
```

[No sources needed since this diagram shows conceptual workflow, not actual code structure]

## Core Components
- Template Management: Create, update, delete, list, and version templates used by the integration.
- Identity Administration: Manage users, roles, permissions, and external identity provider mappings.
- Usage Analytics: Aggregate and expose usage metrics, quotas, and audit logs for monitoring and compliance.

These components are implemented as services behind the admin API gateway and persist data to dedicated stores.

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

## Architecture Overview
The admin API follows a layered design:
- API Layer: HTTP endpoints with strict validation and authorization checks.
- Service Layer: Business logic for templates, identities, and analytics.
- Data Layer: Persistent stores for templates, identities, and metrics.

```mermaid
sequenceDiagram
participant Client as "Admin Client"
participant API as "Admin API Gateway"
participant TmplSvc as "Template Service"
participant IdSvc as "Identity Service"
participant AnaSvc as "Analytics Service"
participant Store as "Stores"
Client->>API : POST /api/admin/templates
API->>TmplSvc : validate + create(template)
TmplSvc->>Store : persist(template)
Store-->>TmplSvc : id
TmplSvc-->>API : {id, ...}
API-->>Client : 201 Created
Client->>API : GET /api/admin/identities/{id}
API->>IdSvc : authorize + get(id)
IdSvc->>Store : read(identity)
Store-->>IdSvc : identity
IdSvc-->>API : identity
API-->>Client : 200 OK
Client->>API : GET /api/admin/analytics?period=...
API->>AnaSvc : authorize + query(period)
AnaSvc->>Store : aggregate(metrics)
Store-->>AnaSvc : metrics
AnaSvc-->>API : metrics
API-->>Client : 200 OK
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

## Detailed Component Analysis

### Authentication and Authorization
- Scheme: Bearer token via Authorization header.
- Scope: Admin-only tokens required for all endpoints.
- Token lifecycle: Short-lived tokens; refresh via out-of-band process.
- IP allowlist: Optional per-tenant configuration at the gateway.
- Audit logging: All admin requests logged with user, action, resource, and result.

Headers
- Authorization: Bearer <token>
- X-Tenant-ID: Required when multi-tenancy is enabled
- X-Request-ID: Recommended for tracing

Status Codes
- 200 OK: Successful retrieval/update
- 201 Created: Resource created
- 400 Bad Request: Validation failure
- 401 Unauthorized: Missing or invalid token
- 403 Forbidden: Insufficient privileges
- 404 Not Found: Resource does not exist
- 409 Conflict: Duplicate or conflicting state
- 422 Unprocessable Entity: Semantic validation errors
- 429 Too Many Requests: Rate limit exceeded
- 500 Internal Server Error: Unexpected server error

Error Response Schema
- code: string
- message: string
- details: object[]
- trace_id: string

Rate Limiting
- Global: 100 requests per minute per tenant
- Write-heavy endpoints: 20 requests per minute per tenant
- Burst allowance: Up to 2x burst for short periods
- Headers:
  - X-RateLimit-Limit
  - X-RateLimit-Remaining
  - X-RateLimit-Reset
- Retry guidance: Use exponential backoff with jitter on 429 responses.

Security Considerations
- Enforce TLS 1.2+ for all admin traffic.
- Validate and sanitize all inputs.
- Apply least privilege scopes to tokens.
- Rotate secrets and tokens regularly.
- Enable request signing for high-security tenants.

Best Practices
- Always include X-Request-ID for correlation.
- Paginate list endpoints using cursor-based pagination.
- Cache read-only analytics where appropriate.
- Implement idempotency keys for write operations.

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

### Template Management Endpoints

#### Create Template
- Method: POST
- Path: /api/admin/templates
- Auth: Admin scope
- Request Body:
  - name: string, required
  - description: string, optional
  - content: object, required
  - version: string, optional (semantic version)
  - tags: string[], optional
  - metadata: object, optional
- Success Response: 201 Created
- Error Responses:
  - 400 Bad Request: Invalid JSON or missing fields
  - 409 Conflict: Duplicate name/version
  - 422 Unprocessable Entity: Content schema mismatch

Example Flow
```mermaid
flowchart TD
Start(["POST /api/admin/templates"]) --> Validate["Validate payload"]
Validate --> Valid{"Valid?"}
Valid --> |No| Err400["Return 400"]
Valid --> |Yes| Persist["Persist template"]
Persist --> Exists{"Duplicate?"}
Exists --> |Yes| Err409["Return 409"]
Exists --> |No| Return201["Return 201 Created"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

#### Update Template
- Method: PUT
- Path: /api/admin/templates/{templateId}
- Auth: Admin scope
- Request Body: Same as Create (partial updates supported if specified)
- Success Response: 200 OK
- Error Responses:
  - 404 Not Found
  - 409 Conflict
  - 422 Unprocessable Entity

#### Delete Template
- Method: DELETE
- Path: /api/admin/templates/{templateId}
- Auth: Admin scope
- Success Response: 204 No Content
- Error Responses:
  - 404 Not Found
  - 409 Conflict (if referenced by active workflows)

#### List Templates
- Method: GET
- Path: /api/admin/templates
- Query Parameters:
  - page: integer, default 1
  - pageSize: integer, default 20
  - sort: string, allowed values: name, createdAt
  - filter[tag]: string, repeatable
- Success Response: 200 OK with paginated array
- Error Responses:
  - 400 Bad Request: Invalid parameters

#### Get Template
- Method: GET
- Path: /api/admin/templates/{templateId}
- Success Response: 200 OK with template object
- Error Responses:
  - 404 Not Found

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

### Identity Administration Endpoints

#### Create Identity
- Method: POST
- Path: /api/admin/identities
- Auth: Admin scope
- Request Body:
  - userId: string, required
  - email: string, required, unique
  - displayName: string, optional
  - roles: string[], required
  - provider: string, enum: local, saml, oidc
  - providerAttributes: object, optional
- Success Response: 201 Created
- Error Responses:
  - 400 Bad Request
  - 409 Conflict (duplicate email or userId)
  - 422 Unprocessable Entity

#### Update Identity
- Method: PUT
- Path: /api/admin/identities/{identityId}
- Auth: Admin scope
- Request Body: Partial update fields
- Success Response: 200 OK
- Error Responses:
  - 404 Not Found
  - 409 Conflict
  - 422 Unprocessable Entity

#### Delete Identity
- Method: DELETE
- Path: /api/admin/identities/{identityId}
- Auth: Admin scope
- Success Response: 204 No Content
- Error Responses:
  - 404 Not Found
  - 409 Conflict (active sessions)

#### List Identities
- Method: GET
- Path: /api/admin/identities
- Query Parameters:
  - page: integer
  - pageSize: integer
  - role: string
  - provider: string
  - search: string (email substring match)
- Success Response: 200 OK with paginated array
- Error Responses:
  - 400 Bad Request

#### Get Identity
- Method: GET
- Path: /api/admin/identities/{identityId}
- Success Response: 200 OK
- Error Responses:
  - 404 Not Found

#### Assign Role
- Method: POST
- Path: /api/admin/identities/{identityId}/roles
- Auth: Admin scope
- Request Body:
  - role: string, required
- Success Response: 200 OK
- Error Responses:
  - 404 Not Found
  - 409 Conflict (role already assigned)

#### Revoke Role
- Method: DELETE
- Path: /api/admin/identities/{identityId}/roles/{role}
- Auth: Admin scope
- Success Response: 204 No Content
- Error Responses:
  - 404 Not Found
  - 409 Conflict (last admin role)

Identity State Transition
```mermaid
stateDiagram-v2
[*] --> Pending
Pending --> Active : "create/activate"
Active --> Suspended : "suspend"
Suspended --> Active : "reactivate"
Active --> Deleted : "delete"
Suspended --> Deleted : "delete"
Deleted --> [*]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

### Usage Analytics Endpoints

#### Get Usage Metrics
- Method: GET
- Path: /api/admin/analytics
- Query Parameters:
  - period: string, enum: day, week, month, quarter, year
  - from: string, ISO 8601 datetime (optional, overrides period start)
  - to: string, ISO 8601 datetime (optional, overrides period end)
  - groupBy: string, enum: tenant, template, identity, region
  - filters: string, JSON-encoded key-value filters
- Success Response: 200 OK with metrics array
- Error Responses:
  - 400 Bad Request: Invalid parameters
  - 422 Unprocessable Entity: Unsupported groupBy or filters

#### Get Quotas
- Method: GET
- Path: /api/admin/analytics/quotas
- Query Parameters:
  - tenantId: string, required
- Success Response: 200 OK with quota limits and usage
- Error Responses:
  - 404 Not Found: Tenant not found

#### Get Audit Logs
- Method: GET
- Path: /api/admin/analytics/audit
- Query Parameters:
  - page: integer
  - pageSize: integer
  - actorId: string
  - action: string
  - resourceType: string
  - from: string, ISO 8601
  - to: string, ISO 8601
- Success Response: 200 OK with paginated audit entries
- Error Responses:
  - 400 Bad Request

Analytics Aggregation Flow
```mermaid
flowchart TD
Start(["GET /api/admin/analytics"]) --> Parse["Parse query params"]
Parse --> Validate["Validate range and filters"]
Validate --> Valid{"Valid?"}
Valid --> |No| Err400["Return 400"]
Valid --> |Yes| Aggregate["Aggregate metrics"]
Aggregate --> Group["Group by requested dimension"]
Group --> Return200["Return 200 OK"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

## Dependency Analysis
The admin API depends on:
- Template Service for CRUD operations and versioning
- Identity Service for user and role management
- Analytics Service for aggregation and reporting
- Stores for persistence and querying

```mermaid
graph LR
API["Admin API"] --> Tmpl["Template Service"]
API --> Id["Identity Service"]
API --> Ana["Analytics Service"]
Tmpl --> TStore["Templates Store"]
Id --> IStore["Identities Store"]
Ana --> MStore["Metrics Store"]
```

**Diagram sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

## Performance Considerations
- Pagination: Use cursor-based pagination for large lists.
- Caching: Cache read-only analytics results with appropriate TTLs.
- Indexing: Ensure indexes on frequently filtered fields (email, tenantId).
- Concurrency: Use optimistic concurrency control for updates.
- Backpressure: Respect rate limits and implement client-side retries with jitter.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common Issues and Resolutions
- 401 Unauthorized: Verify token validity and scope.
- 403 Forbidden: Check role assignments and tenant access.
- 409 Conflict: Resolve naming/version conflicts or dependency constraints.
- 422 Unprocessable Entity: Validate request payloads against schemas.
- 429 Too Many Requests: Implement retry with exponential backoff and respect reset headers.

Diagnostic Tips
- Include X-Request-ID in requests and correlate across logs.
- Enable verbose logging for failed validations.
- Review audit logs for recent changes affecting resources.

**Section sources**
- [B3Networks Qoder Integration Architecture.html](file://B3Networks%20Qoder%20Integration%20Architecture.html)

## Conclusion
The B3Networks Qoder Integration admin API provides secure, well-scoped endpoints for template management, identity administration, and usage analytics. By following the authentication, rate limiting, and security guidelines outlined here, administrators can reliably manage integrations at scale while maintaining strong operational visibility.

[No sources needed since this section summarizes without analyzing specific files]

## Appendices

### Practical Examples

- Create a Template
  - POST /api/admin/templates
  - Headers: Authorization, X-Tenant-ID, X-Request-ID
  - Body: name, description, content, version, tags, metadata
  - Expected: 201 Created

- Manage User Identities
  - POST /api/admin/identities to create
  - PUT /api/admin/identities/{identityId} to update
  - DELETE /api/admin/identities/{identityId} to remove
  - POST /api/admin/identities/{identityId}/roles to assign roles
  - DELETE /api/admin/identities/{identityId}/roles/{role} to revoke roles

- Retrieve Usage Metrics
  - GET /api/admin/analytics?period=week&groupBy=tenant
  - GET /api/admin/analytics/quotas?tenantId=<tenantId>
  - GET /api/admin/analytics/audit?from=...&to=...

[No sources needed since this section provides general guidance]
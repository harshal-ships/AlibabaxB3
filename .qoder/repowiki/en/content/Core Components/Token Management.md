# Token Management

<cite>
**Referenced Files in This Document**
- [manager.py](file://b3-qoder-backend/src/b3_backend/tokens/manager.py)
- [config.py](file://b3-qoder-backend/src/b3_backend/config.py)
- [base.py](file://b3-qoder-backend/src/b3_backend/secrets/base.py)
- [models.py](file://b3-qoder-backend/src/b3_backend/store/models.py)
- [test_token_manager.py](file://b3-qoder-backend/tests/unit/test_token_manager.py)
- [test_token_revoke.py](file://b3-qoder-backend/tests/unit/test_token_revoke.py)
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
This document explains the Token Management system that issues and manages Service Account Tokens (SAT) for Qoder API authentication. It covers the full token lifecycle: creation, caching, automatic refresh near expiry, secure storage of metadata only, revocation, and cache invalidation. It also documents the token resolution flow, error handling for expired or invalid tokens, and performance and security considerations for distributed environments.

## Project Structure
The token management logic is implemented as a single focused module with supporting configuration, secrets abstraction, and database models. Tests validate behavior against mocked upstream endpoints.

```mermaid
graph TB
subgraph "Token Management"
TM["TokenManager<br/>admin_sat(), identity_sat(), invalidate(), revoke()"]
Cfg["Settings<br/>sat_ttl_seconds,<br/>sat_refresh_skew_seconds,<br/>qoder_* base URLs"]
Sec["SecretsProvider<br/>get(name)"]
DB["IssuedToken model<br/>metadata only"]
end
subgraph "Upstream Qoder APIs"
OA["OpenAPI exchange<br/>serviceToken/exchange"]
FA["Forward API<br/>identities/{id}/service_account_tokens"]
FR["Forward API<br/>service_account_tokens/{auth_token_id}/revoke"]
end
TM --> Cfg
TM --> Sec
TM --> DB
TM --> OA
TM --> FA
TM --> FR
```

**Diagram sources**
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [config.py:23-30](file://b3-qoder-backend/src/b3_backend/config.py#L23-L30)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

**Section sources**
- [manager.py:1-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L179)
- [config.py:1-77](file://b3-qoder-backend/src/b3_backend/config.py#L1-L77)
- [base.py:1-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L1-L12)
- [models.py:1-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L137)

## Core Components
- TokenManager: In-process cache for one Administrator SAT and per-identity SATs. Handles issuance, caching, refresh skew, metadata persistence, invalidation, and revocation.
- Settings: Provides Qoder base URLs, TTL, refresh skew, and environment flags.
- SecretsProvider: Abstraction to retrieve the SA key securely at runtime.
- IssuedToken: Database model storing token metadata only; never the SAT string.

Key responsibilities:
- Admin SAT acquisition and caching.
- Identity SAT acquisition per identity, using the SA key directly.
- Near-expiry refresh using configured skew.
- Metadata-only persistence for auditability across restarts.
- Cache invalidation on demand and after revocation.

**Section sources**
- [manager.py:28-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L28-L179)
- [config.py:23-30](file://b3-qoder-backend/src/b3_backend/config.py#L23-L30)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

## Architecture Overview
The TokenManager coordinates with three upstream endpoints and two internal stores:
- OpenAPI serviceToken exchange for Administrator SAT.
- Forward identities endpoint for per-identity SAT.
- Forward revoke endpoint for immediate invalidation.
- In-memory cache for active tokens.
- Database for metadata only.

```mermaid
sequenceDiagram
participant Caller as "Caller"
participant TM as "TokenManager"
participant Sec as "SecretsProvider"
participant OA as "OpenAPI Exchange"
participant FA as "Forward API"
participant DB as "Database (IssuedToken)"
Caller->>TM : admin_sat()
TM->>Sec : get("QODER_SA_KEY")
Sec-->>TM : sa_key
TM->>OA : POST /api/v1/serviceToken/exchange
OA-->>TM : {access_token, expires_in}
TM->>TM : cache admin SAT
TM-->>Caller : admin SAT
Caller->>TM : identity_sat(identity_id)
TM->>Sec : get("QODER_SA_KEY")
Sec-->>TM : sa_key
TM->>FA : POST /forward/identities/{id}/service_account_tokens
FA-->>TM : {access_token, auth_token_id, expires_in}
TM->>DB : insert metadata (no SAT)
TM->>TM : cache identity SAT
TM-->>Caller : identity SAT
```

**Diagram sources**
- [manager.py:66-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L125)
- [config.py:23-30](file://b3-qoder-backend/src/b3_backend/config.py#L23-L30)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

## Detailed Component Analysis

### TokenManager
TokenManager encapsulates all token operations. It maintains:
- One cached Administrator SAT.
- A dictionary of per-identity SATs keyed by identity ID.
- An async lock to serialize issuance and refresh.
- Optional session factory to persist metadata.

Lifecycle highlights:
- Creation: Calls the appropriate Qoder endpoint with the SA key from SecretsProvider.
- Caching: Stores tokens with computed expiration time.
- Automatic refresh: Reissues when current time exceeds expires_at minus refresh skew.
- Secure storage: Only metadata (auth_token_id, timestamps) is persisted; SAT strings remain in memory.
- Invalidation: Drops cached entries so next call reissues.
- Revocation: Calls revoke endpoint, evicts matching cache entry, and marks metadata revoked.

```mermaid
classDiagram
class TokenManager {
-http
-secrets
-settings
-sessions
-_admin : _CachedToken?
-_identities : dict
-_lock : asyncio.Lock
+admin_sat() str
+identity_sat(identity_id) str
-_record_metadata(identity_id, body, expires_at) void
+invalidate(identity_id?) void
+revoke(auth_token_id, reason) void
}
class _CachedToken {
+token : str
+expires_at : datetime
+auth_token_id : str?
}
class Settings {
+qoder_openapi_base_url : str
+qoder_api_base_url : str
+sat_ttl_seconds : int
+sat_refresh_skew_seconds : int
}
class SecretsProvider {
<<protocol>>
+get(name) str
}
class IssuedToken {
+auth_token_id : str
+identity_id : str
+issued_at : datetime
+expires_at : datetime
+revoked_at : datetime?
}
TokenManager --> _CachedToken : "caches"
TokenManager --> Settings : "reads"
TokenManager --> SecretsProvider : "uses"
TokenManager --> IssuedToken : "persists metadata"
```

**Diagram sources**
- [manager.py:43-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L43-L179)
- [config.py:23-30](file://b3-qoder-backend/src/b3_backend/config.py#L23-L30)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

#### Admin SAT Resolution Flow
```mermaid
flowchart TD
Start(["admin_sat()"]) --> CheckCache["Check cached admin SAT<br/>and refresh skew"]
CheckCache --> |Valid| ReturnCached["Return cached token"]
CheckCache --> |Expired or missing| FetchSA["Fetch SA key from SecretsProvider"]
FetchSA --> Exchange["POST /api/v1/serviceToken/exchange"]
Exchange --> Status{"HTTP 200?"}
Status --> |No| RaiseError["Raise TokenError"]
Status --> |Yes| ParseExpiry["Parse expires_in or fallback TTL"]
ParseExpiry --> CacheAdmin["Cache token with expires_at"]
CacheAdmin --> ReturnNew["Return new token"]
```

**Diagram sources**
- [manager.py:66-90](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L66-L90)
- [config.py:23-30](file://b3-qoder-backend/src/b3_backend/config.py#L23-L30)

#### Identity SAT Resolution Flow
```mermaid
flowchart TD
Start(["identity_sat(identity_id)"]) --> CheckCache["Check cached identity SAT<br/>and refresh skew"]
CheckCache --> |Valid| ReturnCached["Return cached token"]
CheckCache --> |Expired or missing| FetchSA["Fetch SA key from SecretsProvider"]
FetchSA --> Issue["POST /forward/identities/{id}/service_account_tokens"]
Issue --> Status{"HTTP 200 or 201?"}
Status --> |No| RaiseError["Raise TokenError"]
Status --> |Yes| ParseExpiry["Parse expires_in or fallback TTL"]
ParseExpiry --> PersistMeta["Persist metadata only (no SAT)"]
PersistMeta --> CacheIdentity["Cache token with expires_at and auth_token_id"]
CacheIdentity --> ReturnNew["Return new token"]
```

**Diagram sources**
- [manager.py:92-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L92-L125)
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

#### Invalidate and Revoke Flows
```mermaid
flowchart TD
Start(["invalidate(identity_id?)"]) --> Scope{"identity_id provided?"}
Scope --> |No| ClearAll["Clear admin and all identity caches"]
Scope --> |Yes| ClearOne["Remove identity from cache"]
ClearAll --> End(["Done"])
ClearOne --> End
Start2(["revoke(auth_token_id, reason)"]) --> FetchSA2["Fetch SA key"]
FetchSA2 --> CallRevoke["POST /service_account_tokens/{auth_token_id}/revoke"]
CallRevoke --> Status2{"HTTP 200/201/204?"}
Status2 --> |No| RaiseError2["Raise TokenError"]
Status2 --> |Yes| Evict["Evict cache entries with matching auth_token_id"]
Evict --> MarkRevoked["Mark metadata revoked_at"]
MarkRevoked --> End2(["Done"])
```

**Diagram sources**
- [manager.py:144-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L144-L179)

### Configuration and Security
- Settings define:
  - Base URLs for OpenAPI and Forward APIs.
  - SAT TTL capped between 1 and 43200 seconds.
  - Refresh skew used to proactively refresh before expiry.
- SecretsProvider abstracts secret retrieval; the SA key name is constant within the manager.
- The manager never persists the SAT string; only metadata is stored.

**Section sources**
- [config.py:23-30](file://b3-qoder-backend/src/b3_backend/config.py#L23-L30)
- [config.py:66-71](file://b3-qoder-backend/src/b3_backend/config.py#L66-L71)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)
- [manager.py:24-25](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L24-L25)
- [manager.py:127-143](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L127-L143)

### Data Models
- IssuedToken stores:
  - auth_token_id (primary key).
  - identity_id.
  - issued_at and expires_at.
  - revoked_at for audit trail.
- The SAT string is never written to the database.

**Section sources**
- [models.py:128-137](file://b3-qoder-backend/src/b3_backend/store/models.py#L128-L137)

### Usage Patterns and Examples
- Acquire an Administrator SAT:
  - Call admin_sat(). If not cached or near expiry, it exchanges the SA key for an admin SAT and caches it.
- Acquire an Identity SAT:
  - Call identity_sat(identity_id). If not cached or near expiry, it issues a per-identity SAT using the SA key, caches it, and records metadata.
- Force refresh:
  - Call invalidate(None) to drop admin and all identity caches, or invalidate(identity_id) to drop a specific identity’s cache.
- Revoke a token:
  - Call revoke(auth_token_id, reason) to immediately invalidate the token upstream, evict matching cache entries, and mark metadata revoked.

Tests demonstrate:
- Admin SAT caching and refresh skew behavior.
- Identity SAT issuance using the SA key and metadata persistence without storing the SAT string.
- Invalidation forcing reissue.
- Revocation calling the correct endpoint, evicting cache, and marking metadata.

**Section sources**
- [test_token_manager.py:30-46](file://b3-qoder-backend/tests/unit/test_token_manager.py#L30-L46)
- [test_token_manager.py:49-63](file://b3-qoder-backend/tests/unit/test_token_manager.py#L49-L63)
- [test_token_manager.py:73-103](file://b3-qoder-backend/tests/unit/test_token_manager.py#L73-L103)
- [test_token_manager.py:105-134](file://b3-qoder-backend/tests/unit/test_token_manager.py#L105-L134)
- [test_token_revoke.py:21-49](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L21-L49)
- [test_token_revoke.py:52-67](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L52-L67)

## Dependency Analysis
TokenManager depends on:
- HTTP client for upstream calls.
- SecretsProvider for SA key retrieval.
- Settings for endpoints and timing parameters.
- Optional SQLAlchemy session factory for metadata persistence.

```mermaid
graph LR
TM["TokenManager"] --> HTTP["httpx.AsyncClient"]
TM --> SEC["SecretsProvider"]
TM --> CFG["Settings"]
TM --> DB["SQLAlchemy sessions"]
TM --> OA["OpenAPI exchange"]
TM --> FA["Forward API"]
TM --> FR["Forward revoke"]
```

**Diagram sources**
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)
- [config.py:23-30](file://b3-qoder-backend/src/b3_backend/config.py#L23-L30)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)

**Section sources**
- [manager.py:50-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L50-L179)

## Performance Considerations
- In-process caching:
  - Single admin SAT and per-identity SATs are cached to minimize network calls.
  - Refresh skew reduces race conditions near expiry by refreshing early.
- Concurrency control:
  - Async lock serializes issuance and refresh to avoid duplicate requests under concurrent access.
- Memory usage:
  - SAT strings live only in process memory; no long-term persistence of sensitive values.
  - Per-identity dictionary scales with number of identities; ensure bounded identity sets in your deployment.
- Database writes:
  - Metadata persistence occurs only on successful issuance; keep sessions optional to avoid overhead if not needed.
- Network efficiency:
  - Use configured TTL and refresh skew to balance freshness and request volume.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common errors and resolutions:
- Upstream HTTP failure during admin SAT exchange:
  - Symptom: TokenError raised with HTTP status.
  - Action: Verify SA key, endpoint URL, and network connectivity.
- Missing access_token in response:
  - Symptom: TokenError indicating malformed response.
  - Action: Inspect upstream response contract and version compatibility.
- Identity SAT issuance failure:
  - Symptom: TokenError with HTTP status for identity endpoint.
  - Action: Validate identity_id, SA key permissions, and endpoint availability.
- Revocation failure:
  - Symptom: TokenError when calling revoke.
  - Action: Confirm auth_token_id exists and upstream accepts the reason; check logs for HTTP status.
- Cache not refreshed:
  - Symptom: Stale token returned.
  - Action: Ensure refresh skew is configured; call invalidate() to force reissue.

Operational checks:
- Confirm settings:
  - sat_ttl_seconds within allowed range.
  - sat_refresh_skew_seconds set appropriately.
  - qoder_openapi_base_url and qoder_api_base_url correct.
- Secrets:
  - Ensure SecretsProvider returns the SA key for "QODER_SA_KEY".
- Metadata audit:
  - Query IssuedToken rows to verify issued_at, expires_at, and revoked_at fields.

**Section sources**
- [manager.py:28-30](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L28-L30)
- [manager.py:83-89](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L83-L89)
- [manager.py:109-125](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L109-L125)
- [manager.py:152-179](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L152-L179)
- [config.py:66-71](file://b3-qoder-backend/src/b3_backend/config.py#L66-L71)
- [test_token_manager.py:65-71](file://b3-qoder-backend/tests/unit/test_token_manager.py#L65-L71)
- [test_token_revoke.py:52-67](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L52-L67)

## Conclusion
The Token Management system provides a robust, secure, and efficient mechanism for acquiring, caching, refreshing, and revoking Qoder Service Account Tokens. It enforces strict separation between sensitive token values and auditable metadata, uses proactive refresh strategies to minimize failures, and exposes clear invalidation and revocation paths. Proper configuration of TTL and refresh skew, combined with secure secret handling, ensures reliable operation in both single-process and distributed deployments.

[No sources needed since this section summarizes without analyzing specific files]
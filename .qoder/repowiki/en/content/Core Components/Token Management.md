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

## Update Summary
**Changes Made**
- Updated concurrency model section to document per-identity locks using WeakValueDictionary
- Added new section explaining the improved locking strategy and its benefits
- Updated architecture diagrams to reflect the new locking mechanism
- Enhanced performance considerations with specific details about WeakValueDictionary behavior

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Concurrency Model](#concurrency-model)
9. [Troubleshooting Guide](#troubleshooting-guide)
10. [Conclusion](#conclusion)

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
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)
- [config.py:25-35](file://b3-qoder-backend/src/b3_backend/config.py#L25-L35)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)
- [models.py:130-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L130-L139)

**Section sources**
- [manager.py:1-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L1-L225)
- [config.py:1-123](file://b3-qoder-backend/src/b3_backend/config.py#L1-L123)
- [base.py:1-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L1-L12)
- [models.py:1-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L1-L139)

## Core Components
- TokenManager: In-process cache for one Administrator SAT and per-identity SATs. Handles issuance, caching, refresh skew, metadata persistence, invalidation, and revocation with improved per-identity concurrency control.
- Settings: Provides Qoder base URLs, TTL, refresh skew, and environment flags.
- SecretsProvider: Abstraction to retrieve the SA key securely at runtime.
- IssuedToken: Database model storing token metadata only; never the SAT string.

Key responsibilities:
- Admin SAT acquisition and caching with global serialization.
- Identity SAT acquisition per identity, using the SA key directly with per-identity isolation.
- Near-expiry refresh using configured skew.
- Metadata-only persistence for auditability across restarts.
- Cache invalidation on demand and after revocation.

**Section sources**
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)
- [config.py:25-35](file://b3-qoder-backend/src/b3_backend/config.py#L25-L35)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)
- [models.py:130-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L130-L139)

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
- [manager.py:90-166](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L90-L166)
- [config.py:25-35](file://b3-qoder-backend/src/b3_backend/config.py#L25-L35)
- [models.py:130-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L130-L139)

## Detailed Component Analysis

### TokenManager
TokenManager encapsulates all token operations. It maintains:
- One cached Administrator SAT.
- A dictionary of per-identity SATs keyed by identity ID.
- A global async lock for admin SAT serialization.
- Per-identity async locks using WeakValueDictionary for improved concurrency.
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
-_identity_locks : WeakValueDictionary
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
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)
- [config.py:25-35](file://b3-qoder-backend/src/b3_backend/config.py#L25-L35)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)
- [models.py:130-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L130-L139)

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
- [manager.py:90-123](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L90-L123)
- [config.py:25-35](file://b3-qoder-backend/src/b3_backend/config.py#L25-L35)

#### Identity SAT Resolution Flow
```mermaid
flowchart TD
Start(["identity_sat(identity_id)"]) --> GetLock["Get per-identity lock<br/>from WeakValueDictionary"]
GetLock --> CheckCache["Check cached identity SAT<br/>and refresh skew"]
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
- [manager.py:125-166](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L125-L166)
- [models.py:130-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L130-L139)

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
- [manager.py:185-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L185-L225)

### Configuration and Security
- Settings define:
  - Base URLs for OpenAPI and Forward APIs.
  - SAT TTL capped between 1 and 43200 seconds.
  - Refresh skew used to proactively refresh before expiry.
- SecretsProvider abstracts secret retrieval; the SA key name is constant within the manager.
- The manager never persists the SAT string; only metadata is stored.

**Section sources**
- [config.py:25-35](file://b3-qoder-backend/src/b3_backend/config.py#L25-L35)
- [config.py:110-117](file://b3-qoder-backend/src/b3_backend/config.py#L110-L117)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)
- [manager.py:33-34](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L33-L34)
- [manager.py:168-184](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L168-L184)

### Data Models
- IssuedToken stores:
  - auth_token_id (primary key).
  - identity_id.
  - issued_at and expires_at.
  - revoked_at for audit trail.
- The SAT string is never written to the database.

**Section sources**
- [models.py:130-139](file://b3-qoder-backend/src/b3_backend/store/models.py#L130-L139)

### Usage Patterns and Examples
- Acquire an Administrator SAT:
  - Call admin_sat(). If not cached or near expiry, it exchanges the SA key for an admin SAT and caches it.
- Acquire an Identity SAT:
  - Call identity_sat(identity_id). If not cached or near expiry, it issues a per-identity SAT using the SA key, caches it, and records metadata.
- Force refresh:
  - Call invalidate(None) to drop admin and all identity caches, or invalidate(identity_id) to drop a specific identity's cache.
- Revoke a token:
  - Call revoke(auth_token_id, reason) to immediately invalidate the token upstream, evict matching cache entries, and mark metadata revoked.

Tests demonstrate:
- Admin SAT caching and refresh skew behavior.
- Identity SAT issuance using the SA key and metadata persistence without storing the SAT string.
- Invalidation forcing reissue.
- Revocation calling the correct endpoint, evicting cache, and marking metadata.
- Per-identity concurrency isolation preventing blocking between different users' token minting operations.

**Section sources**
- [test_token_manager.py:38-56](file://b3-qoder-backend/tests/unit/test_token_manager.py#L38-L56)
- [test_token_manager.py:83-113](file://b3-qoder-backend/tests/unit/test_token_manager.py#L83-L113)
- [test_token_manager.py:115-145](file://b3-qoder-backend/tests/unit/test_token_manager.py#L115-L145)
- [test_token_manager.py:147-171](file://b3-qoder-backend/tests/unit/test_token_manager.py#L147-L171)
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
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)
- [config.py:25-35](file://b3-qoder-backend/src/b3_backend/config.py#L25-L35)
- [base.py:8-12](file://b3-qoder-backend/src/b3_backend/secrets/base.py#L8-L12)

**Section sources**
- [manager.py:59-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L59-L225)

## Performance Considerations
- In-process caching:
  - Single admin SAT and per-identity SATs are cached to minimize network calls.
  - Refresh skew reduces race conditions near expiry by refreshing early.
- Concurrency control:
  - Global async lock serializes admin SAT issuance and refresh to avoid duplicate requests.
  - **Per-identity locks using WeakValueDictionary**: Each identity has its own lock, preventing blocking between different users' token minting operations while maintaining backward compatibility.
  - Weak values ensure locks automatically evaporate when no longer referenced, preventing memory leaks.
- Memory usage:
  - SAT strings live only in process memory; no long-term persistence of sensitive values.
  - Per-identity dictionary scales with number of identities; ensure bounded identity sets in your deployment.
  - WeakValueDictionary automatically cleans up locks when callers complete their operations.
- Database writes:
  - Metadata persistence occurs only on successful issuance; keep sessions optional to avoid overhead if not needed.
- Network efficiency:
  - Use configured TTL and refresh skew to balance freshness and request volume.

## Concurrency Model

### Per-Identity Locking Strategy

**Updated** The TokenManager now implements a sophisticated per-identity locking mechanism using `WeakValueDictionary` to prevent blocking between different users' token minting operations while maintaining backward compatibility.

#### Key Implementation Details

1. **Global Admin Lock**: A single `asyncio.Lock()` protects admin SAT operations to prevent concurrent admin token issuance.

2. **Per-Identity Locks**: Each identity gets its own lock stored in a `WeakValueDictionary[str, asyncio.Lock]`:
   - Locks are created on-demand via `setdefault(identity_id, asyncio.Lock())`
   - Weak references allow automatic cleanup when no callers hold the lock
   - Different identities operate completely independently

3. **Memory Efficiency**: 
   - WeakValueDictionary ensures locks don't accumulate indefinitely
   - Locks are automatically garbage collected when all referencing tasks complete
   - No manual cleanup required for completed operations

#### Concurrency Benefits

```mermaid
flowchart TD
User1["User 1<br/>identity_1"] --> Lock1["Lock for identity_1"]
User2["User 2<br/>identity_2"] --> Lock2["Lock for identity_2"]
User3["User 3<br/>identity_3"] --> Lock3["Lock for identity_3"]
Lock1 --> Mint1["Mint token for identity_1"]
Lock2 --> Mint2["Mint token for identity_2"]
Lock3 --> Mint3["Mint token for identity_3"]
Mint1 --> Parallel["Parallel Execution"]
Mint2 --> Parallel
Mint3 --> Parallel
Parallel --> Complete["All tokens minted concurrently"]
```

**Diagram sources**
- [manager.py:73-76](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L73-L76)
- [manager.py:126-127](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L126-L127)

#### Backward Compatibility

The implementation maintains full backward compatibility:
- Existing code continues to work without modifications
- The public API remains unchanged
- Testing validates both concurrent access patterns and individual identity isolation

**Section sources**
- [manager.py:73-76](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L73-L76)
- [manager.py:126-127](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L126-L127)
- [test_token_manager.py:147-171](file://b3-qoder-backend/tests/unit/test_token_manager.py#L147-L171)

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
- Concurrent access issues:
  - Symptom: Unexpected blocking or deadlocks between different identities.
  - Action: Verify per-identity locking is working correctly; check for shared state outside the locking mechanism.

Operational checks:
- Confirm settings:
  - sat_ttl_seconds within allowed range.
  - sat_refresh_skew_seconds set appropriately.
  - qoder_openapi_base_url and qoder_api_base_url correct.
- Secrets:
  - Ensure SecretsProvider returns the SA key for "QODER_SA_KEY".
- Metadata audit:
  - Query IssuedToken rows to verify issued_at, expires_at, and revoked_at fields.
- Concurrency monitoring:
  - Monitor memory usage for WeakValueDictionary growth.
  - Track concurrent identity operations to ensure proper isolation.

**Section sources**
- [manager.py:37-39](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L37-L39)
- [manager.py:116-123](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L116-L123)
- [manager.py:150-166](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L150-L166)
- [manager.py:212-225](file://b3-qoder-backend/src/b3_backend/tokens/manager.py#L212-L225)
- [config.py:110-117](file://b3-qoder-backend/src/b3_backend/config.py#L110-L117)
- [test_token_manager.py:65-71](file://b3-qoder-backend/tests/unit/test_token_manager.py#L65-L71)
- [test_token_revoke.py:52-67](file://b3-qoder-backend/tests/unit/test_token_revoke.py#L52-L67)

## Conclusion
The Token Management system provides a robust, secure, and efficient mechanism for acquiring, caching, refreshing, and revoking Qoder Service Account Tokens. With the introduction of per-identity locking using WeakValueDictionary, the system now offers improved concurrency performance while maintaining backward compatibility. The enhanced locking strategy prevents blocking between different users' token minting operations, ensuring optimal performance in high-concurrency scenarios. The system enforces strict separation between sensitive token values and auditable metadata, uses proactive refresh strategies to minimize failures, and exposes clear invalidation and revocation paths. Proper configuration of TTL and refresh skew, combined with secure secret handling, ensures reliable operation in both single-process and distributed deployments.
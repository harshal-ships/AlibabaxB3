"""SA Key -> Administrator SAT and per-Identity SATs.

Verified contracts (architecture guide + Forward docs + official auth docs):
- Admin SAT: POST {openapi}/api/v1/serviceToken/exchange, Bearer SA Key,
  grant_type=client_credentials, audience=qoder (both REQUIRED),
  scope "qca.access forward.access", ttl_seconds <= 43200.
- Identity SAT: POST {api}/api/v1/forward/identities/{id}/service_account_tokens,
  Bearer SA Key (NOT the admin SAT), ttl_seconds; returns access_token + auth_token_id.
- SAT strings live in process memory only; `issued_tokens` persists METADATA
  (auth_token_id, issued_at, expires_at, revoked_at) so revocation survives restarts.
- §03 local dev fallback: with NO SA Key and ENVIRONMENT=local, a QODER_PAT
  (pt-...) is used directly as the bearer for admin + Forward APIs. The SA Key
  always takes precedence; PAT mode has no per-Identity isolation and cannot
  revoke (the token-issuance/revoke endpoints reject PATs with 401).
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from weakref import WeakValueDictionary

import httpx
from sqlalchemy import update
from sqlalchemy.ext.asyncio import async_sessionmaker

from b3_backend.config import Settings
from b3_backend.secrets.base import SecretNotFoundError, SecretsProvider
from b3_backend.store.models import IssuedToken

logger = logging.getLogger(__name__)

SA_KEY_SECRET = "QODER_SA_KEY"
ADMIN_SCOPE = "qca.access forward.access"


class TokenError(RuntimeError):
    """Token issuance failed (bad SA Key, upstream error, malformed response)."""


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _parse_expiry(body: dict, fallback_ttl: int) -> datetime:
    expires_in = body.get("expires_in")
    if isinstance(expires_in, (int, float)) and expires_in > 0:
        return _utcnow() + timedelta(seconds=float(expires_in))
    return _utcnow() + timedelta(seconds=fallback_ttl)


@dataclass
class _CachedToken:
    token: str
    expires_at: datetime
    auth_token_id: str | None = None


class TokenManager:
    def __init__(
        self,
        http: httpx.AsyncClient,
        secrets: SecretsProvider,
        settings: Settings,
        sessions: async_sessionmaker | None = None,
    ) -> None:
        self._http = http
        self._secrets = secrets
        self._settings = settings
        self._sessions = sessions
        self._admin: _CachedToken | None = None
        self._identities: dict[str, _CachedToken] = {}
        self._lock = asyncio.Lock()  # admin SAT only
        # Per-identity issuance locks: one user's minting never blocks another's.
        # Weak values: in-flight callers hold the lock; idle entries evaporate.
        self._identity_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
        # §03 local-only PAT fallback (Settings rejects QODER_PAT outside local).
        self._pat: str | None = (
            settings.qoder_pat.get_secret_value()
            if settings.qoder_pat is not None and settings.environment == "local"
            else None
        )
        if self._pat is not None and settings.qoder_sa_key is None:
            logger.warning(
                "QODER_PAT mode (local dev only): per-Identity SAT isolation is "
                "disabled -- every caller shares one PAT; revoke() is unavailable. "
                "Set QODER_SA_KEY for the real SAT flow."
            )

    async def admin_sat(self) -> str:
        async with self._lock:
            now = _utcnow()
            if (
                self._admin is not None
                and now < self._admin.expires_at - timedelta(seconds=self._settings.sat_refresh_skew_seconds)
            ):
                return self._admin.token
            try:
                sa_key = await self._secrets.get(SA_KEY_SECRET)
            except SecretNotFoundError:
                if self._pat is not None:
                    # §03 local dev: the PAT is itself the bearer; the exchange
                    # endpoint only accepts SA Keys, so no minting happens.
                    return self._pat
                raise
            resp = await self._http.post(
                f"{self._settings.qoder_openapi_base_url}/api/v1/serviceToken/exchange",
                headers={"Authorization": f"Bearer {sa_key}"},
                json={
                    "grant_type": "client_credentials",
                    "audience": "qoder",
                    "scope": ADMIN_SCOPE,
                    "ttl_seconds": self._settings.sat_ttl_seconds,
                },
            )
            if resp.status_code not in (200, 201):
                raise TokenError(f"admin SAT exchange failed: HTTP {resp.status_code}")
            body = resp.json()
            token = body.get("access_token")
            if not isinstance(token, str) or not token:
                raise TokenError("admin SAT exchange response missing access_token")
            self._admin = _CachedToken(token, _parse_expiry(body, self._settings.sat_ttl_seconds))
            return token

    async def identity_sat(self, identity_id: str) -> str:
        lock = self._identity_locks.setdefault(identity_id, asyncio.Lock())
        async with lock:
            now = _utcnow()
            cached = self._identities.get(identity_id)
            if (
                cached is not None
                and now < cached.expires_at - timedelta(seconds=self._settings.sat_refresh_skew_seconds)
            ):
                return cached.token
            try:
                sa_key = await self._secrets.get(SA_KEY_SECRET)
            except SecretNotFoundError:
                if self._pat is not None:
                    # local PAT mode: one shared credential, no per-Identity
                    # issuance and no issued_tokens metadata.
                    return self._pat
                raise
            ttl = self._settings.sat_ttl_seconds
            resp = await self._http.post(
                f"{self._settings.qoder_api_base_url}/api/v1/forward"
                f"/identities/{identity_id}/service_account_tokens",
                headers={"Authorization": f"Bearer {sa_key}"},
                json={"ttl_seconds": ttl},
            )
            if resp.status_code not in (200, 201):
                raise TokenError(
                    f"identity SAT issuance failed for {identity_id}: HTTP {resp.status_code}"
                )
            body = resp.json()
            token = body.get("access_token")
            if not isinstance(token, str) or not token:
                raise TokenError("identity SAT response missing access_token")
            expires_at = _parse_expiry(body, ttl)
            auth_token_id = body.get("auth_token_id")
            self._identities[identity_id] = _CachedToken(
                token,
                expires_at,
                auth_token_id if isinstance(auth_token_id, str) else None,
            )
            await self._record_metadata(identity_id, body, expires_at)
            return token

    async def _record_metadata(self, identity_id: str, body: dict, expires_at: datetime) -> None:
        """Persist token METADATA only -- never the SAT string."""
        if self._sessions is None:
            return
        auth_token_id = body.get("auth_token_id")
        if not isinstance(auth_token_id, str) or not auth_token_id:
            return
        async with self._sessions() as session, session.begin():
            session.add(
                IssuedToken(
                    auth_token_id=auth_token_id,
                    identity_id=identity_id,
                    issued_at=_utcnow(),
                    expires_at=expires_at,
                )
            )

    def invalidate(self, identity_id: str | None = None) -> None:
        """Drop cached SAT(s); next call re-issues. ForwardClient calls this on 401."""
        if identity_id is None:
            self._admin = None
            self._identities.clear()
        else:
            self._identities.pop(identity_id, None)

    async def revoke(self, auth_token_id: str, reason: str) -> None:
        """POST /service_account_tokens/{auth_token_id}/revoke, Bearer SA Key.

        Verified against architecture guide §12: revocation takes a reason and
        invalidates the Identity SAT immediately. Marks issued_tokens.revoked_at
        so the audit trail survives restarts.
        """
        try:
            sa_key = await self._secrets.get(SA_KEY_SECRET)
        except SecretNotFoundError as exc:
            raise TokenError(
                "revoke requires QODER_SA_KEY; local PAT mode cannot revoke tokens"
            ) from exc
        resp = await self._http.post(
            f"{self._settings.qoder_api_base_url}/api/v1/forward"
            f"/service_account_tokens/{auth_token_id}/revoke",
            headers={"Authorization": f"Bearer {sa_key}"},
            json={"reason": reason},
        )
        if resp.status_code not in (200, 201, 204):
            raise TokenError(f"revoke {auth_token_id} failed: HTTP {resp.status_code}")
        # In-place pops (no await between read and write): a dict REPLACEMENT
        # here could drop tokens minted for other users during the revoke call.
        for identity_id, cached in list(self._identities.items()):
            if cached.auth_token_id == auth_token_id:
                self._identities.pop(identity_id, None)
        if self._sessions is not None:
            async with self._sessions() as session, session.begin():
                await session.execute(
                    update(IssuedToken)
                    .where(IssuedToken.auth_token_id == auth_token_id)
                    .values(revoked_at=_utcnow())
                )
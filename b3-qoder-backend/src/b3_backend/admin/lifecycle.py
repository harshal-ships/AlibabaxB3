"""Identity lifecycle orchestration: Forward first, then local sync (§04, M5).

Every operation calls the Admin API BEFORE touching local state, so a remote
failure (e.g. 409 ADMIN_IDENTITY_READ_ONLY, clear during a Schedule Run) never
leaves the local store out of sync. After a successful remote change:
- disable/enable -> identities.enabled mirror (new turns 409 identity_disabled
  upstream; accepted executions complete normally);
- clear -> local sessions archived (Forward archives Configs/Sessions/Vaults
  and deletes files; the Identity itself remains);
- delete -> sessions archived + mapping tombstoned in one txn; history stays,
  and the next inbound message re-creates a NEW Forward identity.
The cached Identity SAT is always dropped: a disabled/deleted identity's SAT
is rejected upstream, and clear rotates the user's world.
"""

import logging

from b3_backend.admin.client import AdminClient
from b3_backend.store.repos import MappingRepo
from b3_backend.tokens.manager import TokenManager

logger = logging.getLogger(__name__)


class IdentityLifecycle:
    def __init__(
        self, admin: AdminClient, mapping: MappingRepo, tokens: TokenManager
    ) -> None:
        self._admin = admin
        self._mapping = mapping
        self._tokens = tokens

    async def disable(self, identity_id: str) -> dict:
        result = await self._admin.disable_identity(identity_id)
        await self._mapping.set_identity_enabled(identity_id, False)
        self._tokens.invalidate(identity_id)
        logger.info("identity %s disabled", identity_id)
        return result

    async def enable(self, identity_id: str) -> dict:
        result = await self._admin.enable_identity(identity_id)
        await self._mapping.set_identity_enabled(identity_id, True)
        self._tokens.invalidate(identity_id)
        logger.info("identity %s enabled", identity_id)
        return result

    async def clear(self, identity_id: str, *, reason: str | None = None) -> dict:
        result = await self._admin.clear_identity(identity_id, reason=reason)
        await self._mapping.archive_identity_sessions(identity_id)
        self._tokens.invalidate(identity_id)
        logger.info("identity %s cleared", identity_id)
        return result

    async def delete(self, identity_id: str) -> dict:
        result = await self._admin.delete_identity(identity_id)
        await self._mapping.soft_delete_identity(identity_id)
        self._tokens.invalidate(identity_id)
        logger.info("identity %s deleted (local mapping tombstoned)", identity_id)
        return result

    async def upsert_config(
        self,
        identity_id: str,
        template_id: str,
        identity_config: dict,
        *,
        name: str | None = None,
        metadata: dict | None = None,
    ) -> dict:
        """Identity Config overrides (§04): omitted = keep, null = restore
        inheritance. No local mirror -- Forward owns the effective config."""
        return await self._admin.upsert_identity_config(
            identity_id, template_id, identity_config, name=name, metadata=metadata
        )
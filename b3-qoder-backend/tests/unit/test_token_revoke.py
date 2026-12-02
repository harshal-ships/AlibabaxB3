"""Token revocation: verified §12 endpoint, metadata audit, cache eviction."""

import httpx
import pytest
import respx
from sqlalchemy import select

from b3_backend.store.models import IssuedToken
from b3_backend.tokens.manager import TokenError, TokenManager
from tests.unit.test_token_manager import DictSecrets

BASE = "https://api.qoder.com/api/v1/forward"
IDN_URL = f"{BASE}/identities/idn_1/service_account_tokens"
REVOKE_URL = f"{BASE}/service_account_tokens/tok_1/revoke"


def _tm(http, settings, session_maker) -> TokenManager:
    return TokenManager(http, DictSecrets({"QODER_SA_KEY": "sa-key-test"}), settings, session_maker)


async def test_revoke_marks_metadata_and_evicts_cache(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        idn = respx.post(IDN_URL).mock(
            side_effect=[
                httpx.Response(
                    200, json={"access_token": "sat-1", "auth_token_id": "tok_1"}
                ),
                httpx.Response(
                    200, json={"access_token": "sat-2", "auth_token_id": "tok_2"}
                ),
            ]
        )
        revoke = respx.post(REVOKE_URL).mock(return_value=httpx.Response(200, json={}))
        tm = _tm(http, settings, session_maker)
        assert await tm.identity_sat("idn_1") == "sat-1"
        await tm.revoke("tok_1", "user offboarding")

        request = revoke.calls[0].request
        assert request.headers["authorization"] == "Bearer sa-key-test"
        assert request.url.path.endswith("/service_account_tokens/tok_1/revoke")
        # cache evicted: next call re-issues instead of returning the dead SAT
        assert await tm.identity_sat("idn_1") == "sat-2"
        assert idn.call_count == 2

    async with session_maker() as session:
        rows = (await session.execute(select(IssuedToken))).scalars().all()
    by_id = {row.auth_token_id: row for row in rows}
    assert by_id["tok_1"].revoked_at is not None
    assert by_id["tok_2"].revoked_at is None


async def test_revoke_failure_keeps_metadata(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(IDN_URL).mock(
            return_value=httpx.Response(
                200, json={"access_token": "sat-1", "auth_token_id": "tok_1"}
            )
        )
        respx.post(REVOKE_URL).mock(return_value=httpx.Response(404))
        tm = _tm(http, settings, session_maker)
        await tm.identity_sat("idn_1")
        with pytest.raises(TokenError):
            await tm.revoke("tok_1", "mistake")

    async with session_maker() as session:
        row = (await session.execute(select(IssuedToken))).scalar_one()
    assert row.revoked_at is None
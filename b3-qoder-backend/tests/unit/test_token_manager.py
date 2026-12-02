"""TokenManager against mocked Qoder endpoints (respx unit lane)."""

import json
from datetime import timedelta

import httpx
import pytest
import respx
from sqlalchemy import select

from b3_backend.store.models import IssuedToken
from b3_backend.tokens.manager import TokenError, TokenManager, _utcnow

EXCHANGE_URL = "https://openapi.qoder.sh/api/v1/serviceToken/exchange"
IDN_URL = "https://api.qoder.com/api/v1/forward/identities/idn_1/service_account_tokens"


class DictSecrets:
    def __init__(self, values: dict[str, str]) -> None:
        self._values = values

    async def get(self, name: str) -> str:
        return self._values[name]


def _secrets() -> DictSecrets:
    return DictSecrets({"QODER_SA_KEY": "sa-key-test"})


async def test_admin_sat_exchange_and_cache(settings):
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(EXCHANGE_URL).mock(
            return_value=httpx.Response(
                200, json={"access_token": "sat-admin-1", "expires_in": 43200}
            )
        )
        tm = TokenManager(http, _secrets(), settings)
        assert await tm.admin_sat() == "sat-admin-1"
        assert await tm.admin_sat() == "sat-admin-1"
        assert route.call_count == 1
        request = route.calls[0].request
        assert request.headers["authorization"] == "Bearer sa-key-test"
        assert json.loads(request.content) == {
            "scope": "qca.access forward.access",
            "ttl_seconds": 43200,
        }


async def test_admin_sat_refreshes_near_expiry(settings):
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(EXCHANGE_URL).mock(
            side_effect=[
                httpx.Response(200, json={"access_token": "sat-1", "expires_in": 43200}),
                httpx.Response(200, json={"access_token": "sat-2", "expires_in": 43200}),
            ]
        )
        tm = TokenManager(http, _secrets(), settings)
        assert await tm.admin_sat() == "sat-1"
        assert tm._admin is not None
        tm._admin.expires_at = _utcnow() + timedelta(seconds=1)  # inside refresh skew
        assert await tm.admin_sat() == "sat-2"
        assert route.call_count == 2


async def test_admin_sat_exchange_failure(settings):
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(EXCHANGE_URL).mock(return_value=httpx.Response(401))
        tm = TokenManager(http, _secrets(), settings)
        with pytest.raises(TokenError):
            await tm.admin_sat()


async def test_identity_sat_uses_sa_key_and_records_metadata(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(IDN_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "access_token": "sat-idn-1",
                    "auth_token_id": "tok_1",
                    "expires_in": 3600,
                },
            )
        )
        tm = TokenManager(http, _secrets(), settings, session_maker)
        assert await tm.identity_sat("idn_1") == "sat-idn-1"
        assert await tm.identity_sat("idn_1") == "sat-idn-1"
        assert route.call_count == 1
        request = route.calls[0].request
        # Identity SATs are issued with the SA Key, NOT the administrator SAT
        assert request.headers["authorization"] == "Bearer sa-key-test"
        assert json.loads(request.content) == {"ttl_seconds": 43200}

    async with session_maker() as session:
        rows = (await session.execute(select(IssuedToken))).scalars().all()
    assert len(rows) == 1
    row = rows[0]
    assert row.auth_token_id == "tok_1"
    assert row.identity_id == "idn_1"
    assert row.revoked_at is None
    # metadata only: the SAT string must never be persisted
    assert "sat-idn-1" not in {row.auth_token_id, row.identity_id}


async def test_invalidate_identity_forces_reissue(settings):
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(IDN_URL).mock(
            return_value=httpx.Response(
                200, json={"access_token": "sat-idn-1", "auth_token_id": "tok_1"}
            )
        )
        tm = TokenManager(http, _secrets(), settings)
        await tm.identity_sat("idn_1")
        tm.invalidate("idn_1")
        await tm.identity_sat("idn_1")
        assert route.call_count == 2


async def test_invalidate_all_drops_admin_and_identities(settings):
    async with httpx.AsyncClient() as http, respx.mock:
        exchange = respx.post(EXCHANGE_URL).mock(
            return_value=httpx.Response(200, json={"access_token": "sat-admin-1"})
        )
        idn = respx.post(IDN_URL).mock(
            return_value=httpx.Response(200, json={"access_token": "sat-idn-1"})
        )
        tm = TokenManager(http, _secrets(), settings)
        await tm.admin_sat()
        await tm.identity_sat("idn_1")
        tm.invalidate()
        await tm.admin_sat()
        await tm.identity_sat("idn_1")
        assert exchange.call_count == 2
        assert idn.call_count == 2
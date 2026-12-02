"""TokenManager against mocked Qoder endpoints (respx unit lane)."""

import asyncio
import json
import logging
from datetime import timedelta

import httpx
import pytest
import respx
from pydantic import SecretStr
from sqlalchemy import select

from b3_backend.secrets.base import SecretNotFoundError
from b3_backend.store.models import IssuedToken
from b3_backend.tokens.manager import TokenError, TokenManager, _utcnow

EXCHANGE_URL = "https://openapi.qoder.sh/api/v1/serviceToken/exchange"
IDN_URL = "https://api.qoder.com/api/v1/forward/identities/idn_1/service_account_tokens"


class DictSecrets:
    def __init__(self, values: dict[str, str]) -> None:
        self._values = values

    async def get(self, name: str) -> str:
        # mirror EnvSecretsProvider: missing/empty -> SecretNotFoundError
        value = self._values.get(name)
        if value is None or not value.strip():
            raise SecretNotFoundError(name)
        return value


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
            "grant_type": "client_credentials",
            "audience": "qoder",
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


async def test_identity_minting_is_not_serialized_across_users(settings):
    """Per-identity locks: one user's slow mint never blocks another user."""
    idn2_done = asyncio.Event()

    async def slow_idn1(request):
        # with a single global lock this deadlocks: idn_2 cannot even start
        await asyncio.wait_for(idn2_done.wait(), timeout=2)
        return httpx.Response(200, json={"access_token": "sat-1"})

    async def idn2(request):
        idn2_done.set()
        return httpx.Response(200, json={"access_token": "sat-2"})

    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(IDN_URL).mock(side_effect=slow_idn1)
        respx.post(
            "https://api.qoder.com/api/v1/forward/identities/idn_2/service_account_tokens"
        ).mock(side_effect=idn2)
        tm = TokenManager(http, _secrets(), settings)
        async with asyncio.TaskGroup() as tg:
            t1 = tg.create_task(tm.identity_sat("idn_1"))
            t2 = tg.create_task(tm.identity_sat("idn_2"))
        assert t1.result() == "sat-1"
        assert t2.result() == "sat-2"


async def test_revoke_keeps_tokens_minted_during_the_call(settings):
    """In-place eviction: a dict replacement would drop concurrent mints."""
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(IDN_URL).mock(
            return_value=httpx.Response(
                200, json={"access_token": "sat-1", "auth_token_id": "tok_1"}
            )
        )
        idn2 = respx.post(
            "https://api.qoder.com/api/v1/forward/identities/idn_2/service_account_tokens"
        ).mock(
            return_value=httpx.Response(
                200, json={"access_token": "sat-2", "auth_token_id": "tok_2"}
            )
        )
        tm = TokenManager(http, _secrets(), settings)
        await tm.identity_sat("idn_1")

        async def revoke_with_concurrent_mint(request):
            # another user's SAT lands WHILE the revoke request is in flight
            await tm.identity_sat("idn_2")
            return httpx.Response(200, json={})

        respx.post(
            "https://api.qoder.com/api/v1/forward/service_account_tokens/tok_1/revoke"
        ).mock(side_effect=revoke_with_concurrent_mint)
        await tm.revoke("tok_1", "offboarding")
        # idn_2's freshly minted token survived; only tok_1 was evicted
        assert await tm.identity_sat("idn_2") == "sat-2"
        assert idn2.call_count == 1


def _pat_settings(settings):
    """Local dev without an SA Key: QODER_PAT is the only credential."""
    return settings.model_copy(
        update={"qoder_sa_key": None, "qoder_pat": SecretStr("pt-test-pat")}
    )


async def test_pat_mode_used_directly_without_sa_key(settings, session_maker, caplog):
    """§03: local PAT is the bearer itself -- no exchange, no issuance, no metadata."""
    async with httpx.AsyncClient() as http, respx.mock:
        # no routes registered: ANY network call fails the test
        with caplog.at_level(logging.WARNING, logger="b3_backend.tokens.manager"):
            tm = TokenManager(http, DictSecrets({}), _pat_settings(settings), session_maker)
        assert "isolation is disabled" in caplog.text
        assert await tm.admin_sat() == "pt-test-pat"
        assert await tm.identity_sat("idn_1") == "pt-test-pat"
        assert await tm.identity_sat("idn_2") == "pt-test-pat"
        tm.invalidate("idn_1")  # no-op cache drop; PAT keeps working
        assert await tm.identity_sat("idn_1") == "pt-test-pat"
    async with session_maker() as session:
        rows = (await session.execute(select(IssuedToken))).scalars().all()
    assert rows == []  # nothing was issued server-side


async def test_sa_key_takes_precedence_over_pat(settings):
    both = settings.model_copy(update={"qoder_pat": SecretStr("pt-test-pat")})
    async with httpx.AsyncClient() as http, respx.mock:
        exchange = respx.post(EXCHANGE_URL).mock(
            return_value=httpx.Response(200, json={"access_token": "sat-admin-1"})
        )
        idn = respx.post(IDN_URL).mock(
            return_value=httpx.Response(200, json={"access_token": "sat-idn-1"})
        )
        tm = TokenManager(http, _secrets(), both)
        assert await tm.admin_sat() == "sat-admin-1"
        assert await tm.identity_sat("idn_1") == "sat-idn-1"
        assert exchange.call_count == 1 and idn.call_count == 1
        # minted with the SA Key, never the PAT
        assert exchange.calls[0].request.headers["authorization"] == "Bearer sa-key-test"
        assert idn.calls[0].request.headers["authorization"] == "Bearer sa-key-test"


async def test_pat_mode_rejects_revoke_cleanly(settings):
    async with httpx.AsyncClient() as http, respx.mock:
        tm = TokenManager(http, DictSecrets({}), _pat_settings(settings))
        with pytest.raises(TokenError, match="PAT mode cannot revoke"):
            await tm.revoke("tok_1", "offboarding")
        # rejected before any network call (no routes registered)


async def test_no_sa_key_and_no_pat_still_raises(settings):
    async with httpx.AsyncClient() as http, respx.mock:
        tm = TokenManager(http, DictSecrets({}), settings.model_copy(update={"qoder_sa_key": None}))
        with pytest.raises(SecretNotFoundError):
            await tm.admin_sat()
        with pytest.raises(SecretNotFoundError):
            await tm.identity_sat("idn_1")
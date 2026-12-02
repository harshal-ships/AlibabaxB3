"""AdminClient: bootstrap, retry conventions, 409 resolution, mapping cache."""

import httpx
import respx

from b3_backend.admin.client import AdminClient, AdminError
from b3_backend.store.repos import MappingRepo
from b3_backend.tokens.manager import TokenManager
from tests.unit.test_token_manager import DictSecrets

EXCHANGE_URL = "https://openapi.qoder.sh/api/v1/serviceToken/exchange"
TEMPLATES_URL = "https://api.qoder.com/api/v1/forward/templates"
IDENTITIES_URL = "https://api.qoder.com/api/v1/forward/identities"


def _admin(http, settings, session_maker) -> AdminClient:
    tokens = TokenManager(http, DictSecrets({"QODER_SA_KEY": "sa-key-test"}), settings)
    return AdminClient(
        http,
        tokens,
        MappingRepo(session_maker),
        settings.qoder_api_base_url,
        retry_delays=(0.0, 0.0, 0.0),
    )


def _exchange_route():
    return respx.post(EXCHANGE_URL).mock(
        return_value=httpx.Response(200, json={"access_token": "sat-admin-1"})
    )


async def test_ensure_template_success(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange_route()
        route = respx.post(TEMPLATES_URL).mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1", "type": "template"})
        )
        admin = _admin(http, settings, session_maker)
        assert (
            await admin.ensure_template(name="b3-default", model="qwen-max", environment_id="env_1")
            == "tmpl_1"
        )
        request = route.calls[0].request
        assert request.headers["idempotency-key"] == "tmpl-b3-default"
        assert request.headers["authorization"] == "Bearer sat-admin-1"


async def test_retry_429_keeps_same_idempotency_key(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange_route()
        route = respx.post(TEMPLATES_URL).mock(
            side_effect=[
                httpx.Response(429),
                httpx.Response(200, json={"id": "tmpl_1"}),
            ]
        )
        admin = _admin(http, settings, session_maker)
        assert (
            await admin.ensure_template(name="t", model="m", environment_id="env_1") == "tmpl_1"
        )
        keys = {call.request.headers["idempotency-key"] for call in route.calls}
        assert keys == {"tmpl-t"}


async def test_401_refreshes_admin_sat_once(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        exchange = _exchange_route()
        route = respx.post(TEMPLATES_URL).mock(
            side_effect=[
                httpx.Response(401),
                httpx.Response(200, json={"id": "tmpl_1"}),
            ]
        )
        admin = _admin(http, settings, session_maker)
        assert (
            await admin.ensure_template(name="t", model="m", environment_id="env_1") == "tmpl_1"
        )
        assert exchange.call_count == 2  # re-exchange after invalidate()
        keys = {call.request.headers["idempotency-key"] for call in route.calls}
        assert keys == {"tmpl-t"}


async def test_ensure_template_409_resolves_existing(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange_route()
        respx.post(TEMPLATES_URL).mock(return_value=httpx.Response(409))
        respx.get(TEMPLATES_URL).mock(
            return_value=httpx.Response(
                200, json={"data": [{"id": "tmpl_existing", "name": "b3-default"}]}
            )
        )
        admin = _admin(http, settings, session_maker)
        assert (
            await admin.ensure_template(
                name="b3-default", model="m", environment_id="env_1"
            )
            == "tmpl_existing"
        )


async def test_ensure_identity_creates_and_caches_mapping(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange_route()
        route = respx.post(IDENTITIES_URL).mock(
            return_value=httpx.Response(201, json={"id": "idn_new", "external_id": "wa_123"})
        )
        admin = _admin(http, settings, session_maker)
        assert await admin.ensure_identity("wa_123") == "idn_new"
        # second call resolves from the local mapping: no further HTTP
        assert await admin.ensure_identity("wa_123") == "idn_new"
        assert route.call_count == 1
        assert route.calls[0].request.headers["idempotency-key"] == "idn-wa_123"


async def test_ensure_identity_409_resolves_existing(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange_route()
        respx.post(IDENTITIES_URL).mock(return_value=httpx.Response(409))
        respx.get(IDENTITIES_URL).mock(
            return_value=httpx.Response(
                200, json={"data": [{"id": "idn_existing", "external_id": "wa_123"}]}
            )
        )
        admin = _admin(http, settings, session_maker)
        assert await admin.ensure_identity("wa_123") == "idn_existing"
        mapping = MappingRepo(session_maker)
        assert await mapping.get_identity_id("wa_123") == "idn_existing"


async def test_ensure_identity_failure_raises(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange_route()
        respx.post(IDENTITIES_URL).mock(return_value=httpx.Response(400))
        admin = _admin(http, settings, session_maker)
        try:
            await admin.ensure_identity("wa_123")
            raise AssertionError("expected AdminError")
        except AdminError:
            pass
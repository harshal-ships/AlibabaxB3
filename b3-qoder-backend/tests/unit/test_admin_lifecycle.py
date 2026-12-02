"""§04 identity lifecycle: remote-first sync of store + token cache, admin API."""

import json

import httpx
import pytest
import respx
from fastapi import Depends, FastAPI
from sqlalchemy import select

from b3_backend.admin.client import AdminClient, AdminError
from b3_backend.admin.lifecycle import IdentityLifecycle
from b3_backend.config import get_settings
from b3_backend.http_api.admin import build_admin_router
from b3_backend.http_api.auth import require_bearer
from b3_backend.store.models import Identity, Session
from b3_backend.store.repos import DedupRepo, LedgerRepo, MappingRepo
from b3_backend.tokens.manager import TokenManager
from b3_backend.usage.reconcile import UsageReconciler
from tests.unit.test_token_manager import DictSecrets

BASE = "https://api.qoder.com/api/v1/forward"
EXCHANGE_URL = "https://openapi.qoder.sh/api/v1/serviceToken/exchange"
IDN_SAT_URL = f"{BASE}/identities/idn_1/service_account_tokens"
ADMIN_TOKEN = "test-admin-token-0123456789"


def _parts(http, settings, session_maker):
    tokens = TokenManager(
        http, DictSecrets({"QODER_SA_KEY": "sa-key-test"}), settings, session_maker
    )
    mapping = MappingRepo(session_maker)
    admin = AdminClient(http, tokens, mapping, settings.qoder_api_base_url, retry_delays=(0.0,))
    return IdentityLifecycle(admin, mapping, tokens), mapping, tokens, admin


def _exchange():
    respx.post(EXCHANGE_URL).mock(
        return_value=httpx.Response(200, json={"access_token": "sat-admin-1"})
    )


def _idn_sat_route():
    # each issuance yields a FRESH auth_token_id (issued_tokens PK)
    return respx.post(IDN_SAT_URL).mock(
        side_effect=[
            httpx.Response(
                200,
                json={"access_token": "sat-id-1", "auth_token_id": "tok_1", "expires_in": 3600},
            ),
            httpx.Response(
                200,
                json={"access_token": "sat-id-2", "auth_token_id": "tok_2", "expires_in": 3600},
            ),
        ]
    )


async def _enabled(session_maker, identity_id: str) -> bool:
    async with session_maker() as db:
        return (
            await db.execute(select(Identity.enabled).where(Identity.identity_id == identity_id))
        ).scalar_one()


async def test_disable_syncs_store_and_drops_cached_sat(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        sat_route = _idn_sat_route()
        route = respx.post(f"{BASE}/identities/idn_1/disable").mock(
            return_value=httpx.Response(200, json={"id": "idn_1", "enabled": False})
        )
        lifecycle, mapping, tokens, _ = _parts(http, settings, session_maker)
        await mapping.save_identity("wa_1", "idn_1")
        await tokens.identity_sat("idn_1")
        result = await lifecycle.disable("idn_1")
        assert result == {"id": "idn_1", "enabled": False}
        assert await _enabled(session_maker, "idn_1") is False
        assert "idempotency-key" not in route.calls[0].request.headers
        # cached SAT dropped: the next issuance goes back to Forward
        await tokens.identity_sat("idn_1")
        assert sat_route.call_count == 2


async def test_enable_mirrors_enabled_true(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        respx.post(f"{BASE}/identities/idn_1/enable").mock(
            return_value=httpx.Response(200, json={"id": "idn_1", "enabled": True})
        )
        lifecycle, mapping, _, _ = _parts(http, settings, session_maker)
        await mapping.save_identity("wa_1", "idn_1")
        await mapping.set_identity_enabled("idn_1", False)
        await lifecycle.enable("idn_1")
        assert await _enabled(session_maker, "idn_1") is True


async def test_clear_archives_sessions_but_identity_remains(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        route = respx.post(f"{BASE}/identities/idn_1/clear").mock(
            return_value=httpx.Response(
                200, json={"identity_id": "idn_1", "status": "completed"}
            )
        )
        lifecycle, mapping, _, _ = _parts(http, settings, session_maker)
        await mapping.save_identity("wa_1", "idn_1")
        await mapping.save_session("sess_1", "idn_1", "conv_1")
        result = await lifecycle.clear("idn_1", reason="pilot reset")
        assert result["status"] == "completed"
        assert json.loads(route.calls[0].request.content) == {"reason": "pilot reset"}
        assert await mapping.get_active_session("conv_1") is None
        assert await mapping.get_identity_id("wa_1") == "idn_1"  # identity survives


async def test_delete_tombstones_mapping_and_next_message_recreates(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        respx.delete(f"{BASE}/identities/idn_1").mock(
            return_value=httpx.Response(200, json={"id": "idn_1", "deleted": True})
        )
        lifecycle, mapping, _, _ = _parts(http, settings, session_maker)
        await mapping.save_identity("wa_1", "idn_1")
        await mapping.save_session("sess_1", "idn_1", "conv_1")
        await lifecycle.delete("idn_1")
        assert await mapping.get_identity_id("wa_1") is None
        assert await mapping.all_identity_ids() == []
        assert await mapping.get_active_session("conv_1") is None
        # history retained: the archived session still points at the OLD id
        async with session_maker() as db:
            row = (
                await db.execute(select(Session).where(Session.session_id == "sess_1"))
            ).scalar_one()
        assert row.archived is True and row.identity_id == "idn_1"
        # re-creation revives the row with the NEW Forward identity
        await mapping.save_identity("wa_1", "idn_new")
        assert await mapping.get_identity_id("wa_1") == "idn_new"
        assert await _enabled(session_maker, "idn_new") is True


async def test_remote_failure_leaves_local_state_untouched(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        sat_route = _idn_sat_route()
        respx.post(f"{BASE}/identities/idn_1/disable").mock(
            return_value=httpx.Response(409, json={"code": "ADMIN_IDENTITY_READ_ONLY"})
        )
        lifecycle, mapping, tokens, _ = _parts(http, settings, session_maker)
        await mapping.save_identity("wa_1", "idn_1")
        await tokens.identity_sat("idn_1")
        with pytest.raises(AdminError):
            await lifecycle.disable("idn_1")
        assert await _enabled(session_maker, "idn_1") is True
        await tokens.identity_sat("idn_1")
        assert sat_route.call_count == 1  # cache intact


async def test_upsert_config_passes_overrides_without_idempotency_key(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        route = respx.post(f"{BASE}/identities/idn_1/templates/tmpl_1/config").mock(
            return_value=httpx.Response(
                201, json={"type": "config", "identity_id": "idn_1", "template_id": "tmpl_1"}
            )
        )
        lifecycle, _, _, _ = _parts(http, settings, session_maker)
        config = {"system": {"mode": "append", "content": "Be brief."}, "model": None}
        result = await lifecycle.upsert_config(
            "idn_1", "tmpl_1", config, name="pilot", metadata={"tier": "gold"}
        )
        assert result["type"] == "config"
        request = route.calls[0].request
        assert json.loads(request.content) == {
            "identity_config": config,
            "name": "pilot",
            "metadata": {"tier": "gold"},
        }
        assert "idempotency-key" not in request.headers


@pytest.fixture
def auth_env(monkeypatch):
    monkeypatch.setenv("AGENTDUET_API_KEY", "test-api-key")
    monkeypatch.setenv("AGENTDUET_CONNECTOR_UUID", "00000000-0000-0000-0000-000000000000")
    monkeypatch.setenv("ADMIN_API_TOKEN", ADMIN_TOKEN)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _app(settings, session_maker, http, *, wired: bool = True) -> FastAPI:
    lifecycle, mapping, _, admin = _parts(http, settings, session_maker)
    reconciler = UsageReconciler(
        admin, LedgerRepo(session_maker), mapping, DedupRepo(session_maker), settings
    )
    app = FastAPI()
    app.include_router(
        build_admin_router(
            admin,
            settings,
            lifecycle=lifecycle if wired else None,
            reconciler=reconciler if wired else None,
        ),
        dependencies=[Depends(require_bearer)],
    )
    return app


async def test_admin_lifecycle_routes(auth_env, settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        _exchange()
        respx.post(f"{BASE}/identities/idn_1/disable").mock(
            return_value=httpx.Response(200, json={"id": "idn_1", "enabled": False})
        )
        respx.delete(f"{BASE}/identities/idn_1").mock(
            return_value=httpx.Response(200, json={"id": "idn_1", "deleted": True})
        )
        transport = httpx.ASGITransport(app=_app(settings, session_maker, http))
        headers = {"Authorization": f"Bearer {ADMIN_TOKEN}"}
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            resp = await api.post("/admin/identities/idn_1/disable", headers=headers)
            assert resp.status_code == 200
            assert resp.json() == {"id": "idn_1", "enabled": False}
            resp = await api.delete("/admin/identities/idn_1", headers=headers)
            assert resp.status_code == 200
            # no reconciliation has run yet -> 404, not a crash
            resp = await api.get("/admin/usage/report", headers=headers)
            assert resp.status_code == 404
            resp = await api.post("/admin/identities/idn_1/disable")
            assert resp.status_code == 401  # bearer still required


async def test_admin_lifecycle_503_when_not_wired(auth_env, settings, session_maker):
    async with httpx.AsyncClient() as http:
        transport = httpx.ASGITransport(app=_app(settings, session_maker, http, wired=False))
        headers = {"Authorization": f"Bearer {ADMIN_TOKEN}"}
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            resp = await api.post("/admin/identities/idn_1/disable", headers=headers)
            assert resp.status_code == 503
            resp = await api.get("/admin/usage/report", headers=headers)
            assert resp.status_code == 503
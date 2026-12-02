"""Bearer guard: require_bearer route dependency (constant-time compare)."""

import httpx
import pytest
from fastapi import Depends, FastAPI

from b3_backend.config import get_settings
from b3_backend.http_api.auth import require_bearer

TOKEN = "test-admin-token-0123456789"


@pytest.fixture
def auth_env(monkeypatch):
    monkeypatch.setenv("AGENTDUET_API_KEY", "test-api-key")
    monkeypatch.setenv("AGENTDUET_CONNECTOR_UUID", "00000000-0000-0000-0000-000000000000")
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _app() -> FastAPI:
    app = FastAPI()

    @app.get("/admin/ping", dependencies=[Depends(require_bearer)])
    async def ping() -> dict[str, str]:
        return {"status": "ok"}

    return app


async def _get(headers: dict[str, str] | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/admin/ping", headers=headers)


async def test_missing_token_rejected(auth_env):
    resp = await _get()
    assert resp.status_code == 401


async def test_wrong_token_rejected(auth_env):
    resp = await _get({"Authorization": "Bearer wrong-token"})
    assert resp.status_code == 401


async def test_wrong_scheme_rejected(auth_env):
    resp = await _get({"Authorization": f"Basic {TOKEN}"})
    assert resp.status_code == 401


async def test_valid_token_passes(auth_env):
    resp = await _get({"Authorization": f"Bearer {TOKEN}"})
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
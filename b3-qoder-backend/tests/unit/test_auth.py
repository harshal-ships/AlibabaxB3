"""Bearer guard: route dependency and ASGI wrapper for mounted sub-apps."""

import httpx
import pytest
from starlette.responses import PlainTextResponse
from starlette.types import Receive, Scope, Send

from b3_backend.config import get_settings
from b3_backend.http_api.auth import BearerAuthASGI

TOKEN = "test-admin-token-0123456789"


@pytest.fixture
def auth_env(monkeypatch):
    monkeypatch.setenv("AGENTDUET_API_KEY", "test-api-key")
    monkeypatch.setenv("AGENTDUET_CONNECTOR_UUID", "00000000-0000-0000-0000-000000000000")
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _ok_app(scope: Scope, receive: Receive, send: Send) -> None:
    await PlainTextResponse("ok")(scope, receive, send)


async def _get(app, headers: dict[str, str] | None = None) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/mcp", headers=headers)


async def test_missing_token_rejected(auth_env):
    resp = await _get(BearerAuthASGI(_ok_app))
    assert resp.status_code == 401


async def test_wrong_token_rejected(auth_env):
    resp = await _get(BearerAuthASGI(_ok_app), {"Authorization": "Bearer wrong-token"})
    assert resp.status_code == 401


async def test_wrong_scheme_rejected(auth_env):
    resp = await _get(BearerAuthASGI(_ok_app), {"Authorization": f"Basic {TOKEN}"})
    assert resp.status_code == 401


async def test_valid_token_passes(auth_env):
    resp = await _get(BearerAuthASGI(_ok_app), {"Authorization": f"Bearer {TOKEN}"})
    assert resp.status_code == 200
    assert resp.text == "ok"
"""§10 file upload: multipart client, resources binding, /admin/files surface."""

import json

import httpx
import pytest
import respx
from fastapi import Depends, FastAPI

from b3_backend.admin.client import AdminClient
from b3_backend.config import get_settings
from b3_backend.forward.client import ForwardClient, ForwardError
from b3_backend.http_api.admin import build_admin_router
from b3_backend.http_api.auth import require_bearer
from b3_backend.store.repos import MappingRepo
from b3_backend.tokens.manager import TokenManager
from tests.unit.test_token_manager import DictSecrets

BASE = "https://api.qoder.com/api/v1/forward"
FILES_URL = f"{BASE}/files"
SESSIONS_URL = f"{BASE}/sessions"
ADMIN_TOKEN = "test-admin-token-0123456789"


class FakeTokens:
    def __init__(self) -> None:
        self.calls = 0
        self.invalidated: list[str] = []

    async def __call__(self, identity_id: str) -> str:
        self.calls += 1
        return f"sat-{self.calls}"

    def invalidate(self, identity_id: str) -> None:
        self.invalidated.append(identity_id)


def _client(http, tokens: FakeTokens) -> ForwardClient:
    return ForwardClient(
        http,
        tokens,
        "https://api.qoder.com",
        on_auth_error=tokens.invalidate,
        retry_delays=(0.0, 0.0, 0.0),
    )


async def test_upload_file_multipart_shape():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(FILES_URL).mock(
            return_value=httpx.Response(200, json={"id": "file_1"})
        )
        client = _client(http, tokens)
        file_id = await client.upload_file(
            "idn_1",
            b"PDFDATA",
            "report.pdf",
            content_type="application/pdf",
            idempotency_key="up-1",
        )
        assert file_id == "file_1"
        request = route.calls[0].request
        assert request.headers["content-type"].startswith("multipart/form-data")
        assert b'filename="report.pdf"' in request.content
        assert b"PDFDATA" in request.content
        assert b'name="name"' in request.content  # form field binds the mount name
        assert request.headers["idempotency-key"] == "up-1"
        assert request.headers["authorization"] == "Bearer sat-1"


async def test_upload_401_refreshes_sat_once():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(FILES_URL).mock(
            side_effect=[
                httpx.Response(401),
                httpx.Response(200, json={"id": "file_1"}),
            ]
        )
        client = _client(http, tokens)
        assert await client.upload_file("idn_1", b"x", "x.bin") == "file_1"
        assert tokens.invalidated == ["idn_1"]
        keys = {call.request.headers["authorization"] for call in route.calls}
        assert keys == {"Bearer sat-1", "Bearer sat-2"}


async def test_upload_size_guard(monkeypatch):
    monkeypatch.setattr("b3_backend.forward.client.MAX_UPLOAD_BYTES", 4)
    async with httpx.AsyncClient() as http:
        client = _client(http, FakeTokens())
        with pytest.raises(ForwardError, match="500 MiB"):
            await client.upload_file("idn_1", b"12345", "big.bin")


async def test_create_session_binds_files_as_resources():
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(SESSIONS_URL).mock(
            return_value=httpx.Response(200, json={"id": "sess_1"})
        )
        client = _client(http, FakeTokens())
        await client.create_session(
            "idn_1", "tmpl_1", file_ids=["file_1", "file_2"], idempotency_key="k1"
        )
        body = json.loads(route.calls[0].request.content)
        assert body["resources"] == [
            {"type": "file", "file_id": "file_1"},
            {"type": "file", "file_id": "file_2"},
        ]


@pytest.fixture
def auth_env(monkeypatch):
    monkeypatch.setenv("AGENTDUET_API_KEY", "test-api-key")
    monkeypatch.setenv("AGENTDUET_CONNECTOR_UUID", "00000000-0000-0000-0000-000000000000")
    monkeypatch.setenv("ADMIN_API_TOKEN", ADMIN_TOKEN)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _admin_app(settings, session_maker, http, forward: ForwardClient | None) -> FastAPI:
    tokens = TokenManager(http, DictSecrets({"QODER_SA_KEY": "sa-key-test"}), settings)
    admin = AdminClient(
        http, tokens, MappingRepo(session_maker), settings.qoder_api_base_url
    )
    app = FastAPI()
    app.include_router(
        build_admin_router(admin, settings, forward),
        dependencies=[Depends(require_bearer)],
    )
    return app


async def test_admin_files_endpoint_uploads_under_identity(auth_env, settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(FILES_URL).mock(
            return_value=httpx.Response(200, json={"id": "file_9"})
        )
        app = _admin_app(settings, session_maker, http, _client(http, FakeTokens()))
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            resp = await api.post(
                "/admin/files",
                headers={"Authorization": f"Bearer {ADMIN_TOKEN}"},
                data={"identity_id": "idn_1", "name": "kb.pdf"},
                files={"file": ("upload.pdf", b"KB", "application/pdf")},
            )
        assert resp.status_code == 200
        assert resp.json() == {"file_id": "file_9"}
        content = route.calls[0].request.content
        assert b'filename="kb.pdf"' in content  # explicit name wins over filename
        assert b"KB" in content


async def test_admin_files_requires_bearer(auth_env, settings, session_maker):
    async with httpx.AsyncClient() as http:
        app = _admin_app(settings, session_maker, http, _client(http, FakeTokens()))
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            resp = await api.post(
                "/admin/files",
                data={"identity_id": "idn_1"},
                files={"file": ("a.txt", b"x", "text/plain")},
            )
        assert resp.status_code == 401


async def test_admin_files_413_over_limit(auth_env, settings, session_maker, monkeypatch):
    monkeypatch.setattr("b3_backend.http_api.admin.MAX_UPLOAD_BYTES", 4)
    async with httpx.AsyncClient() as http:
        app = _admin_app(settings, session_maker, http, _client(http, FakeTokens()))
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            resp = await api.post(
                "/admin/files",
                headers={"Authorization": f"Bearer {ADMIN_TOKEN}"},
                data={"identity_id": "idn_1"},
                files={"file": ("big.bin", b"12345", "application/octet-stream")},
            )
        assert resp.status_code == 413


async def test_admin_files_503_when_forward_not_wired(auth_env, settings, session_maker):
    async with httpx.AsyncClient() as http:
        app = _admin_app(settings, session_maker, http, None)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as api:
            resp = await api.post(
                "/admin/files",
                headers={"Authorization": f"Bearer {ADMIN_TOKEN}"},
                data={"identity_id": "idn_1"},
                files={"file": ("a.txt", b"x", "text/plain")},
            )
        assert resp.status_code == 503
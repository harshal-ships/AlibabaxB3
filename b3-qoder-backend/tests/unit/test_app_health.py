"""Composition root surface: health endpoint answers without auth."""

import httpx

from b3_backend.app import build_app


async def test_healthz():
    transport = httpx.ASGITransport(app=build_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
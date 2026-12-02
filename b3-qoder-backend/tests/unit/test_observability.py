"""Observability surface: correlation IDs, /readyz, Prometheus /metrics."""

import httpx
import structlog
from fastapi import FastAPI

from b3_backend.app import build_app
from b3_backend.obs.metrics import REGISTRY


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    )


async def test_request_id_generated_and_echoed():
    async with _client(build_app()) as client:
        resp = await client.get("/healthz")
        assert resp.status_code == 200
        assert resp.headers["x-request-id"]  # generated when absent
        resp2 = await client.get("/healthz", headers={"X-Request-ID": "req-abc-123"})
        assert resp2.headers["x-request-id"] == "req-abc-123"  # caller id echoed


async def test_request_context_bound_for_handlers_and_cleared_after():
    app = build_app()

    @app.get("/ctx")
    async def ctx() -> dict:
        return dict(structlog.contextvars.get_contextvars())

    async with _client(app) as client:
        resp = await client.get("/ctx", headers={"X-Request-ID": "req-ctx"})
        body = resp.json()
        assert body["request_id"] == "req-ctx"
        assert body["method"] == "GET"
        assert body["path"] == "/ctx"
    assert "request_id" not in structlog.contextvars.get_contextvars()


async def test_readyz_reflects_dependency_check():
    async def down() -> bool:
        return False

    async with _client(build_app()) as client:
        resp = await client.get("/readyz")  # no check wired -> ready
        assert resp.status_code == 200
        assert resp.json() == {"status": "ready"}
    async with _client(build_app(ready_check=down)) as client:
        resp = await client.get("/readyz")
        assert resp.status_code == 503
        assert resp.json() == {"status": "not_ready"}


async def test_metrics_use_route_templates_and_collapse_unmatched():
    app = build_app()

    @app.get("/items/{item_id}")
    async def item(item_id: str) -> dict:
        return {"id": item_id}

    before = REGISTRY.get_sample_value(
        "b3_http_requests_total", {"method": "GET", "path": "/items/{item_id}", "status": "200"}
    ) or 0
    unmatched_before = REGISTRY.get_sample_value(
        "b3_http_requests_total", {"method": "GET", "path": "<unmatched>", "status": "404"}
    ) or 0
    async with _client(app) as client:
        await client.get("/items/a1")
        await client.get("/items/b2")
        await client.get("/definitely-not-a-route")
        resp = await client.get("/metrics")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/plain")
    text = resp.text
    assert "b3_http_requests_total" in text
    assert "b3_http_request_duration_seconds" in text
    # two distinct URLs collapse onto ONE low-cardinality route label
    assert REGISTRY.get_sample_value(
        "b3_http_requests_total", {"method": "GET", "path": "/items/{item_id}", "status": "200"}
    ) == before + 2
    assert REGISTRY.get_sample_value(
        "b3_http_requests_total", {"method": "GET", "path": "<unmatched>", "status": "404"}
    ) == unmatched_before + 1
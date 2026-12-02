"""MCP bridge: Vault bearer scoping + Streamable HTTP E2E (M3).

Uses the REAL mcp client (streamable_http_client over httpx2.ASGITransport)
against the real server app, so auth-context propagation, tool scoping and
the mounted lifespan contract are exercised end to end. respx only mocks
the internal business API (httpx), never the MCP transport (httpx2).
"""

import json

import httpx
import httpx2
import respx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult

from b3_backend.app import build_app
from b3_backend.mcp_bridge.auth import TokenRegistry
from b3_backend.mcp_bridge.server import build_mcp_app, build_server
from b3_backend.tools.business import BusinessClient

BIZ = "https://business.internal"
CALLER = "wa-alice"
ORDER = {"order_id": "o1", "customer_id": CALLER, "status": "shipped"}
REGISTRY = TokenRegistry(
    workspace_token="tok-workspace", identity_tokens={"tok-alice": CALLER}
)


def test_registry_resolves_workspace_and_identity_scopes():
    workspace = REGISTRY.resolve("Bearer tok-workspace")
    assert workspace is not None and workspace.kind == "workspace"
    identity = REGISTRY.resolve("bearer tok-alice")  # scheme case-insensitive
    assert identity is not None and identity.kind == "identity"
    assert identity.external_id == CALLER


def test_registry_rejects_unknown_malformed_and_empty():
    assert REGISTRY.resolve("Bearer nope") is None
    assert REGISTRY.resolve("Basic tok-alice") is None
    assert REGISTRY.resolve("Bearer ") is None
    assert REGISTRY.resolve("") is None
    assert TokenRegistry().resolve("Bearer tok-alice") is None  # safe default


def _business(http) -> BusinessClient:
    return BusinessClient(http, BIZ)


async def _call(app, token: str | None, name: str, args: dict, *, url="/") -> CallToolResult:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    transport = httpx2.ASGITransport(app=app)
    # Explicit port: the SDK's localhost allowlist matches "127.0.0.1:*" only.
    async with (
        httpx2.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8080", headers=headers
        ) as hc,
        streamable_http_client(f"http://127.0.0.1:8080{url}", http_client=hc) as (read, write),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        result = await session.call_tool(name, args)
        assert isinstance(result, CallToolResult)
        return result


def _text(result: CallToolResult) -> str:
    return " ".join(block.text for block in result.content if block.type == "text")


async def test_identity_token_binds_customer_from_claims():
    async with httpx.AsyncClient() as http, respx.mock:
        biz = respx.get(f"{BIZ}/orders/o1").mock(return_value=httpx.Response(200, json=ORDER))
        server = build_server(_business(http))
        app = build_mcp_app(server, REGISTRY)
        async with server.session_manager.run():
            result = await _call(app, "tok-alice", "lookup_order", {"order_id": "o1"})
        assert not result.is_error
        assert result.structured_content == ORDER
        # customer_id came from the token's claims, not from tool arguments.
        assert biz.calls[0].request.url.params["customer_id"] == CALLER


async def test_identity_token_rejects_mismatching_customer_argument():
    async with httpx.AsyncClient() as http, respx.mock:
        biz = respx.get(f"{BIZ}/orders/o1")
        server = build_server(_business(http))
        app = build_mcp_app(server, REGISTRY)
        async with server.session_manager.run():
            result = await _call(
                app, "tok-alice", "lookup_order", {"order_id": "o1", "customer_id": "wa-bob"}
            )
        assert result.is_error
        assert "does not match" in _text(result)
        assert not biz.called


async def test_workspace_token_requires_explicit_customer():
    async with httpx.AsyncClient() as http, respx.mock:
        biz = respx.get(f"{BIZ}/orders/o1")
        server = build_server(_business(http))
        app = build_mcp_app(server, REGISTRY)
        async with server.session_manager.run():
            result = await _call(app, "tok-workspace", "lookup_order", {"order_id": "o1"})
        assert result.is_error
        assert "customer_id is required" in _text(result)
        assert not biz.called


async def test_workspace_token_with_explicit_customer_succeeds():
    async with httpx.AsyncClient() as http, respx.mock:
        biz = respx.get(f"{BIZ}/orders/o1").mock(return_value=httpx.Response(200, json=ORDER))
        server = build_server(_business(http))
        app = build_mcp_app(server, REGISTRY)
        async with server.session_manager.run():
            result = await _call(
                app, "tok-workspace", "lookup_order", {"order_id": "o1", "customer_id": CALLER}
            )
        assert not result.is_error
        assert biz.calls[0].request.url.params["customer_id"] == CALLER


async def test_search_kb_scoped_and_business_denial_surfaces_as_tool_error():
    async with httpx.AsyncClient() as http, respx.mock:
        kb = respx.post(f"{BIZ}/kb/search").mock(
            return_value=httpx.Response(200, json={"results": []})
        )
        respx.get(f"{BIZ}/orders/o2").mock(return_value=httpx.Response(403))
        server = build_server(_business(http))
        app = build_mcp_app(server, REGISTRY)
        async with server.session_manager.run():
            ok = await _call(app, "tok-alice", "search_kb", {"query": "refund"})
            denied = await _call(app, "tok-alice", "lookup_order", {"order_id": "o2"})
        assert not ok.is_error
        assert json.loads(kb.calls[0].request.content)["customer_id"] == CALLER
        assert denied.is_error
        assert "permission_denied" in _text(denied)


async def test_missing_or_unknown_bearer_gets_401():
    async with httpx.AsyncClient() as http, respx.mock:
        server = build_server(_business(http))
        app = build_mcp_app(server, REGISTRY)
        initialize = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(
            transport=transport, base_url="http://127.0.0.1:8080"
        ) as hc:
            for headers in ({}, {"Authorization": "Bearer nope"}):
                resp = await hc.post("/", json=initialize, headers=headers)
                assert resp.status_code == 401


async def test_mounted_app_serves_mcp_at_mount_path():
    """build_app runs the session manager (Mount skips sub-app lifespans)."""
    async with httpx.AsyncClient() as http, respx.mock:
        respx.get(f"{BIZ}/orders/o1").mock(return_value=httpx.Response(200, json=ORDER))
        server = build_server(_business(http))
        app = build_app(
            mcp=build_mcp_app(server, REGISTRY),
            mcp_path="/mcp",
            mcp_session_manager=server.session_manager,
        )
        async with server.session_manager.run():
            result = await _call(app, "tok-alice", "lookup_order", {"order_id": "o1"}, url="/mcp/")
        assert not result.is_error
        assert result.structured_content == ORDER
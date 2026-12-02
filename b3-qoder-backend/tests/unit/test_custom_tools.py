"""CustomToolExecutor: caller-scoped actions, outbox ordering, result posting.

Real OutboxRepo (sqlite), real BusinessClient/ForwardClient over respx, so
the §06 user.custom_tool_result shape and the caller-scoping rules are
asserted against actual request bodies, not mocks of our own code.
"""

import json

import httpx
import pytest
import respx

from b3_backend.forward.client import ForwardClient
from b3_backend.forward.events import AGENT_CUSTOM_TOOL_USE, Event
from b3_backend.store.repos import OutboxRepo
from b3_backend.tools.business import BusinessClient
from b3_backend.tools.executor import CustomToolExecutor, ToolContext

BASE = "https://api.qoder.com/api/v1/forward"
EVENTS_URL = f"{BASE}/sessions/sess_1/events"
BIZ = "https://business.internal"
CALLER = "wa-6591234567"
ORDER = {"order_id": "o1", "customer_id": CALLER, "status": "shipped"}


async def _sat(identity_id: str) -> str:
    return "sat-test"


def _event(name: str, args: dict | None = None, event_id: str = "ev1") -> Event:
    return Event(
        id=event_id,
        type=AGENT_CUSTOM_TOOL_USE,
        session_id="sess_1",
        processed_at="",
        data={"name": name, "input": args or {}},
    )


def _context(outreach=None) -> ToolContext:
    return ToolContext(
        identity_id="idn_1",
        session_id="sess_1",
        external_id=CALLER,
        conversation="conv_1",
        outreach=outreach,
    )


def _parts(session_maker, http):
    forward = ForwardClient(http, _sat, "https://api.qoder.com", retry_delays=(0.0,))
    business = BusinessClient(http, BIZ, token="biz-token")
    return OutboxRepo(session_maker), forward, business


def _result_route():
    return respx.post(EVENTS_URL).mock(
        return_value=httpx.Response(200, json={"data": [{"id": "evt_r1"}]})
    )


def _posted_result(route) -> dict:
    request = route.calls[0].request
    assert request.headers["idempotency-key"] == "toolres-ev1"
    body = json.loads(request.content)
    (event,) = body["events"]
    assert event["type"] == "user.custom_tool_result"
    assert event["custom_tool_use_id"] == "ev1"
    (block,) = event["content"]
    assert block["type"] == "text"
    return json.loads(block["text"])


async def test_lookup_order_scopes_caller_and_posts_result(session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        biz = respx.get(f"{BIZ}/orders/o1").mock(return_value=httpx.Response(200, json=ORDER))
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        executor = CustomToolExecutor(outbox, forward, business, _context())
        await executor(_event("lookup_order", {"order_id": "o1"}))
        request = biz.calls[0].request
        assert request.url.params["customer_id"] == CALLER  # caller, never an argument
        assert request.headers["authorization"] == "Bearer biz-token"
        assert _posted_result(post) == ORDER
        row = await outbox.claim("ev1", "sess_1", "lookup_order")
        assert row.status == "done" and row.result == ORDER


async def test_foreign_order_is_denied_locally(session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        respx.get(f"{BIZ}/orders/o1").mock(
            return_value=httpx.Response(200, json={**ORDER, "customer_id": "wa-other"})
        )
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        executor = CustomToolExecutor(outbox, forward, business, _context())
        await executor(_event("lookup_order", {"order_id": "o1"}))
        assert _posted_result(post)["error"] == "permission_denied"


@pytest.mark.parametrize(
    ("status", "code"), [(403, "permission_denied"), (404, "business_error")],
    ids=["server-403", "server-404"],
)
async def test_business_failures_become_error_results(session_maker, status, code):
    async with httpx.AsyncClient() as http, respx.mock:
        respx.get(f"{BIZ}/orders/o1").mock(return_value=httpx.Response(status))
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        executor = CustomToolExecutor(outbox, forward, business, _context())
        await executor(_event("lookup_order", {"order_id": "o1"}))
        assert _posted_result(post)["error"] == code


async def test_done_row_replays_post_without_reexecuting(session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        biz = respx.get(f"{BIZ}/orders/o1")
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        await outbox.claim("ev1", "sess_1", "lookup_order")
        await outbox.complete("ev1", ORDER)  # crash happened after the action
        executor = CustomToolExecutor(outbox, forward, business, _context())
        await executor(_event("lookup_order", {"order_id": "o1"}))
        assert not biz.called  # action never re-runs
        assert _posted_result(post) == ORDER


async def test_search_kb_is_permissioned_by_caller(session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        biz = respx.post(f"{BIZ}/kb/search").mock(
            return_value=httpx.Response(200, json={"results": [{"title": "SLA"}]})
        )
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        executor = CustomToolExecutor(outbox, forward, business, _context())
        await executor(_event("search_kb", {"query": "refund policy"}))
        assert json.loads(biz.calls[0].request.content) == {
            "query": "refund policy",
            "customer_id": CALLER,
        }
        assert _posted_result(post) == {"results": [{"title": "SLA"}]}


async def test_outreach_ignores_recipient_argument_and_uses_tool_key(session_maker):
    sent: list[tuple[str, str]] = []

    async def outreach(text: str, client_msg_id: str) -> None:
        sent.append((text, client_msg_id))

    async with httpx.AsyncClient() as http, respx.mock:
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        executor = CustomToolExecutor(outbox, forward, business, _context(outreach))
        # "to" must be ignored: the recipient is bound by the adapter.
        await executor(_event("send_whatsapp_message", {"text": "hi", "to": "wa-victim"}))
        assert sent == [("hi", "tool-ev1")]
        assert _posted_result(post) == {"status": "sent"}


async def test_outreach_unavailable_without_bound_session(session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        executor = CustomToolExecutor(outbox, forward, business, _context())
        await executor(_event("send_whatsapp_message", {"text": "hi"}))
        assert _posted_result(post)["error"] == "outreach_unavailable"


@pytest.mark.parametrize(
    ("name", "args", "code"),
    [
        ("no_such_tool", {}, "unknown_tool"),
        ("lookup_order", {}, "invalid_input"),
        ("search_kb", {"query": "  "}, "invalid_input"),
        ("send_whatsapp_message", {"text": ""}, "invalid_input"),
    ],
    ids=["unknown", "missing-order-id", "blank-query", "blank-text"],
)
async def test_bad_tool_calls_become_error_results(session_maker, name, args, code):
    async with httpx.AsyncClient() as http, respx.mock:
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        executor = CustomToolExecutor(outbox, forward, business, _context())
        await executor(_event(name, args))
        assert _posted_result(post)["error"] == code


async def test_transport_failure_stays_pending_for_redelivery(session_maker):
    async def outreach(text: str, client_msg_id: str) -> None:
        raise RuntimeError("agentduet link down")

    async with httpx.AsyncClient() as http, respx.mock:
        post = _result_route()
        outbox, forward, business = _parts(session_maker, http)
        executor = CustomToolExecutor(outbox, forward, business, _context(outreach))
        with pytest.raises(RuntimeError):
            await executor(_event("send_whatsapp_message", {"text": "hi"}))
        assert not post.called  # nothing posted: the turn's lease is released
        row = await outbox.claim("ev1", "sess_1", "send_whatsapp_message")
        assert row.status == "pending"  # redelivery re-executes with the same keys
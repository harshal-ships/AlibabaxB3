"""ForwardClient REST contracts against respx mocks."""

import json

import httpx
import pytest
import respx

from b3_backend.forward.client import (
    BudgetExceededError,
    ForwardClient,
    ForwardError,
    IdentityDisabledError,
    SessionBusyError,
)

BASE = "https://api.qoder.com/api/v1/forward"
SESSIONS_URL = f"{BASE}/sessions"
EVENTS_URL = f"{BASE}/sessions/s1/events"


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


async def test_create_session_body_and_id():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(SESSIONS_URL).mock(
            return_value=httpx.Response(200, json={"id": "sess_1"})
        )
        client = _client(http, tokens)
        session_id = await client.create_session(
            "idn_1", "tmpl_1", budget=500, idempotency_key="sess-wa_123-1"
        )
        assert session_id == "sess_1"
        request = route.calls[0].request
        assert json.loads(request.content) == {
            "template_id": "tmpl_1",
            "identity_id": "idn_1",
            "budget": 500,
        }
        assert request.headers["idempotency-key"] == "sess-wa_123-1"
        assert request.headers["authorization"] == "Bearer sat-1"


async def test_retry_429_same_idempotency_key():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(SESSIONS_URL).mock(
            side_effect=[httpx.Response(429), httpx.Response(200, json={"id": "sess_1"})]
        )
        client = _client(http, tokens)
        await client.create_session("idn_1", "tmpl_1", idempotency_key="k1")
        keys = {call.request.headers["idempotency-key"] for call in route.calls}
        assert keys == {"k1"}


async def test_401_invalidates_and_retries_once():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(SESSIONS_URL).mock(
            side_effect=[httpx.Response(401), httpx.Response(200, json={"id": "sess_1"})]
        )
        client = _client(http, tokens)
        await client.create_session("idn_1", "tmpl_1", idempotency_key="k1")
        assert tokens.invalidated == ["idn_1"]
        assert tokens.calls == 2
        auths = [call.request.headers["authorization"] for call in route.calls]
        assert auths == ["Bearer sat-1", "Bearer sat-2"]


async def test_submit_event_wraps_events_array():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(200, json={"data": [{"id": "evt_9"}]})
        )
        client = _client(http, tokens)
        ids = await client.submit_event(
            "idn_1",
            "s1",
            "user.message",
            {"content": [{"type": "text", "text": "hello"}]},
            idempotency_key="msg-1",
        )
        assert ids == ["evt_9"]
        body = json.loads(route.calls[0].request.content)
        assert body["events"][0]["type"] == "user.message"
        assert body["events"][0]["content"] == [{"type": "text", "text": "hello"}]


async def test_409_maps_to_session_busy():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(EVENTS_URL).mock(return_value=httpx.Response(409, json={"code": "conflict_error"}))
        client = _client(http, tokens)
        with pytest.raises(SessionBusyError):
            await client.submit_event("idn_1", "s1", "user.message", {}, idempotency_key="k")


async def test_409_identity_disabled_is_terminal():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(409, json={"error": {"code": "identity_disabled"}})
        )
        client = _client(http, tokens)
        with pytest.raises(IdentityDisabledError):
            await client.submit_event("idn_1", "s1", "user.message", {}, idempotency_key="k")


async def test_400_budget_exceeded():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(400, json={"code": "budget_exceeded"})
        )
        client = _client(http, tokens)
        with pytest.raises(BudgetExceededError):
            await client.submit_event("idn_1", "s1", "user.message", {}, idempotency_key="k")


async def test_list_events_after_id_and_parse():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.get(EVENTS_URL).mock(
            return_value=httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "evt_2", "type": "agent.message", "processed_at": "t2"},
                        {"id": "evt_3", "type": "session.status_idle", "processed_at": "t3"},
                    ]
                },
            )
        )
        client = _client(http, tokens)
        events = await client.list_events("idn_1", "s1", after_id="evt_1")
        assert [e.id for e in events] == ["evt_2", "evt_3"]
        assert events[0].session_id == "s1"
        assert route.calls[0].request.url.params["after_id"] == "evt_1"


async def test_list_events_paginates_until_has_more_is_false():
    """Busy disconnects can span >100 events: ALL pages must be gap-filled."""
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.get(EVENTS_URL).mock(
            side_effect=[
                httpx.Response(
                    200,
                    json={
                        "data": [{"id": "evt_2", "type": "agent.message"}],
                        "has_more": True,
                        "last_id": "evt_2",
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "data": [{"id": "evt_3", "type": "session.status_idle"}],
                        "has_more": False,
                    },
                ),
            ]
        )
        client = _client(http, tokens)
        events = await client.list_events("idn_1", "s1", after_id="evt_1")
        assert [e.id for e in events] == ["evt_2", "evt_3"]
        assert route.call_count == 2
        assert route.calls[0].request.url.params["limit"] == "100"
        assert route.calls[1].request.url.params["after_id"] == "evt_2"


async def test_transport_error_retries_with_same_idempotency_key():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(SESSIONS_URL).mock(
            side_effect=[
                httpx.ConnectError("connection reset"),
                httpx.Response(200, json={"id": "sess_1"}),
            ]
        )
        client = _client(http, tokens)
        await client.create_session("idn_1", "tmpl_1", idempotency_key="k1")
        assert route.call_count == 2
        keys = {call.request.headers["idempotency-key"] for call in route.calls}
        assert keys == {"k1"}


async def test_transport_error_budget_exhausted_raises_forward_error():
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(SESSIONS_URL).mock(
            side_effect=httpx.ConnectError("network down")
        )
        client = _client(http, tokens)
        with pytest.raises(ForwardError, match="transport failure"):
            await client.create_session("idn_1", "tmpl_1", idempotency_key="k1")
        assert route.call_count == 4  # initial + 3 retries, then give up


async def test_submit_event_rejects_body_over_4mb_cap():
    """§05: request bodies are capped at 4 MB; larger content goes via /files."""
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        client = _client(http, tokens)
        with pytest.raises(ForwardError, match="4 MB"):
            await client.submit_event(
                "idn_1",
                "s1",
                "user.message",
                {"content": [{"type": "text", "text": "x" * (4 * 1024 * 1024)}]},
                idempotency_key="msg-big",
            )
        assert route.call_count == 0  # rejected before any network call


async def test_stream_relaxes_only_the_read_timeout():
    # Live: the shared client's 5s default read timeout tore the stream down
    # mid-turn whenever the agent was silent for a few seconds (ReadTimeout
    # after 27s and 6s, then a lossless-but-slow reconnect).
    tokens = FakeTokens()
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.get(f"{EVENTS_URL}/stream").mock(
            return_value=httpx.Response(
                200, text="data: {}\n\n", headers={"content-type": "text/event-stream"}
            )
        )
        client = ForwardClient(
            http, tokens, "https://api.qoder.com", retry_delays=(0.0,), sse_read_timeout=120.0
        )
        async with client.stream("idn_1", "s1", last_event_id="evt_1") as source:
            assert source.response.status_code == 200
        request = route.calls.last.request
        assert request.headers["last-event-id"] == "evt_1"
        assert request.extensions["timeout"] == {
            "connect": 5.0,
            "read": 120.0,
            "write": 5.0,
            "pool": 5.0,
        }
"""requires_action -> user.tool_confirmation (always_ask), deny-by-default."""

import json

import httpx
import respx

from b3_backend.forward.client import ForwardClient
from b3_backend.forward.events import Event
from b3_backend.forward.handlers import RequiresActionHandler
from tests.unit.test_forward_client import FakeTokens

BASE = "https://api.qoder.com/api/v1/forward"
EVENTS_URL = f"{BASE}/sessions/s1/events"


def _event(event_id: str, event_type: str, **extra) -> Event:
    return Event(
        id=event_id, type=event_type, session_id="s1", processed_at="t", data={"id": event_id, "type": event_type, **extra}
    )


def _client(http) -> ForwardClient:
    return ForwardClient(http, FakeTokens(), "https://api.qoder.com", retry_delays=(0.0,))


async def test_always_ask_allow_sends_confirmation():
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(200, json={"data": [{"id": "evt_c"}]})
        )
        handler = RequiresActionHandler(
            _client(http), "idn_1", "s1", decider=lambda _e: _true()
        )
        await handler(_event("evt_t", "agent.tool_use", name="transfer"))
        await handler(
            _event(
                "evt_i",
                "session.status_idle",
                stop_reason={"type": "requires_action", "event_ids": ["evt_t"]},
            )
        )
        request = route.calls[0].request
        body = json.loads(request.content)
        assert body["events"][0] == {
            "type": "user.tool_confirmation",
            "tool_use_id": "evt_t",
            "result": "allow",
        }
        assert request.headers["idempotency-key"] == "confirm-evt_t"


async def _true() -> bool:
    return True


async def test_no_decider_denies_by_default():
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        handler = RequiresActionHandler(
            _client(http), "idn_1", "s1", deny_message="Not permitted for this user."
        )
        await handler(_event("evt_t", "agent.mcp_tool_use", name="refund"))
        await handler(
            _event(
                "evt_i",
                "session.status_idle",
                stop_reason={"type": "requires_action", "event_ids": ["evt_t"]},
            )
        )
        body = json.loads(route.calls[0].request.content)
        assert body["events"][0]["result"] == "deny"
        assert body["events"][0]["deny_message"] == "Not permitted for this user."


async def test_end_turn_idle_does_not_confirm():
    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        handler = RequiresActionHandler(_client(http), "idn_1", "s1")
        await handler(
            _event("evt_i", "session.status_idle", stop_reason={"type": "end_turn"})
        )
        assert route.call_count == 0


async def test_custom_tool_goes_to_executor_not_confirmation():
    executed: list[str] = []

    async def executor(event: Event) -> None:
        executed.append(event.id)

    async with httpx.AsyncClient() as http, respx.mock:
        route = respx.post(EVENTS_URL).mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        handler = RequiresActionHandler(
            _client(http), "idn_1", "s1", custom_executor=executor
        )
        await handler(_event("evt_c", "agent.custom_tool_use", name="lookup_order"))
        await handler(
            _event(
                "evt_i",
                "session.status_idle",
                stop_reason={"type": "requires_action", "event_ids": ["evt_c"]},
            )
        )
        assert executed == ["evt_c"]
        assert route.call_count == 0  # user.custom_tool_result is the executor's job (M3)
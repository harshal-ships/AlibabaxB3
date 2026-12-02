"""TurnService: identity/session mapping, silence-window rollover, turn E2E."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
import respx
from sqlalchemy import select, update

from b3_backend.admin.client import AdminClient
from b3_backend.forward.client import ForwardClient, ForwardError
from b3_backend.forward.turn import TurnService
from b3_backend.obs.metrics import REGISTRY
from b3_backend.store.models import Session
from b3_backend.store.repos import CursorRepo, DedupRepo, LedgerRepo, MappingRepo, OutboxRepo
from b3_backend.tools.business import BusinessClient
from b3_backend.usage.recorder import UsageRecorder

BASE = "https://api.qoder.com/api/v1/forward"


class FakeTokens:
    async def __call__(self, identity_id: str) -> str:
        return "sat-test"

    def invalidate(self, identity_id: str) -> None:
        pass

    async def admin_sat(self) -> str:
        return "admin-sat-test"


def _sse_response(*events: dict) -> httpx.Response:
    body = "".join(f"id: {e['id']}\ndata: {json.dumps(e)}\n\n" for e in events)
    return httpx.Response(
        200, headers={"content-type": "text/event-stream"}, content=body.encode()
    )


def _agent_message(event_id: str, text: str, session_id: str = "sess_1") -> dict:
    return {
        "id": event_id,
        "type": "agent.message",
        "session_id": session_id,
        "content": [{"type": "text", "text": text}],
    }


def _end_turn(event_id: str, session_id: str = "sess_1") -> dict:
    return {
        "id": event_id,
        "type": "session.status_idle",
        "session_id": session_id,
        "stop_reason": {"type": "end_turn"},
    }


def _service(
    http,
    settings,
    session_maker,
    *,
    timeout: int = 5,
    business: BusinessClient | None = None,
    outbox: OutboxRepo | None = None,
    usage: UsageRecorder | None = None,
) -> tuple[TurnService, MappingRepo]:
    tokens = FakeTokens()
    mapping = MappingRepo(session_maker)
    admin = AdminClient(http, tokens, mapping, "https://api.qoder.com", retry_delays=(0.0,))  # pyright: ignore[reportArgumentType]
    forward = ForwardClient(http, tokens, "https://api.qoder.com", retry_delays=(0.0,))  # pyright: ignore[reportArgumentType]
    settings = settings.model_copy(
        update={
            "qoder_environment_id": "env_1",
            "qoder_model": "ultimate",
            "forward_turn_timeout_seconds": timeout,
        }
    )
    service = TurnService(
        admin,
        forward,
        mapping,
        DedupRepo(session_maker),
        CursorRepo(session_maker),
        settings,
        business=business,
        outbox=outbox,
        usage=usage,
        retry_delays=(0.0, 0.0, 0.0),
    )
    return service, mapping


def _mock_turn_api(
    session_id: str = "sess_1", *events: dict
) -> tuple[respx.Route, respx.Route]:
    submit = respx.post(f"{BASE}/sessions/{session_id}/events").mock(
        return_value=httpx.Response(200, json={"data": [{"id": "evt_u"}]})
    )
    respx.get(f"{BASE}/sessions/{session_id}/events").mock(
        return_value=httpx.Response(200, json={"data": []})
    )
    stream = respx.get(f"{BASE}/sessions/{session_id}/events/stream").mock(
        return_value=_sse_response(*events)
    )
    return stream, submit


async def test_new_conversation_creates_identity_template_session_and_replies(
    settings, session_maker
):
    async with httpx.AsyncClient() as http, respx.mock:
        idn = respx.post(f"{BASE}/identities").mock(
            return_value=httpx.Response(201, json={"id": "idn_1"})
        )
        tmpl = respx.post(f"{BASE}/templates").mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1"})
        )
        sess = respx.post(f"{BASE}/sessions").mock(
            return_value=httpx.Response(201, json={"id": "sess_1"})
        )
        stream, submit = _mock_turn_api(
            "sess_1",
            _agent_message("evt_a1", "Hello!"),
            _agent_message("evt_a2", "How can I help?"),
            _end_turn("evt_i"),
        )
        service, mapping = _service(http, settings, session_maker)
        reply = await service.run_turn(
            external_id="628120000111", conversation="conv_1", text="Hi", message_id="m1"
        )

    assert reply == "Hello!\nHow can I help?"
    assert idn.call_count == 1 and tmpl.call_count == 1 and sess.call_count == 1
    assert stream.call_count >= 1
    # user.message uses content blocks + stable idempotency key
    request = submit.calls[0].request
    body = json.loads(request.content)
    assert body["events"][0] == {
        "type": "user.message",
        "content": [{"type": "text", "text": "Hi"}],
    }
    assert request.headers["idempotency-key"] == "msg-m1"
    # session creation carried template + identity
    create_body = json.loads(sess.calls[0].request.content)
    assert create_body["template_id"] == "tmpl_1"
    assert create_body["identity_id"] == "idn_1"
    # mappings persisted
    assert await mapping.get_identity_id("628120000111") == "idn_1"
    active = await mapping.get_active_session("conv_1")
    assert active is not None and active.session_id == "sess_1"


async def test_delta_frames_do_not_poison_dedup_of_final_message(settings, session_maker):
    # Regression (live WA silence): event_delta frames carry the SAME id as
    # the final agent.message. Deduping them marked the final event 'done'
    # before handling -> empty reply, no error. Transient frames must bypass
    # dedup and cursor entirely.
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(f"{BASE}/identities").mock(
            return_value=httpx.Response(201, json={"id": "idn_1"})
        )
        respx.post(f"{BASE}/templates").mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1"})
        )
        respx.post(f"{BASE}/sessions").mock(
            return_value=httpx.Response(201, json={"id": "sess_1"})
        )
        _mock_turn_api(
            "sess_1",
            {
                "id": "evt_a",
                "type": "event_start",
                "session_id": "sess_1",
                "event": {"id": "evt_a", "type": "agent.message"},
            },
            {
                "id": "evt_a",
                "type": "event_delta",
                "session_id": "sess_1",
                "event_id": "evt_a",
                "delta": {
                    "type": "content_delta",
                    "index": 0,
                    "content": {"type": "text", "text": "Hel"},
                },
            },
            _agent_message("evt_a", "Hello!"),  # final complete event, SAME id
            _end_turn("evt_i"),
        )
        service, _ = _service(http, settings, session_maker)
        reply = await service.run_turn(
            external_id="628120000111", conversation="conv_1", text="Hi", message_id="m1"
        )

    assert reply == "Hello!"  # final event was handled, not dedup-skipped
    assert await CursorRepo(session_maker).get("sess_1") == "evt_i"


async def test_active_session_is_reused_within_silence_window(settings, session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    async with httpx.AsyncClient() as http, respx.mock:
        sess = respx.post(f"{BASE}/sessions").mock(
            return_value=httpx.Response(201, json={"id": "sess_new"})
        )
        stream, _submit = _mock_turn_api(
            "sess_1", _agent_message("evt_a", "Back again"), _end_turn("evt_i")
        )
        service, _ = _service(http, settings, session_maker)
        reply = await service.run_turn(
            external_id="628120000111", conversation="conv_1", text="Again", message_id="m2"
        )

    assert reply == "Back again"
    assert sess.call_count == 0  # no new Forward session
    assert stream.call_count >= 1
    active = await mapping.get_active_session("conv_1")
    assert active is not None and active.session_id == "sess_1"


async def test_silence_window_rollover_archives_old_session(settings, session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_old", "idn_1", "conv_1")
    stale = datetime.now(UTC) - timedelta(hours=2)
    async with session_maker() as db, db.begin():
        await db.execute(
            update(Session).where(Session.session_id == "sess_old").values(last_turn_at=stale)
        )
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(f"{BASE}/templates").mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1"})
        )
        respx.post(f"{BASE}/sessions").mock(
            return_value=httpx.Response(201, json={"id": "sess_new"})
        )
        _mock_turn_api(
            "sess_new",
            _agent_message("evt_a", "Fresh start", "sess_new"),
            _end_turn("evt_i", "sess_new"),
        )
        service, _ = _service(http, settings, session_maker)
        reply = await service.run_turn(
            external_id="628120000111", conversation="conv_1", text="New topic", message_id="m3"
        )

    assert reply == "Fresh start"
    active = await mapping.get_active_session("conv_1")
    assert active is not None and active.session_id == "sess_new"
    async with session_maker() as db:
        old = (
            await db.execute(select(Session).where(Session.session_id == "sess_old"))
        ).scalar_one()
    assert old.archived is True


async def test_turn_timeout_raises_forward_error(settings, session_maker):
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(f"{BASE}/identities").mock(
            return_value=httpx.Response(201, json={"id": "idn_1"})
        )
        respx.post(f"{BASE}/templates").mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1"})
        )
        respx.post(f"{BASE}/sessions").mock(
            return_value=httpx.Response(201, json={"id": "sess_1"})
        )
        # agent.message but never idle/end_turn: the turn cannot complete
        _mock_turn_api("sess_1", _agent_message("evt_a", "partial"))
        service, _ = _service(http, settings, session_maker, timeout=0)
        with pytest.raises(ForwardError, match="timed out"):
            await service.run_turn(
                external_id="628120000111", conversation="conv_1", text="Hi", message_id="m4"
            )


async def test_custom_tool_event_executes_and_posts_result_inside_turn(settings, session_maker):
    """requires_action -> CustomToolExecutor -> user.custom_tool_result, in-turn."""
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    order = {"order_id": "o1", "customer_id": "628120000111", "status": "shipped"}
    async with httpx.AsyncClient() as http, respx.mock:
        biz = respx.get("https://business.internal/orders/o1").mock(
            return_value=httpx.Response(200, json=order)
        )
        _stream, submit = _mock_turn_api(
            "sess_1",
            {
                "id": "evt_t",
                "type": "agent.custom_tool_use",
                "session_id": "sess_1",
                "name": "lookup_order",
                "input": {"order_id": "o1"},
            },
            {
                "id": "evt_ra",
                "type": "session.status_idle",
                "session_id": "sess_1",
                "stop_reason": {"type": "requires_action", "event_ids": ["evt_t"]},
            },
            _agent_message("evt_a", "Your order shipped"),
            _end_turn("evt_i"),
        )
        service, _ = _service(
            http,
            settings,
            session_maker,
            business=BusinessClient(http, "https://business.internal"),
            outbox=OutboxRepo(session_maker),
        )
        reply = await service.run_turn(
            external_id="628120000111",
            conversation="conv_1",
            text="where is my order",
            message_id="m5",
        )

    assert reply == "Your order shipped"
    # the business call was scoped to the session's end user
    assert biz.calls[0].request.url.params["customer_id"] == "628120000111"
    tool_posts = [
        json.loads(call.request.content)["events"][0]
        for call in submit.calls
        if json.loads(call.request.content)["events"][0]["type"] == "user.custom_tool_result"
    ]
    assert len(tool_posts) == 1
    assert tool_posts[0]["custom_tool_use_id"] == "evt_t"
    assert json.loads(tool_posts[0]["content"][0]["text"]) == order


async def test_outreach_tool_sends_via_bound_callback_inside_turn(settings, session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    sent: list[tuple[str, str]] = []

    async def outreach(text: str, client_msg_id: str) -> None:
        sent.append((text, client_msg_id))

    async with httpx.AsyncClient() as http, respx.mock:
        _stream, submit = _mock_turn_api(
            "sess_1",
            {
                "id": "evt_t",
                "type": "agent.custom_tool_use",
                "session_id": "sess_1",
                "name": "send_whatsapp_message",
                "input": {"text": "Your refund is approved"},
            },
            {
                "id": "evt_ra",
                "type": "session.status_idle",
                "session_id": "sess_1",
                "stop_reason": {"type": "requires_action", "event_ids": ["evt_t"]},
            },
            _agent_message("evt_a", "Done"),
            _end_turn("evt_i"),
        )
        service, _ = _service(
            http,
            settings,
            session_maker,
            business=BusinessClient(http, "https://business.internal"),
            outbox=OutboxRepo(session_maker),
        )
        reply = await service.run_turn(
            external_id="628120000111",
            conversation="conv_1",
            text="refund please",
            message_id="m6",
            outreach=outreach,
        )

    assert reply == "Done"
    assert sent == [("Your refund is approved", "tool-evt_t")]
    tool_posts = [
        json.loads(call.request.content)["events"][0]
        for call in submit.calls
        if json.loads(call.request.content)["events"][0]["type"] == "user.custom_tool_result"
    ]
    assert json.loads(tool_posts[0]["content"][0]["text"]) == {"status": "sent"}


async def test_usage_events_recorded_and_success_metrics(settings, session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    ledger = LedgerRepo(session_maker)
    success_before = REGISTRY.get_sample_value("b3_turns_total", {"outcome": "success"}) or 0
    latency_before = REGISTRY.get_sample_value("b3_turn_duration_seconds_count") or 0
    async with httpx.AsyncClient() as http, respx.mock:
        _mock_turn_api(
            "sess_1",
            {
                "id": "evt_span",
                "type": "span.model_request_end",
                "session_id": "sess_1",
                "processed_at": "2026-12-02T03:15:00+00:00",
                "model_usage": {"credits": 0.125},
            },
            {
                "id": "evt_usage",
                "type": "session.usage",
                "session_id": "sess_1",
                "processed_at": "2026-12-02T03:15:01+00:00",
                "usage": {"total_credits": 0.13},
            },
            _agent_message("evt_a", "Done"),
            _end_turn("evt_i"),
        )
        service, _ = _service(
            http, settings, session_maker, usage=UsageRecorder(ledger)
        )
        reply = await service.run_turn(
            external_id="628120000111", conversation="conv_1", text="Hi", message_id="m7"
        )

    assert reply == "Done"
    start = datetime(2026, 12, 2, 3, 0, tzinfo=UTC)
    totals = await ledger.window_totals(start, start + timedelta(hours=1))
    assert totals == {"idn_1": Decimal("0.13")}  # 0.125 rounded half-up
    assert await ledger.session_totals_by_identity() == {"idn_1": Decimal("0.13")}
    assert REGISTRY.get_sample_value("b3_turns_total", {"outcome": "success"}) == success_before + 1
    assert REGISTRY.get_sample_value("b3_turn_duration_seconds_count") == latency_before + 1


async def test_timeout_counted_as_timeout_outcome(settings, session_maker):
    before = REGISTRY.get_sample_value("b3_turns_total", {"outcome": "timeout"}) or 0
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(f"{BASE}/identities").mock(
            return_value=httpx.Response(201, json={"id": "idn_1"})
        )
        respx.post(f"{BASE}/templates").mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1"})
        )
        respx.post(f"{BASE}/sessions").mock(
            return_value=httpx.Response(201, json={"id": "sess_1"})
        )
        _mock_turn_api("sess_1", _agent_message("evt_a", "partial"))
        service, _ = _service(http, settings, session_maker, timeout=0)
        with pytest.raises(ForwardError, match="timed out"):
            await service.run_turn(
                external_id="628120000111", conversation="conv_1", text="Hi", message_id="m8"
            )
    assert REGISTRY.get_sample_value("b3_turns_total", {"outcome": "timeout"}) == before + 1


async def test_submitted_event_id_seeds_cursor_and_last_event_id(settings, session_maker):
    """§05 step 6: data[0].id from submit seeds Last-Event-ID for the turn."""
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(f"{BASE}/identities").mock(
            return_value=httpx.Response(201, json={"id": "idn_1"})
        )
        respx.post(f"{BASE}/templates").mock(
            return_value=httpx.Response(200, json={"id": "tmpl_1"})
        )
        respx.post(f"{BASE}/sessions").mock(
            return_value=httpx.Response(201, json={"id": "sess_1"})
        )
        submit = respx.post(f"{BASE}/sessions/sess_1/events").mock(
            return_value=httpx.Response(200, json={"data": [{"id": "evt_u"}]})
        )
        history = respx.get(f"{BASE}/sessions/sess_1/events").mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        stream = respx.get(f"{BASE}/sessions/sess_1/events/stream").mock(
            return_value=_sse_response(
                _agent_message("evt_a", "Hello!"), _end_turn("evt_i")
            )
        )
        service, _ = _service(http, settings, session_maker)
        reply = await service.run_turn(
            external_id="628120000111", conversation="conv_1", text="Hi", message_id="m9"
        )

    assert reply == "Hello!"
    assert submit.call_count == 1
    # gap-fill + stream both start AFTER our own user.message (evt_u),
    # never replaying it back into the turn
    assert history.calls[0].request.url.params["after_id"] == "evt_u"
    assert stream.calls[0].request.headers["last-event-id"] == "evt_u"
    # the durable cursor advanced monotonically to the terminal event
    assert await CursorRepo(session_maker).get("sess_1") == "evt_i"


class _OpenEndedStream(httpx.AsyncByteStream):
    """Live SSE connection: frames arrive, then the socket stays open (no EOF)."""

    def __init__(self, body: bytes) -> None:
        self._body = body

    async def __aiter__(self):
        yield self._body
        await asyncio.Event().wait()  # never completes, like a real stream


async def test_end_turn_stops_consumer_promptly_on_open_stream(settings, session_maker):
    """P0: no 5-second stall waiting for a frame that will never come.

    consumer.stop() fires INSIDE the handler on end_turn, so the turn unwinds
    right after the cursor advance instead of blocking on the open socket.
    """
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    events = [_agent_message("evt_a", "Done"), _end_turn("evt_i")]
    body = "".join(f"id: {e['id']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()
    async with httpx.AsyncClient() as http, respx.mock:
        respx.post(f"{BASE}/sessions/sess_1/events").mock(
            return_value=httpx.Response(200, json={"data": [{"id": "evt_u"}]})
        )
        respx.get(f"{BASE}/sessions/sess_1/events").mock(
            return_value=httpx.Response(200, json={"data": []})
        )
        respx.get(f"{BASE}/sessions/sess_1/events/stream").mock(
            return_value=httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                stream=_OpenEndedStream(body),
            )
        )
        service, _ = _service(http, settings, session_maker)
        # without the in-handler stop this takes the full 5s force-cancel wait
        reply = await asyncio.wait_for(
            service.run_turn(
                external_id="628120000111",
                conversation="conv_1",
                text="Hi",
                message_id="m10",
            ),
            timeout=2,
        )

    assert reply == "Done"
    assert await CursorRepo(session_maker).get("sess_1") == "evt_i"
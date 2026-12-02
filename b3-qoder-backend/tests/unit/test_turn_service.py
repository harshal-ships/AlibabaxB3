"""TurnService: identity/session mapping, silence-window rollover, turn E2E."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import respx
from sqlalchemy import select, update

from b3_backend.admin.client import AdminClient
from b3_backend.forward.client import ForwardClient, ForwardError
from b3_backend.forward.turn import TurnService
from b3_backend.store.models import Session
from b3_backend.store.repos import CursorRepo, DedupRepo, MappingRepo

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


def _service(http, settings, session_maker, *, timeout: int = 5) -> tuple[TurnService, MappingRepo]:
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
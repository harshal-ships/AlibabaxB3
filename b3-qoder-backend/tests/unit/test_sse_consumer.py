"""SseConsumer: ordering invariant, premature EOF recovery, 401 SAT refresh."""

import asyncio
import contextlib
import json

import httpx
import respx
from sqlalchemy import select

from b3_backend.forward.client import ForwardClient
from b3_backend.forward.events import Event
from b3_backend.forward.sse import SseConsumer
from b3_backend.store.models import Dedup
from b3_backend.store.repos import CursorRepo, DedupRepo
from b3_backend.tokens.manager import TokenManager
from tests.unit.test_forward_client import FakeTokens
from tests.unit.test_token_manager import DictSecrets

BASE = "https://api.qoder.com/api/v1/forward"
STREAM_URL = f"{BASE}/sessions/s1/events/stream"
EVENTS_URL = f"{BASE}/sessions/s1/events"
IDN_TOKEN_URL = f"{BASE}/identities/idn_1/service_account_tokens"


def _event(event_id: str, event_type: str = "agent.message", **extra) -> dict:
    return {"id": event_id, "type": event_type, "session_id": "s1", **extra}


def _sse_response(*events: dict) -> httpx.Response:
    body = "".join(f"id: {e['id']}\ndata: {json.dumps(e)}\n\n" for e in events)
    return httpx.Response(
        200, headers={"content-type": "text/event-stream"}, content=body.encode()
    )


def _consumer(http, tokens, session_maker) -> SseConsumer:
    client = ForwardClient(
        http,
        tokens,
        "https://api.qoder.com",
        on_auth_error=tokens.invalidate,
        retry_delays=(0.0, 0.0, 0.0),
    )
    return SseConsumer(
        client,
        DedupRepo(session_maker),
        CursorRepo(session_maker),
        retry_delays=(0.0, 0.0, 0.0),
    )


async def _run_until(consumer: SseConsumer, handler, done: asyncio.Event) -> None:
    task = asyncio.create_task(consumer.run("idn_1", "s1", handler))
    try:
        await asyncio.wait_for(done.wait(), timeout=5)
    finally:
        # Graceful stop: hard cancellation mid-transaction would poison the
        # shared aiosqlite connection; stop() finishes the in-flight event.
        consumer.stop()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(task, timeout=5)
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


async def test_processes_events_in_order_and_persists_state(session_maker):
    tokens = FakeTokens()
    seen: list[Event] = []
    done = asyncio.Event()

    async def handler(event: Event) -> None:
        seen.append(event)
        if len(seen) == 2:
            done.set()

    async with httpx.AsyncClient() as http, respx.mock:
        respx.get(STREAM_URL).mock(
            return_value=_sse_response(_event("evt_1"), _event("evt_2"))
        )
        respx.get(EVENTS_URL).mock(return_value=httpx.Response(200, json={"data": []}))
        consumer = _consumer(http, tokens, session_maker)
        await _run_until(consumer, handler, done)

    assert [e.id for e in seen] == ["evt_1", "evt_2"]
    assert await CursorRepo(session_maker).get("s1") == "evt_2"
    async with session_maker() as session:
        rows = (await session.execute(select(Dedup))).scalars().all()
    assert {row.key: row.status for row in rows} == {"evt_1": "done", "evt_2": "done"}


async def test_premature_clean_eof_reconnects_with_last_event_id(session_maker):
    tokens = FakeTokens()
    seen: list[Event] = []
    done = asyncio.Event()

    async def handler(event: Event) -> None:
        seen.append(event)
        if len(seen) == 2:
            done.set()

    async with httpx.AsyncClient() as http, respx.mock:
        stream = respx.get(STREAM_URL).mock(
            side_effect=[
                _sse_response(_event("evt_1")),  # clean EOF mid-turn
                _sse_response(_event("evt_2")),
            ]
        )
        respx.get(EVENTS_URL).mock(return_value=httpx.Response(200, json={"data": []}))
        consumer = _consumer(http, tokens, session_maker)
        await _run_until(consumer, handler, done)

    assert [e.id for e in seen] == ["evt_1", "evt_2"]
    assert stream.call_count >= 2
    assert stream.calls[1].request.headers["last-event-id"] == "evt_1"


async def test_401_refreshes_identity_sat_inside_reconnect(settings, session_maker):
    seen: list[Event] = []
    done = asyncio.Event()

    async def handler(event: Event) -> None:
        seen.append(event)
        done.set()

    async with httpx.AsyncClient() as http, respx.mock:
        idn = respx.post(IDN_TOKEN_URL).mock(
            side_effect=[
                httpx.Response(200, json={"access_token": "sat-1", "auth_token_id": "tok_1"}),
                httpx.Response(200, json={"access_token": "sat-2", "auth_token_id": "tok_2"}),
            ]
        )
        tokens = TokenManager(http, DictSecrets({"QODER_SA_KEY": "sa-key-test"}), settings)
        client = ForwardClient(
            http,
            tokens.identity_sat,
            "https://api.qoder.com",
            on_auth_error=tokens.invalidate,
            retry_delays=(0.0, 0.0, 0.0),
        )
        stream = respx.get(STREAM_URL).mock(
            side_effect=[httpx.Response(401), _sse_response(_event("evt_1"))]
        )
        respx.get(EVENTS_URL).mock(return_value=httpx.Response(200, json={"data": []}))
        consumer = SseConsumer(
            client,
            DedupRepo(session_maker),
            CursorRepo(session_maker),
            retry_delays=(0.0, 0.0, 0.0),
        )
        await _run_until(consumer, handler, done)

    assert [e.id for e in seen] == ["evt_1"]
    assert idn.call_count == 2  # SAT re-issued after the 401
    assert stream.calls[0].request.headers["authorization"] == "Bearer sat-1"
    assert stream.calls[1].request.headers["authorization"] == "Bearer sat-2"


async def test_done_events_are_skipped_on_replay(session_maker):
    dedup = DedupRepo(session_maker)
    await dedup.claim("sse_event", "evt_1")
    await dedup.mark_done("sse_event", "evt_1")

    tokens = FakeTokens()
    seen: list[Event] = []
    done = asyncio.Event()

    async def handler(event: Event) -> None:
        seen.append(event)
        done.set()

    async with httpx.AsyncClient() as http, respx.mock:
        respx.get(STREAM_URL).mock(
            return_value=_sse_response(_event("evt_1"), _event("evt_2"))
        )
        respx.get(EVENTS_URL).mock(return_value=httpx.Response(200, json={"data": []}))
        consumer = _consumer(http, tokens, session_maker)
        await _run_until(consumer, handler, done)

    assert [e.id for e in seen] == ["evt_2"]


async def test_handler_failure_releases_lease_and_retries(session_maker):
    tokens = FakeTokens()
    attempts: list[str] = []
    done = asyncio.Event()

    async def handler(event: Event) -> None:
        attempts.append(event.id)
        if len(attempts) == 1:
            raise RuntimeError("transient handler failure")
        done.set()

    async with httpx.AsyncClient() as http, respx.mock:
        respx.get(STREAM_URL).mock(
            side_effect=[_sse_response(_event("evt_1")), _sse_response(_event("evt_1"))]
        )
        respx.get(EVENTS_URL).mock(return_value=httpx.Response(200, json={"data": []}))
        consumer = _consumer(http, tokens, session_maker)
        await _run_until(consumer, handler, done)

    assert attempts == ["evt_1", "evt_1"]
    assert await CursorRepo(session_maker).get("s1") == "evt_1"
    async with session_maker() as session:
        row = (
            await session.execute(select(Dedup).where(Dedup.key == "evt_1"))
        ).scalar_one()
    assert row.status == "done"
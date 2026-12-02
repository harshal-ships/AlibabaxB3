"""TELCO adapter: call dispatch, claim promptness, dedup, scope filter.

Uses a REAL IncomingCallNotification so a beta SDK change fails loudly.
The relay itself is covered end to end in test_call_relay.py; here a
FakeVoice stands in for VoiceCallService.
"""

import asyncio
from contextlib import asynccontextmanager
from typing import Any

from agentduet import Address, IncomingCallNotification, Network

from b3_backend.store.repos import DedupRepo
from b3_backend.telecom.adapter import TelecomAdapter

SUBSCRIBER = "6599990000"
CALLER = "6581234567"


def _noti(
    call_id: str = "c1",
    *,
    session_id: str | None = "sess_telco_1",
    network: Network = Network.TELCO,
) -> IncomingCallNotification:
    return IncomingCallNotification(
        call_id=call_id,
        subscriber_id=SUBSCRIBER,
        from_address=Address(network=network, value=CALLER),
        to_address=Address(network=network, value=SUBSCRIBER),
        created_at=1700000000,
        session_id=session_id,
    )


class FakeCall:
    id = "call_1"


class FakeVoice:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.calls: list[tuple[Any, str]] = []
        self.error = error
        self.probe: Any = None
        self.probe_results: list[bool] = []

    async def run_call(self, call, *, external_id: str) -> None:
        self.calls.append((call, external_id))
        if self.probe is not None:
            self.probe_results.append(self.probe())
        if self.error is not None:
            raise self.error


class FakeSession:
    def __init__(self) -> None:
        self.call = FakeCall()
        self.claimed: list[IncomingCallNotification] = []
        self.alive = 0

    async def process_call(self, noti):
        self.claimed.append(noti)
        return self.call

    @asynccontextmanager
    async def _keep_alive(self):
        self.alive += 1
        try:
            yield self
        finally:
            self.alive -= 1

    def keep_alive(self, interval: float = 20.0):
        return self._keep_alive()


class FakeSm:
    def __init__(self, session: FakeSession) -> None:
        self.handler: Any = None
        self.session = session
        self.opened: list[tuple[str, str, Address | None]] = []

    def on_incoming_call(self, handler):
        self.handler = handler
        return handler

    async def open_session(self, session_id, subscriber_id, *, participant=None):
        self.opened.append((session_id, subscriber_id, participant))
        return self.session


def _adapter(settings, session_maker, voice):
    adapter = TelecomAdapter(
        settings,
        dedup=DedupRepo(session_maker),
        voice=voice,  # pyright: ignore[reportArgumentType]
    )
    session = FakeSession()
    return adapter, FakeSm(session), session


async def test_telco_call_claimed_and_relayed_with_caller_identity(settings, session_maker):
    voice = FakeVoice()
    adapter, sm, session = _adapter(settings, session_maker, voice)
    noti = _noti("c1")
    voice.probe = lambda: session.alive == 1
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(noti)

    assert sm.opened == [("sess_telco_1", SUBSCRIBER, noti.from_address)]
    assert session.claimed == [noti]  # process_call claims promptly
    assert voice.calls == [(session.call, CALLER)]  # caller-scoped identity
    assert voice.probe_results == [True]  # relay ran inside keep_alive
    assert session.alive == 0
    # done-marked: a redelivery is skipped, and the lease is not re-claimable
    async with asyncio.TaskGroup() as tg2:
        adapter.register_handlers(sm, tg2)  # pyright: ignore[reportArgumentType]
        await sm.handler(noti)
    assert len(voice.calls) == 1
    assert await DedupRepo(session_maker).claim("telco_call", "c1") is False


async def test_non_telco_call_is_ignored(settings, session_maker):
    voice = FakeVoice()
    adapter, sm, _ = _adapter(settings, session_maker, voice)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_noti("c1", network=Network.DDUET))
    assert voice.calls == []
    assert sm.opened == []
    assert await DedupRepo(session_maker).claim("telco_call", "c1") is True  # never claimed


async def test_anonymous_call_gets_fresh_session_id(settings, session_maker):
    adapter, sm, _ = _adapter(settings, session_maker, FakeVoice())
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_noti("c1", session_id=None))
    opened_id, subscriber, participant = sm.opened[0]
    assert opened_id  # new_session_id() minted, not None
    assert subscriber == SUBSCRIBER
    assert participant is not None and participant.value == CALLER


async def test_relay_failure_releases_lease_for_redelivery(settings, session_maker):
    """P0: a failed call is contained; nothing escapes into the shared TaskGroup."""
    voice = FakeVoice(error=RuntimeError("relay exploded"))
    adapter, sm, _ = _adapter(settings, session_maker, voice)
    async with asyncio.TaskGroup() as tg:  # must exit WITHOUT ExceptionGroup
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_noti("c1"))
    assert await DedupRepo(session_maker).claim("telco_call", "c1") is True


async def test_in_flight_redelivery_is_skipped(settings, session_maker):
    voice = FakeVoice()
    started = asyncio.Event()
    gate = asyncio.Event()

    async def blocking_run(call, *, external_id):
        started.set()
        await gate.wait()

    voice.run_call = blocking_run  # pyright: ignore[reportMethodAssignment]
    adapter, sm, _ = _adapter(settings, session_maker, voice)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_noti("c1"))
        await asyncio.wait_for(started.wait(), 2)
        await sm.handler(_noti("c1"))  # redelivery while the call is live
        gate.set()
    assert sm.opened == [("sess_telco_1", SUBSCRIBER, _noti("c1").from_address)]  # once
"""WA adapter: per-conversation dispatch, session reuse, keep_alive, retries.

Uses REAL agentduet types (IncomingMessage, Address, SendWAMessage,
SendMessageResult, SDK exceptions) so a beta SDK change fails here loudly
instead of being masked by mocks.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Any

import pytest
from agentduet import (
    Address,
    IncomingMessage,
    MessageErrorCode,
    Network,
    OutboundOverflowError,
    RequestTimeoutError,
    SendMessageResult,
    SendWAMessage,
    TransportError,
)

from b3_backend.store.repos import DedupRepo
from b3_backend.telecom.adapter import WA_TEXT_MAX_CHARS, TelecomAdapter, _split_text

SUBSCRIBER = "15550001111"
SENDER = "628120000111"


def _msg(
    msg_id: str = "m1",
    *,
    conversation: str | None = "conv_1",
    session_id: str | None = "sess_wa_1",
    sender: str = SENDER,
    payload: dict | None = None,
    network: Network = Network.WA,
) -> IncomingMessage:
    return IncomingMessage(
        id=msg_id,
        subscriber_id=SUBSCRIBER,
        from_address=Address(network=network, value=sender),
        to_address=Address(network=network, value=SUBSCRIBER),
        payload=payload if payload is not None else {"type": "text", "text": {"body": "Hi"}},
        session_id=session_id,
        conversation=conversation,
    )


class FakeTurn:
    """Stands in for TurnService; optionally blocks on per-message gates."""

    def __init__(
        self, reply: str = "Agent reply", *, blocking: bool = False, fail: bool = False
    ) -> None:
        self.reply = reply
        self.calls: list[tuple[str, str, str, str]] = []
        self.order: list[str] = []
        self.blocking = blocking
        self.fail = fail
        self.started: dict[str, asyncio.Event] = {}
        self.gates: dict[str, asyncio.Event] = {}
        self.probe_results: list[bool] = []
        self.probe: Any = None
        self.outreach: dict[str, Any] = {}

    async def run_turn(
        self, *, external_id: str, conversation: str, text: str, message_id: str, outreach=None
    ):
        self.calls.append((external_id, conversation, text, message_id))
        self.order.append(message_id)
        self.outreach[message_id] = outreach
        if self.probe is not None:
            self.probe_results.append(self.probe())
        if self.blocking:
            self.started.setdefault(message_id, asyncio.Event()).set()
            await self.gates.setdefault(message_id, asyncio.Event()).wait()
        if self.fail:
            raise RuntimeError("turn blew up (e.g. IdentityDisabledError / BudgetExceededError)")
        return self.reply


class FakeSession:
    def __init__(self) -> None:
        self.sent: list[tuple[SendWAMessage, str | None, str | None]] = []
        self.alive = 0
        self.send_effects: list[Exception | SendMessageResult] = []

    @asynccontextmanager
    async def _keep_alive(self):
        self.alive += 1
        try:
            yield self
        finally:
            self.alive -= 1

    def keep_alive(self, interval: float = 20.0):
        return self._keep_alive()

    async def send_message(self, msg, *, client_msg_id=None, conversation=None):
        self.sent.append((msg, client_msg_id, conversation))
        if self.send_effects:
            effect = self.send_effects.pop(0)
            if isinstance(effect, Exception):
                raise effect
            return effect
        return SendMessageResult(success=True)


class FakeSm:
    def __init__(self, session: FakeSession) -> None:
        self.handler: Any = None
        self.session = session
        self.opened: list[tuple[str, str, Address | None]] = []

    def on_incoming_message(self, handler):
        self.handler = handler
        return handler

    async def open_session(self, session_id, subscriber_id, *, participant=None):
        self.opened.append((session_id, subscriber_id, participant))
        return self.session


def _adapter(settings, session_maker, turn, *, delays=(0.0,)):
    adapter = TelecomAdapter(
        settings,
        turn=turn,  # pyright: ignore[reportArgumentType]
        dedup=DedupRepo(session_maker),
        send_retry_delays=delays,
    )
    session = FakeSession()
    return adapter, FakeSm(session), session


async def test_conversations_run_concurrently_no_head_of_line_blocking(settings, session_maker):
    turn = FakeTurn(blocking=True)
    adapter, sm, _ = _adapter(settings, session_maker, turn)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1", conversation="conv_1"))
        await sm.handler(_msg("m2", conversation="conv_2", sender="628129999"))
        # Both turns must be in flight at once: a FIFO handler would stall m2.
        await asyncio.wait_for(
            asyncio.gather(
                turn.started.setdefault("m1", asyncio.Event()).wait(),
                turn.started.setdefault("m2", asyncio.Event()).wait(),
            ),
            timeout=2,
        )
        turn.gates["m1"].set()
        turn.gates["m2"].set()
    assert set(turn.order) == {"m1", "m2"}


async def test_same_conversation_turns_stay_serial(settings, session_maker):
    turn = FakeTurn(blocking=True)
    adapter, sm, _ = _adapter(settings, session_maker, turn)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1", conversation="conv_1"))
        await sm.handler(_msg("m2", conversation="conv_1"))
        await asyncio.wait_for(turn.started.setdefault("m1", asyncio.Event()).wait(), 2)
        assert turn.order == ["m1"]  # m2 waits for m1's turn (Forward 409 rule)
        turn.gates["m1"].set()
        await asyncio.wait_for(turn.started.setdefault("m2", asyncio.Event()).wait(), 2)
        turn.gates["m2"].set()
    assert turn.order == ["m1", "m2"]


async def test_reuses_session_id_adopts_participant_echoes_conversation(settings, session_maker):
    turn = FakeTurn()
    adapter, sm, session = _adapter(settings, session_maker, turn)
    msg = _msg("m1")
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(msg)

    assert sm.opened == [("sess_wa_1", SUBSCRIBER, msg.from_address)]
    assert turn.calls == [(SENDER, "conv_1", "Hi", "m1")]
    assert len(session.sent) == 1
    outbound, client_msg_id, conversation = session.sent[0]
    assert isinstance(outbound, SendWAMessage)
    assert outbound.api_version == settings.wa_api_version
    assert outbound.data == {
        "messaging_product": "whatsapp",
        "type": "text",
        "to": SENDER,
        "text": {"body": "Agent reply"},
    }
    assert client_msg_id == "wa-reply-m1"
    assert conversation == "conv_1"  # echoed, never built


def _envelope(value: dict) -> dict:
    """The FULL Meta webhook envelope AgentDuet actually delivers (live-verified)."""
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "waba_1", "changes": [{"field": "messages", "value": value}]}],
    }


async def test_webhook_envelope_text_is_processed(settings, session_maker):
    # Regression: live "Hii" arrived as {object, entry} and was skipped because
    # the parser only understood a bare message node.
    turn = FakeTurn()
    adapter, sm, session = _adapter(settings, session_maker, turn)
    payload = _envelope(
        {
            "messaging_product": "whatsapp",
            "messages": [
                {"from": SENDER, "id": "wamid.1", "type": "text", "text": {"body": "Hii"}}
            ],
        }
    )
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1", payload=payload))
    assert turn.calls == [(SENDER, "conv_1", "Hii", "m1")]
    assert len(session.sent) == 1  # reply went out


async def test_business_scoped_id_uses_recipient_field(settings, session_maker):
    # AgentDuet team guidance: IN.… (business-scoped ID) must be addressed via
    # "recipient"; "to" is for phone numbers only. IN.… through "to" is
    # accepted by the server but never delivered (live WA silence).
    turn = FakeTurn()
    adapter, sm, session = _adapter(settings, session_maker, turn)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1", sender="IN.2099856304208917"))
    outbound, _, _ = session.sent[0]
    assert outbound.data["recipient"] == "IN.2099856304208917"
    assert "to" not in outbound.data


async def test_status_only_and_media_envelopes_are_skipped(settings, session_maker):
    turn = FakeTurn()
    adapter, sm, _ = _adapter(settings, session_maker, turn)
    statuses = _envelope({"statuses": [{"id": "wamid.1", "status": "delivered"}]})
    image = _envelope({"messages": [{"type": "image", "image": {"id": "x"}}]})
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1", payload=statuses))
        await sm.handler(_msg("m2", payload=image))
    assert turn.calls == []
    dedup = DedupRepo(session_maker)
    assert await dedup.claim("wa_msg", "m1") is False  # acked (done), not retried
    assert await dedup.claim("wa_msg", "m2") is False


async def test_anonymous_participant_gets_fresh_session_id(settings, session_maker):
    adapter, sm, _ = _adapter(settings, session_maker, FakeTurn())
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1", session_id=None))
    opened_id, subscriber, participant = sm.opened[0]
    assert opened_id  # new_session_id() minted, not None
    assert subscriber == SUBSCRIBER
    assert participant is not None and participant.value == SENDER


async def test_turn_runs_inside_keep_alive(settings, session_maker):
    turn = FakeTurn()
    adapter, sm, session = _adapter(settings, session_maker, turn)
    turn.probe = lambda: session.alive == 1
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1"))
    assert turn.probe_results == [True]
    assert session.alive == 0  # block exited cleanly


async def test_outreach_sends_to_callers_conversation_with_tool_key(settings, session_maker):
    turn = FakeTurn()
    adapter, sm, session = _adapter(settings, session_maker, turn)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1"))
    outreach = turn.outreach["m1"]
    assert outreach is not None  # bound by the adapter, not by tool arguments
    await outreach("Proactive update", "tool-ev1")
    assert len(session.sent) == 2  # reply + outreach
    outbound, client_msg_id, conversation = session.sent[1]
    assert outbound.data["to"] == SENDER  # caller only, never an arbitrary recipient
    assert outbound.data["text"] == {"body": "Proactive update"}
    assert client_msg_id == "tool-ev1"
    assert conversation == "conv_1"


@pytest.mark.parametrize(
    "effect",
    [
        OutboundOverflowError("[OUTBOUND_MSG_OVERFLOW] outbound queue full"),
        RequestTimeoutError("msg.out timed out"),
        TransportError("connection dropped mid-send"),
        SendMessageResult(success=False, error_code=MessageErrorCode.OUTBOUND_MSG_OVERFLOW),
        SendMessageResult(success=False, error_code=MessageErrorCode.SERVER_DRAINING),
        SendMessageResult(success=False, error_code=MessageErrorCode.REMOTE_ERROR),
    ],
    ids=[
        "overflow-exception",
        "timeout-exception",
        "transport-exception",
        "overflow-result",
        "draining-result",
        "remote-error-result",
    ],
)
async def test_retryable_send_failures_resend_with_same_client_msg_id(
    settings, session_maker, effect
):
    adapter, sm, session = _adapter(settings, session_maker, FakeTurn())
    session.send_effects = [effect, SendMessageResult(success=True)]
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1"))
    assert len(session.sent) == 2
    assert session.sent[0][1] == session.sent[1][1] == "wa-reply-m1"


async def test_overlong_reply_is_split_into_wa_sized_messages(settings, session_maker):
    # Live: Meta rejected one reply with 400 "Invalid message parameter"
    # (REMOTE_ERROR inbox.BadRequest) after four short replies went through.
    # Meta's text.body limit is 4096 chars; a longer reply becomes sequential
    # messages, each with its own dedup key, all on the echoed conversation.
    turn = FakeTurn(reply="a" * (WA_TEXT_MAX_CHARS + 1))
    adapter, sm, session = _adapter(settings, session_maker, turn)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1"))
    bodies = [outbound.data["text"]["body"] for outbound, _, _ in session.sent]
    assert [len(body) for body in bodies] == [WA_TEXT_MAX_CHARS, 1]
    assert [key for _, key, _ in session.sent] == ["wa-reply-m1-1", "wa-reply-m1-2"]
    assert {conversation for _, _, conversation in session.sent} == {"conv_1"}


def test_split_text_keeps_content_and_bounds():
    para = "x" * 2500
    text = f"{para}\n{para}\ntail"
    parts = _split_text(text)
    assert all(len(part) <= WA_TEXT_MAX_CHARS for part in parts)
    # nothing lost, nothing duplicated: the parts reassemble the text
    assert "\n".join(parts) == text
    assert parts[0] == para  # split landed on the line boundary
    # a single line over the limit is hard-cut
    long = _split_text("y" * 9000)
    assert [len(part) for part in long] == [4096, 4096, 808]
    # short text is untouched; whitespace-only is nothing to send
    assert _split_text("Hi\nthere") == ["Hi\nthere"]
    assert _split_text("  \n\n ") == []
    assert _split_text("") == []


async def test_whitespace_only_reply_is_not_sent(settings, session_maker, caplog):
    # Meta rejects an empty body; a blank reply is the empty-reply case.
    adapter, sm, session = _adapter(settings, session_maker, FakeTurn(reply=" \n "))
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        with caplog.at_level(logging.WARNING):
            await sm.handler(_msg("m1"))
    assert session.sent == []
    assert any("empty reply" in record.message for record in caplog.records)


async def test_provider_rejection_logs_length_and_content(settings, session_maker, caplog):
    # Live: "back-pressure: REMOTE_ERROR" gave no hint that Meta had rejected
    # the body. The length and the provider content must be in the log.
    adapter, sm, session = _adapter(settings, session_maker, FakeTurn(reply="Hmm"))
    rejected = SendMessageResult(
        success=False,
        error_code=MessageErrorCode.REMOTE_ERROR,
        error_content="{'code': 'inbox.BadRequest', 'message': 'Meta: Invalid message parameter'}",
    )
    session.send_effects = [rejected, rejected]  # delays=(0.0,): one retry, then terminal
    async with asyncio.TaskGroup() as tg:  # contained, no ExceptionGroup
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        with caplog.at_level(logging.WARNING):
            await sm.handler(_msg("m1"))
    text = " ".join(record.getMessage() for record in caplog.records)
    assert "inbox.BadRequest" in text
    assert "chars=3" in text and "preview='Hmm'" in text
    assert await DedupRepo(session_maker).claim("wa_msg", "m1") is True  # lease released


async def test_terminal_send_failure_releases_lease_without_crashing_server(
    settings, session_maker
):
    """P0: a failed send must NOT escape into the shared TaskGroup."""
    adapter, sm, session = _adapter(settings, session_maker, FakeTurn())
    session.send_effects = [
        SendMessageResult(success=False, error_code=MessageErrorCode.QUOTA_EXCEEDED)
    ]
    sibling_finished = asyncio.Event()

    async def sibling() -> None:
        await asyncio.sleep(0.05)  # still running while the WA task fails
        sibling_finished.set()

    async with asyncio.TaskGroup() as tg:  # must exit WITHOUT ExceptionGroup
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        tg.create_task(sibling())
        await sm.handler(_msg("m1"))
    assert sibling_finished.is_set()  # sibling was not cancelled
    # lease released: redelivery can claim again
    assert await DedupRepo(session_maker).claim("wa_msg", "m1") is True


async def test_failed_turn_is_contained_and_lease_released(settings, session_maker):
    """P0: IdentityDisabledError/BudgetExceededError in a turn kills only that turn."""
    turn = FakeTurn(fail=True)
    adapter, sm, session = _adapter(settings, session_maker, turn)
    async with asyncio.TaskGroup() as tg:  # must exit WITHOUT ExceptionGroup
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1"))
    assert turn.calls  # the turn ran and raised
    assert session.sent == []  # no reply delivered
    dedup = DedupRepo(session_maker)
    assert await dedup.claim("wa_msg", "m1") is True  # lease WAS released
    await dedup.release("wa_msg", "m1")  # drop the probe lease for redelivery
    # a redelivery after the failure is processed again (lease was released)
    turn.fail = False
    async with asyncio.TaskGroup() as tg2:
        adapter.register_handlers(sm, tg2)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1"))
    assert len(turn.calls) == 2
    assert len(session.sent) == 1


async def test_redelivered_message_is_processed_once(settings, session_maker):
    turn = FakeTurn()
    adapter, sm, _ = _adapter(settings, session_maker, turn)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1"))
    async with asyncio.TaskGroup() as tg2:
        adapter.register_handlers(sm, tg2)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1"))  # at-least-once redelivery
    assert len(turn.calls) == 1


async def test_non_text_payload_and_non_wa_network_are_ignored(settings, session_maker):
    turn = FakeTurn()
    adapter, sm, _ = _adapter(settings, session_maker, turn)
    async with asyncio.TaskGroup() as tg:
        adapter.register_handlers(sm, tg)  # pyright: ignore[reportArgumentType]
        await sm.handler(_msg("m1", payload={"type": "image", "image": {"id": "x"}}))
        await sm.handler(_msg("m2", network=Network.DDUET))
    assert turn.calls == []
    dedup = DedupRepo(session_maker)
    assert await dedup.claim("wa_msg", "m1") is False  # acked (done), not retried
    assert await dedup.claim("wa_msg", "m2") is True  # never claimed
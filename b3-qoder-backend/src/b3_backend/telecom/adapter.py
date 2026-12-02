"""AgentDuet edge: WA inbound dispatch + reply delivery (M2), TELCO voice (M4).

Verified against agentduet 1.1.0b13:
- on_incoming_message handlers are drained by a SINGLE FIFO worker: a slow
  async handler delays later messages. The handler here only dispatches a
  per-conversation task into the shared TaskGroup and returns immediately,
  so users never head-of-line-block each other.
- Delivery is at-least-once: dedup by IncomingMessage.id.
- open_session(msg.session_id or new_session_id(), msg.subscriber_id,
  participant=msg.from_address) adopts the participant's slot; the turn runs
  inside session.keep_alive() so a turn longer than the 60s idle TTL keeps it.
- Replies echo msg.conversation (never build one) and reuse ONE client_msg_id
  across re-sends so the server dedups.
- Replies longer than Meta's 4096-char text limit are split into sequential
  messages, keyed base-1, base-2, ... (each its own dedup key).
- Retryable sends: OutboundOverflowError / RequestTimeoutError / TransportError
  exceptions and SendMessageResult failures with OUTBOUND_MSG_OVERFLOW /
  SERVER_DRAINING / REMOTE_ERROR -> backoff, same key.
- Per-message/per-call failures are contained: the lease is released and the
  error logged INSIDE the handler task; nothing escapes into the shared
  TaskGroup (one failed turn must never cancel HTTP/voice/other users).
- on_incoming_call: the SDK already detaches a task per notification (no bus
  blocking); we dispatch into the shared TaskGroup for unified shutdown.
  session.process_call(noti) claims the call; the relay answers it and runs
  inside session.keep_alive(). Scope: TELCO only.
"""

import asyncio
import logging
from weakref import WeakValueDictionary

from agentduet import (
    CallAudioConfig,
    IncomingCallNotification,
    IncomingMessage,
    MessageErrorCode,
    Network,
    OutboundOverflowError,
    RequestTimeoutError,
    SendWAMessage,
    Session,
    SessionManager,
    SessionManagerConfig,
    TransportError,
    new_session_id,
)

from b3_backend.config import Settings
from b3_backend.forward.turn import TurnService
from b3_backend.store.repos import DedupRepo
from b3_backend.voice.call_relay import VoiceCallService

logger = logging.getLogger(__name__)

_RETRYABLE_SEND_CODES = {
    MessageErrorCode.OUTBOUND_MSG_OVERFLOW,
    MessageErrorCode.SERVER_DRAINING,
    MessageErrorCode.REMOTE_ERROR,
}

# Meta text message limit (official text-messages docs: text.body "Maximum
# 4096 characters"). A longer body is a provider 400 that AgentDuet surfaces
# as REMOTE_ERROR inbox.BadRequest "Meta: Invalid message parameter".
WA_TEXT_MAX_CHARS = 4096


def _split_text(text: str, limit: int = WA_TEXT_MAX_CHARS) -> list[str]:
    """Greedy split on line boundaries; a longer line is hard-cut.

    Concatenating the parts with "\n" reproduces the text. Whitespace-only
    parts are dropped (Meta rejects an empty body); "" yields no parts.
    """
    parts: list[str] = []
    current = ""
    for line in text.split("\n"):
        candidate = f"{current}\n{line}" if current else line
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            parts.append(current)
            current = ""
        while len(line) > limit:
            parts.append(line[:limit])
            line = line[limit:]
        current = line
    if current:
        parts.append(current)
    return [part for part in parts if part.strip()]


def _wa_text(payload: dict) -> str | None:
    """Text body from the raw WA webhook payload; None for other types.

    Live AgentDuet delivery is the FULL Meta webhook envelope
    ({"object", "entry": [{"changes": [{"value": {"messages": [...]}}]}]});
    a bare message node ({"type", "text"}) is accepted too. Status-only
    deliveries (value.statuses, no messages) yield None.
    """
    node = payload
    if "entry" in payload:
        node = _first_wa_message(payload)
        if node is None:
            return None
    if node.get("type") == "text":
        text = (node.get("text") or {}).get("body")
        if isinstance(text, str) and text.strip():
            return text
    return None


def _first_wa_message(payload: dict) -> dict | None:
    """First message node inside the Meta webhook envelope, if any."""
    entries = payload.get("entry")
    if not isinstance(entries, list):
        return None
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        changes = entry.get("changes")
        if not isinstance(changes, list):
            continue
        for change in changes:
            if not isinstance(change, dict):
                continue
            value = change.get("value")
            if not isinstance(value, dict):
                continue
            messages = value.get("messages")
            if not isinstance(messages, list):
                continue
            for message in messages:
                if isinstance(message, dict):
                    return message
    return None


class TelecomAdapter:
    """Lifecycle is structural: no code path exposes bare start().

    - async with connects (__aenter__); handlers registered BEFORE delivery.
    - run_forever(install_signal_handlers=False): app.py owns unified shutdown
      alongside uvicorn (locked fix #4; kwarg verified against 1.1.0b13).
    """

    def __init__(
        self,
        settings: Settings,
        *,
        turn: TurnService | None = None,
        dedup: DedupRepo | None = None,
        voice: VoiceCallService | None = None,
        send_retry_delays: tuple[float, ...] = (1.0, 2.0, 4.0),
    ) -> None:
        self._settings = settings
        self._config = SessionManagerConfig.create(
            api_key=settings.agentduet_api_key.get_secret_value(),
            connector_uuid=settings.agentduet_connector_uuid,
            base_url=settings.agentduet_base_url,
            call_audio=CallAudioConfig(sample_rate=settings.call_audio_sample_rate),
        )
        self._sm: SessionManager | None = None
        self._turn = turn
        self._dedup = dedup
        self._voice = voice
        self._send_retry_delays = send_retry_delays
        # One lock per conversation: turns of one user stay serial (Forward
        # 409 while processing), different users run concurrently. Weak values:
        # idle conversations release their lock; in-flight tasks hold it alive.
        self._locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    async def run(self, tg: asyncio.TaskGroup) -> None:
        async with SessionManager(self._config) as sm:
            self._sm = sm
            self.register_handlers(sm, tg)
            await sm.run_forever(install_signal_handlers=False)

    async def shutdown(self) -> None:
        """disconnect() wakes a pending run_forever(); idempotent."""
        if self._sm is not None:
            await self._sm.disconnect()

    def register_handlers(self, sm: SessionManager, tg: asyncio.TaskGroup) -> None:
        if self._dedup is None or (self._turn is None and self._voice is None):
            logger.warning("telecom handlers not wired (no TurnService/VoiceCallService)")
            return

        if self._turn is not None:

            @sm.on_incoming_message
            async def on_message(msg: IncomingMessage) -> None:
                # The SDK drains handlers on one FIFO worker: dispatch and return
                # immediately so a slow turn never blocks other conversations.
                if msg.network is not Network.WA:
                    logger.info("ignoring non-WA message %s (%s)", msg.id, msg.network)
                    return
                key = msg.conversation or f"{msg.subscriber_id}:{msg.from_address.value}"
                lock = self._locks.setdefault(key, asyncio.Lock())
                tg.create_task(self._handle_wa(sm, msg, key, lock), name=f"wa-{msg.id}")

        if self._voice is not None:

            @sm.on_incoming_call
            async def on_call(noti: IncomingCallNotification) -> None:
                # TELCO voice only (scope rule): DDUET/WA call legs are ignored.
                if noti.network is not Network.TELCO:
                    logger.info("ignoring non-TELCO call %s (%s)", noti.call_id, noti.network)
                    return
                tg.create_task(self._handle_call(sm, noti), name=f"call-{noti.call_id}")

    async def _handle_call(self, sm: SessionManager, noti: IncomingCallNotification) -> None:
        assert self._voice is not None and self._dedup is not None
        if not await self._dedup.claim("telco_call", noti.call_id):
            return  # redelivery of a handled (or in-flight) call notification
        try:
            # Claim the call promptly: pending notifications expire server-side.
            session = await sm.open_session(
                noti.session_id or new_session_id(),
                noti.subscriber_id,
                participant=noti.from_address,
            )
            call = await session.process_call(noti)
            async with session.keep_alive():
                await self._voice.run_call(call, external_id=noti.from_address.value)
        except Exception:
            logger.exception("call %s failed; lease released for redelivery", noti.call_id)
            await self._dedup.release("telco_call", noti.call_id)
            return  # contained: never escape into the shared TaskGroup
        await self._dedup.mark_done("telco_call", noti.call_id)

    async def _handle_wa(
        self, sm: SessionManager, msg: IncomingMessage, conversation: str, lock: asyncio.Lock
    ) -> None:
        assert self._turn is not None and self._dedup is not None
        async with lock:
            if not await self._dedup.claim("wa_msg", msg.id):
                return  # redelivery of a handled (or in-flight) message
            try:
                text = _wa_text(msg.payload)
                if text is None:
                    # Log the shape so a skipped media message is tellable
                    # from a text payload in an unexpected envelope.
                    logger.info(
                        "WA message %s has no text body (type=%r keys=%s); skipping",
                        msg.id,
                        msg.payload.get("type"),
                        sorted(msg.payload)[:10],
                    )
                else:
                    session = await sm.open_session(
                        msg.session_id or new_session_id(),
                        msg.subscriber_id,
                        participant=msg.from_address,
                    )
                    async with session.keep_alive():
                        # Agent-initiated outreach is bound to THIS caller's
                        # conversation; the tool cannot name another recipient.
                        async def outreach(text: str, client_msg_id: str) -> None:
                            await self._send_reply(session, msg, text, client_msg_id=client_msg_id)

                        reply = await self._turn.run_turn(
                            external_id=msg.from_address.value,
                            conversation=conversation,
                            text=text,
                            message_id=msg.id,
                            outreach=outreach,
                        )
                        if reply.strip():
                            await self._send_reply(session, msg, reply)
                        else:
                            logger.warning(
                                "WA message %s: turn completed with an empty reply; nothing sent",
                                msg.id,
                            )
            except Exception:
                logger.exception("WA message %s failed; lease released for redelivery", msg.id)
                await self._dedup.release("wa_msg", msg.id)
                return  # contained: never escape into the shared TaskGroup
            await self._dedup.mark_done("wa_msg", msg.id)

    async def _send_reply(
        self, session: Session, msg: IncomingMessage, text: str, *, client_msg_id: str | None = None
    ) -> None:
        # SAME key across re-sends of one logical message: server dedups. A
        # split reply is several logical messages: each part gets its own key.
        base = client_msg_id if client_msg_id is not None else f"wa-reply-{msg.id}"
        parts = _split_text(text)
        for index, part in enumerate(parts, start=1):
            key = base if len(parts) == 1 else f"{base}-{index}"
            await self._send_one(session, msg, part, key)

    async def _send_one(
        self, session: Session, msg: IncomingMessage, text: str, client_msg_id: str
    ) -> None:
        # Addressing (AgentDuet team guidance): phone-number recipients go in
        # "to"; business-scoped IDs (e.g. IN.2099...) go in "recipient".
        # Sending an IN.… value through "to" is accepted but never delivered.
        address = msg.from_address.value
        recipient_field = "to" if address.lstrip("+").isdigit() else "recipient"
        outbound = SendWAMessage(
            api_version=self._settings.wa_api_version,
            data={
                "messaging_product": "whatsapp",
                "type": "text",
                recipient_field: address,
                "text": {"body": text},
            },
        )
        attempt = 0
        while True:
            try:
                result = await session.send_message(
                    outbound, client_msg_id=client_msg_id, conversation=msg.conversation
                )
            except (OutboundOverflowError, RequestTimeoutError, TransportError) as exc:
                if attempt >= len(self._send_retry_delays):
                    raise
                logger.warning("WA send %s retryable error: %s", msg.id, exc)
                await asyncio.sleep(self._send_retry_delays[attempt])
                attempt += 1
                continue
            if result.success:
                # response_content carries the provider message id (wamid...):
                # the handle for tracing delivery on the AgentDuet/Meta side.
                logger.info(
                    "WA reply sent for %s (client_msg_id=%s chars=%d response=%s)",
                    msg.id,
                    client_msg_id,
                    len(text),
                    str(result.response_content)[:300],
                )
                return
            if result.error_code in _RETRYABLE_SEND_CODES and attempt < len(
                self._send_retry_delays
            ):
                # REMOTE_ERROR is in this set because its outcome may be
                # unknown; a provider 400 in the content is deterministic and
                # the retries will fail the same way -- visible here, not hidden.
                logger.warning(
                    "WA send %s back-pressure: %s %s",
                    msg.id,
                    result.error_code,
                    str(result.error_content)[:200],
                )
                await asyncio.sleep(self._send_retry_delays[attempt])
                attempt += 1
                continue
            # Length + preview: the only variables a provider 400 can be about.
            logger.warning(
                "WA send %s rejected (chars=%d preview=%r): %s %s",
                msg.id,
                len(text),
                text[:120],
                result.error_code,
                result.error_content,
            )
            raise RuntimeError(
                f"WA send failed for {msg.id} ({len(text)} chars): "
                f"{result.error_code} {result.error_content}"
            )
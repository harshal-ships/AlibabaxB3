"""One inbound text -> one Forward turn -> reply text (M2).

Flow (verified §05 message flow):
  ensure_identity(external_id) -> active session lookup (silence window
  rollover) -> POST /sessions on a new conversation -> user.message with
  content blocks -> SSE consumption until session.status_idle/end_turn ->
  collected agent.message text.

The turn reuses SseConsumer, so EOF recovery, SAT refresh and the crash-safe
claim -> handle -> done -> CAS-cursor ordering apply inside turns too.
requires_action is resolved by RequiresActionHandler (deny-by-default for
always_ask; custom tools land in M3).

Verified against the official Session & Event data-structure docs: the final
complete agent.message carries the full reply in top-level content blocks;
event_start/event_delta frames are transient (they can share the final
event's id) and bypass dedup/cursor in SseConsumer.
"""

import asyncio
import contextlib
import logging
import time
from datetime import UTC, datetime
from uuid import uuid4

import structlog

from b3_backend.admin.client import AdminClient
from b3_backend.config import Settings
from b3_backend.forward.client import ForwardClient, ForwardError
from b3_backend.forward.events import AGENT_MESSAGE, SESSION_STATUS_IDLE, USER_MESSAGE, Event
from b3_backend.forward.handlers import RequiresActionHandler
from b3_backend.forward.sse import SseConsumer
from b3_backend.obs.metrics import TURN_LATENCY, TURNS
from b3_backend.store.repos import CursorRepo, DedupRepo, MappingRepo, OutboxRepo
from b3_backend.tools.business import BusinessClient
from b3_backend.tools.executor import CustomToolExecutor, Outreach, ToolContext
from b3_backend.usage.recorder import UsageRecorder

logger = logging.getLogger(__name__)


class TurnTimeoutError(ForwardError):
    """The turn exceeded forward_turn_timeout_seconds (metrics: timeout)."""


class _ReplyCollector:
    """Accumulates agent.message text; completes on idle/end_turn."""

    def __init__(self) -> None:
        self._parts: list[str] = []
        self.done = asyncio.Event()

    def observe(self, event: Event) -> None:
        if event.type == AGENT_MESSAGE:
            for block in event.data.get("content", []):
                if isinstance(block, dict) and block.get("type") == "text":
                    text = block.get("text")
                    if isinstance(text, str) and text:
                        self._parts.append(text)
        elif event.type == SESSION_STATUS_IDLE and event.stop_reason_type == "end_turn":
            self.done.set()

    def text(self) -> str:
        return "\n".join(self._parts)


class TurnService:
    def __init__(
        self,
        admin: AdminClient,
        forward: ForwardClient,
        mapping: MappingRepo,
        dedup: DedupRepo,
        cursors: CursorRepo,
        settings: Settings,
        *,
        business: BusinessClient | None = None,
        outbox: OutboxRepo | None = None,
        usage: UsageRecorder | None = None,
        retry_delays: tuple[float, ...] = (1.0, 2.0, 4.0),
    ) -> None:
        self._admin = admin
        self._forward = forward
        self._mapping = mapping
        self._dedup = dedup
        self._cursors = cursors
        self._settings = settings
        self._business = business
        self._outbox = outbox
        self._usage = usage
        self._retry_delays = retry_delays
        self._template_id: str | None = None
        self._template_lock = asyncio.Lock()

    async def _template(self) -> str:
        async with self._template_lock:
            if self._template_id is None:
                if not self._settings.qoder_environment_id or not self._settings.qoder_model:
                    raise ForwardError(
                        "QODER_ENVIRONMENT_ID and QODER_MODEL must be set for template bootstrap"
                    )
                self._template_id = await self._admin.ensure_template(
                    name=self._settings.qoder_template_name,
                    model=self._settings.qoder_model,
                    environment_id=self._settings.qoder_environment_id,
                )
            return self._template_id

    async def _resolve(self, external_id: str, conversation: str) -> tuple[str, str]:
        """identity_id + active Forward session_id; rollover past the silence window."""
        identity_id = await self._admin.ensure_identity(external_id)
        row = await self._mapping.get_active_session(conversation)
        window = self._settings.session_silence_window_seconds
        if row is not None and (datetime.now(UTC) - row.last_turn_at).total_seconds() < window:
            await self._mapping.touch_session(row.session_id)
            return identity_id, row.session_id
        template_id = await self._template()
        new_id = await self._forward.create_session(
            identity_id, template_id, idempotency_key=f"sess-{conversation}-{uuid4().hex}"
        )
        if row is not None:
            await self._mapping.rollover_session(
                row.session_id, new_id, identity_id, conversation
            )
        else:
            await self._mapping.save_session(new_id, identity_id, conversation)
        return identity_id, new_id

    async def run_turn(
        self,
        *,
        external_id: str,
        conversation: str,
        text: str,
        message_id: str,
        outreach: Outreach | None = None,
    ) -> str:
        """Submit one user.message and return the agent reply for the turn.

        Caller serializes turns per conversation (Forward returns 409 while a
        session is processing); message_id keys the submit idempotently.
        outreach, when bound, lets the agent send WhatsApp messages to THIS
        caller's conversation only (M3 send_whatsapp_message tool).
        """
        started = time.perf_counter()
        with structlog.contextvars.bound_contextvars(
            external_id=external_id, conversation=conversation, message_id=message_id
        ):
            try:
                reply = await self._run_turn(
                    external_id=external_id,
                    conversation=conversation,
                    text=text,
                    message_id=message_id,
                    outreach=outreach,
                )
            except TurnTimeoutError:
                TURNS.labels("timeout").inc()
                raise
            except Exception:
                TURNS.labels("error").inc()
                raise
            finally:
                structlog.contextvars.unbind_contextvars("identity_id", "session_id")
            TURNS.labels("success").inc()
            TURN_LATENCY.observe(time.perf_counter() - started)
            return reply

    async def _run_turn(
        self,
        *,
        external_id: str,
        conversation: str,
        text: str,
        message_id: str,
        outreach: Outreach | None,
    ) -> str:
        identity_id, session_id = await self._resolve(external_id, conversation)
        structlog.contextvars.bind_contextvars(identity_id=identity_id, session_id=session_id)
        submitted_ids = await self._forward.submit_event(
            identity_id,
            session_id,
            USER_MESSAGE,
            {"content": [{"type": "text", "text": text}]},
            idempotency_key=f"msg-{message_id}",
        )
        if submitted_ids:
            # §05 step 6: the created user.message id seeds Last-Event-ID, so
            # the stream (and any gap-fill) starts AFTER our own submission.
            expected = await self._cursors.get(session_id)
            await self._cursors.advance(session_id, submitted_ids[0], expected=expected)
        collector = _ReplyCollector()
        executor = None
        if self._business is not None and self._outbox is not None:
            context = ToolContext(
                identity_id=identity_id,
                session_id=session_id,
                external_id=external_id,
                conversation=conversation,
                outreach=outreach,
            )
            executor = CustomToolExecutor(self._outbox, self._forward, self._business, context)
        requires = RequiresActionHandler(
            self._forward, identity_id, session_id, custom_executor=executor
        )

        consumer = SseConsumer(
            self._forward, self._dedup, self._cursors, retry_delays=self._retry_delays
        )

        async def handler(event: Event) -> None:
            await requires(event)
            collector.observe(event)
            if self._usage is not None:
                await self._usage.observe(event, identity_id)
            if collector.done.is_set():
                # Stop INSIDE the handler: the consumer checks _stopped right
                # after this event is durably done+cursor-advanced, so the turn
                # unwinds immediately instead of stalling on the open stream.
                consumer.stop()

        task = asyncio.create_task(
            consumer.run(identity_id, session_id, handler), name=f"turn-{session_id}"
        )
        try:
            await asyncio.wait_for(
                collector.done.wait(), timeout=self._settings.forward_turn_timeout_seconds
            )
        except TimeoutError:
            raise TurnTimeoutError(
                f"turn timed out after {self._settings.forward_turn_timeout_seconds}s "
                f"(session {session_id})"
            ) from None
        finally:
            # Graceful stop: finish the in-flight event before unwinding (the
            # shared aiosqlite connection must not be cancelled mid-transaction).
            consumer.stop()
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(task, timeout=5)
            if not task.done():
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        return collector.text()
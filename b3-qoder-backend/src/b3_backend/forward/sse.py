"""Per-session SSE consumer with crash-safe replay.

Ordering invariant (locked fix #3):
  1. DedupRepo.claim(event.id) -> status='processing'
  2. durable handling (handler: outbox / reply send / ledger append)
  3. DedupRepo.mark_done(event.id)
  4. CursorRepo.advance(session_id, event.id, expected=cursor)  -- CAS-monotonic

Recovery behaviors:
- Premature clean EOF (stream ends without a terminal event): reconnect with
  Last-Event-ID = stored cursor; gap-fill via list_events() first.
- 401 on connect: refresh the Identity SAT (invalidate + re-issue) and reconnect.
- Transport errors / non-200: bounded backoff reconnect.
- Handler failure: release the dedup lease so redelivery retries immediately.
'done' is the only permanent skip; fresh 'processing' leases are in flight
elsewhere, stale leases are reclaimed by DedupRepo, and app startup clears
leases left by a crash (reset_processing).
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable

from httpx_sse import ServerSentEvent

from b3_backend.forward.client import ForwardClient, ForwardError
from b3_backend.forward.events import Event
from b3_backend.store.repos import CursorRepo, DedupRepo

logger = logging.getLogger(__name__)

EventHandler = Callable[[Event], Awaitable[None]]

# Transient streaming frames (event_deltas[] + legacy incremental). They are
# NOT persisted events: history never returns them, and a delta frame can
# carry the SAME id as the final complete event -- deduping them would mark
# the final agent.message 'done' before it is ever handled (empty replies).
_TRANSIENT_TYPES = frozenset(
    {
        "event_start",
        "event_delta",
        "agent.message_start",
        "agent.content_block_start",
        "agent.content_block_delta",
        "agent.content_block_stop",
        "agent.message_delta",
        "agent.message_stop",
    }
)


def _parse_sse(sse: ServerSentEvent, session_id: str) -> Event | None:
    if not sse.data:
        return None  # heartbeat / comment frame
    try:
        item = json.loads(sse.data)
    except ValueError:
        logger.warning("skipping malformed SSE frame: %r", sse.data[:200])
        return None
    if not isinstance(item, dict) or not item.get("id"):
        return None
    return Event(
        id=item["id"],
        type=item.get("type", sse.event or ""),
        session_id=item.get("session_id", session_id),
        processed_at=item.get("processed_at", ""),
        data=item,
    )


class SseConsumer:
    def __init__(
        self,
        client: ForwardClient,
        dedup: DedupRepo,
        cursors: CursorRepo,
        *,
        retry_delays: tuple[float, ...] = (1.0, 2.0, 4.0),
    ) -> None:
        self._client = client
        self._dedup = dedup
        self._cursors = cursors
        self._retry_delays = retry_delays
        self._stopped = asyncio.Event()

    def stop(self) -> None:
        """Graceful stop: finish the in-flight event, then exit the loop."""
        self._stopped.set()

    async def run(self, identity_id: str, session_id: str, handler: EventHandler) -> None:
        """Consume until stopped or cancelled. One consumer task per active session."""
        cursor = await self._cursors.get(session_id)
        attempt = 0
        while not self._stopped.is_set():
            try:
                if cursor is not None:
                    for event in await self._client.list_events(
                        identity_id, session_id, after_id=cursor
                    ):
                        cursor = await self._process(session_id, event, handler, cursor)
                        if self._stopped.is_set():
                            return  # terminal event arrived via gap-fill
                async with self._client.stream(
                    identity_id, session_id, last_event_id=cursor
                ) as source:
                    status = source.response.status_code
                    if status == 401:
                        logger.info("SSE 401 for %s: refreshing Identity SAT", session_id)
                        self._client.refresh_auth(identity_id)
                        raise ForwardError("SSE 401; SAT refreshed", status_code=401)
                    if status != 200:
                        raise ForwardError(f"SSE connect failed: HTTP {status}", status_code=status)
                    attempt = 0
                    async for sse in source.aiter_sse():
                        event = _parse_sse(sse, session_id)
                        if event is not None:
                            cursor = await self._process(session_id, event, handler, cursor)
                        if self._stopped.is_set():
                            return
                # Clean EOF without cancellation: premature end of stream.
                logger.info("SSE clean EOF for %s; reconnecting at %s", session_id, cursor)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - supervisor boundary: any handler/transport failure retries
                # Transport errors, non-200 connects, and handler failures all
                # unwind to a bounded-backoff reconnect; the released dedup
                # lease lets redelivery retry the failed event immediately.
                logger.warning(
                    "SSE error for %s: %s: %s", session_id, type(exc).__name__, exc
                )
            delay = self._retry_delays[min(attempt, len(self._retry_delays) - 1)]
            attempt += 1
            await asyncio.sleep(delay)

    async def _process(
        self, session_id: str, event: Event, handler: EventHandler, cursor: str | None
    ) -> str | None:
        if event.type in _TRANSIENT_TYPES:
            # No lease, no cursor movement: only persisted events are durable.
            await handler(event)
            return cursor
        if not await self._dedup.claim("sse_event", event.id):
            return cursor  # done (permanent skip) or fresh lease in flight
        try:
            await handler(event)
        except Exception:
            await self._dedup.release("sse_event", event.id)
            raise
        await self._dedup.mark_done("sse_event", event.id)
        if await self._cursors.advance(session_id, event.id, expected=cursor):
            return event.id
        # Lost a CAS race: adopt the stored cursor, never rewind.
        return await self._cursors.get(session_id)
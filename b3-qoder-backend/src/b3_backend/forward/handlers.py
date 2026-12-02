"""requires_action resolution: always_ask confirmations (M1), custom tools (M3).

Verified (§07 + official Qoder API reference, events table): a tool with the
always_ask policy pauses before execution; the decision is submitted as a
user.tool_confirmation event with {"tool_use_id": <pending event id>,
"result": "allow"|"deny"} and an optional "deny_message".
"""

import logging
from collections.abc import Awaitable, Callable

from b3_backend.forward.client import ForwardClient
from b3_backend.forward.events import (
    AGENT_CUSTOM_TOOL_USE,
    AGENT_MCP_TOOL_USE,
    AGENT_TOOL_USE,
    SESSION_STATUS_IDLE,
    USER_TOOL_CONFIRMATION,
    Event,
)

logger = logging.getLogger(__name__)

Decider = Callable[[Event | None], Awaitable[bool]]
CustomExecutor = Callable[[Event], Awaitable[None]]

_TOOL_USE_TYPES = {AGENT_TOOL_USE, AGENT_MCP_TOOL_USE, AGENT_CUSTOM_TOOL_USE}


async def _deny_all(_event: Event | None) -> bool:
    return False


class RequiresActionHandler:
    """Compose into the SSE handler chain; sees every event of one session.

    - Tracks tool_use events by id; a pending id missing from memory (SSE
      reconnect/restart after the tool_use was already acked) is recovered
      from event history so a custom tool is never silently denied.
    - On idle/requires_action: custom tool events go to the executor (M3);
      built-in/MCP pending confirmations go to the decider. No decider wired
      means deny-by-default (always_ask must never auto-allow).
    - Confirmation writes use a stable per-tool-event Idempotency-Key.
    """

    def __init__(
        self,
        client: ForwardClient,
        identity_id: str,
        session_id: str,
        *,
        decider: Decider | None = None,
        custom_executor: CustomExecutor | None = None,
        deny_message: str | None = None,
    ) -> None:
        self._client = client
        self._identity_id = identity_id
        self._session_id = session_id
        self._decider = decider if decider is not None else _deny_all
        self._custom_executor = custom_executor
        self._deny_message = deny_message
        self._tool_events: dict[str, Event] = {}

    async def __call__(self, event: Event) -> None:
        if event.type in _TOOL_USE_TYPES:
            self._tool_events[event.id] = event
            return
        if event.type != SESSION_STATUS_IDLE:
            return
        stop_reason = event.data.get("stop_reason") or {}
        if stop_reason.get("type") != "requires_action":
            return
        for event_id in stop_reason.get("event_ids", []):
            tool_event = self._tool_events.get(event_id)
            if tool_event is None:
                # Crash/reconnect gap: the tool_use event was processed (and
                # deduped) before this consumer instance existed. Recover it
                # from history instead of falling through to a deny.
                tool_event = await self._recover_event(event_id)
            if tool_event is not None and tool_event.type == AGENT_CUSTOM_TOOL_USE:
                if self._custom_executor is not None:
                    await self._custom_executor(tool_event)
                else:
                    logger.warning("custom tool %s pending but no executor wired (M3)", event_id)
                continue
            allowed = await self._decider(tool_event)
            payload: dict[str, str] = {
                "tool_use_id": event_id,
                "result": "allow" if allowed else "deny",
            }
            if not allowed and self._deny_message is not None:
                payload["deny_message"] = self._deny_message
            await self._client.submit_event(
                self._identity_id,
                self._session_id,
                USER_TOOL_CONFIRMATION,
                payload,
                idempotency_key=f"confirm-{event_id}",
            )

    async def _recover_event(self, event_id: str) -> Event | None:
        """Scan session history (all pages) for a tool_use id missing in memory."""
        try:
            history = await self._client.list_events(self._identity_id, self._session_id)
        except Exception:  # noqa: BLE001 - recovery is best-effort; deny-by-default stands
            logger.warning("could not recover tool event %s from history", event_id)
            return None
        for event in history:
            if event.type in _TOOL_USE_TYPES:
                self._tool_events[event.id] = event
            if event.id == event_id:
                return event
        return None
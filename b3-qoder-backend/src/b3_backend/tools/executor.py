"""Custom tool execution (M3): claim -> business action -> durable result -> post.

Verified (§06 callback sequence): user.custom_tool_result carries
custom_tool_use_id = the agent.custom_tool_use event id and content blocks;
each tool event id triggers exactly ONE business action (outbox dedup).
The result is persisted BEFORE posting, so a crash between action and post
replays the POST, never the action.

Caller-scoped authorization: the caller is the session's end user
(ToolContext.external_id), never a tool argument. lookup_order checks order
ownership; search_kb is permissioned by caller; send_whatsapp_message can
only reach the caller's own conversation (recipient bound from context,
not an argument) with a stable per-tool-event client_msg_id.
"""

import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from b3_backend.forward.client import ForwardClient
from b3_backend.forward.events import USER_CUSTOM_TOOL_RESULT, Event
from b3_backend.store.repos import OutboxRepo
from b3_backend.tools.business import BusinessClient, BusinessError, PermissionDeniedError

logger = logging.getLogger(__name__)

# (text, client_msg_id): bound to the caller's WA session by the adapter.
Outreach = Callable[[str, str], Awaitable[None]]


@dataclass(frozen=True)
class ToolContext:
    identity_id: str
    session_id: str
    external_id: str
    conversation: str
    outreach: Outreach | None = None


def _err(code: str, detail: str) -> dict:
    return {"error": code, "detail": detail}


class CustomToolExecutor:
    """Implements the custom_executor hook of RequiresActionHandler."""

    def __init__(
        self,
        outbox: OutboxRepo,
        forward: ForwardClient,
        business: BusinessClient,
        context: ToolContext,
    ) -> None:
        self._outbox = outbox
        self._forward = forward
        self._business = business
        self._context = context

    async def __call__(self, event: Event) -> None:
        name = event.data.get("name", "")
        row = await self._outbox.claim(event.id, self._context.session_id, name)
        if row.status == "done" and row.result is not None:
            result = row.result  # crash recovery: replay the post, not the action
        else:
            result = await self._execute(event)
            await self._outbox.complete(event.id, result)
        await self._forward.submit_event(
            self._context.identity_id,
            self._context.session_id,
            USER_CUSTOM_TOOL_RESULT,
            {
                "custom_tool_use_id": event.id,
                "content": [{"type": "text", "text": json.dumps(result)}],
            },
            idempotency_key=f"toolres-{event.id}",
        )

    async def _execute(self, event: Event) -> dict:
        name = event.data.get("name", "")
        args = event.data.get("input") or {}
        try:
            if name == "lookup_order":
                order_id = args.get("order_id")
                if not isinstance(order_id, str) or not order_id:
                    return _err("invalid_input", "order_id (string) is required")
                return await self._business.lookup_order(self._context.external_id, order_id)
            if name == "search_kb":
                query = args.get("query")
                if not isinstance(query, str) or not query.strip():
                    return _err("invalid_input", "query (string) is required")
                return await self._business.search_kb(self._context.external_id, query)
            if name == "send_whatsapp_message":
                text = args.get("text")
                if not isinstance(text, str) or not text.strip():
                    return _err("invalid_input", "text (string) is required")
                if self._context.outreach is None:
                    return _err("outreach_unavailable", "no WhatsApp session bound to this turn")
                # Recipient is the caller's own conversation, bound by the
                # adapter; the stable key makes re-execution server-dedup-safe.
                await self._context.outreach(text, f"tool-{event.id}")
                return {"status": "sent"}
            return _err("unknown_tool", name)
        except PermissionDeniedError:
            logger.warning("tool %s denied for caller %s", name, self._context.external_id)
            return _err("permission_denied", "not allowed for this customer")
        except BusinessError as exc:
            return _err("business_error", str(exc))
        # Transport failures (e.g. AgentDuet send errors) propagate: the SSE
        # lease is released and redelivery re-executes with the same keys.
"""Records §08 usage events into the local ledger (M5).

Verified accounting rules (§08 Usage Reconciliation + official events table):
- span.model_request_end carries an INCREMENT in model_usage.credits; it is
  summed after deduplication by event ID (usage_ledger PK).
- session.usage is a CUMULATIVE snapshot: total_credits (alongside
  model_credits / sandbox_runtime_credits) are TOP-LEVEL payload fields per
  the official list-events reference; the latest value is used.

ASSUMPTION (contract lane must confirm): the inner "credits" key of
model_usage. Sub-cent increments are rounded half-up to the ledger's
2-decimal column; reconciliation allows a 1-cent tolerance per Identity for
that rounding plus the server floor.
"""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from b3_backend.forward.events import SESSION_USAGE, SPAN_MODEL_REQUEST_END, Event
from b3_backend.store.repos import LedgerRepo

_CENT = Decimal("0.01")


def _credits(value: object) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    return Decimal(str(value)).quantize(_CENT, rounding=ROUND_HALF_UP)


def _timestamp(processed_at: str) -> datetime:
    try:
        return datetime.fromisoformat(processed_at)
    except ValueError:
        return datetime.now(UTC)


class UsageRecorder:
    """Compose into the SSE handler chain; sees every event of one session."""

    def __init__(self, ledger: LedgerRepo) -> None:
        self._ledger = ledger

    async def observe(self, event: Event, identity_id: str) -> None:
        if event.type == SPAN_MODEL_REQUEST_END:
            credits = _credits((event.data.get("model_usage") or {}).get("credits"))
            if credits is not None:
                await self._ledger.record_increment(
                    event.id,
                    identity_id,
                    event.session_id,
                    credits,
                    _timestamp(event.processed_at),
                )
        elif event.type == SESSION_USAGE:
            # Official events table: total_credits is a top-level payload
            # field; tolerate the nested §08 shape as a fallback.
            total = _credits(event.data.get("total_credits"))
            if total is None:
                total = _credits((event.data.get("usage") or {}).get("total_credits"))
            if total is not None:
                await self._ledger.snapshot_session(
                    event.session_id, total, _timestamp(event.processed_at)
                )
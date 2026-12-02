"""UsageRecorder: §08 span increments vs cumulative session snapshots."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from b3_backend.forward.events import Event
from b3_backend.store.repos import LedgerRepo, MappingRepo
from b3_backend.usage.recorder import UsageRecorder

T0 = datetime(2026, 12, 2, 3, 0, tzinfo=UTC)


def _span(event_id: str, credits: object, at: datetime = T0) -> Event:
    return Event(
        id=event_id,
        type="span.model_request_end",
        session_id="sess_1",
        processed_at=at.isoformat(),
        data={"model_usage": {"credits": credits}},
    )


def _usage_event(event_id: str, total: object, at: datetime = T0) -> Event:
    return Event(
        id=event_id,
        type="session.usage",
        session_id="sess_1",
        processed_at=at.isoformat(),
        data={"usage": {"total_credits": total, "model_credits": total}},
    )


async def test_span_increment_recorded_with_event_time_and_dedup(session_maker):
    ledger = LedgerRepo(session_maker)
    recorder = UsageRecorder(ledger)
    # 0.125 rounds half-up to the ledger's 2-decimal column
    await recorder.observe(_span("evt_1", 0.125), "idn_1")
    await recorder.observe(_span("evt_1", 0.125), "idn_1")  # SSE redelivery
    await recorder.observe(_span("evt_2", 0.2, T0 + timedelta(minutes=30)), "idn_1")
    totals = await ledger.window_totals(T0, T0 + timedelta(hours=1))
    assert totals == {"idn_1": Decimal("0.33")}
    # next hour is empty: recorded_at follows processed_at, not wall clock
    assert await ledger.window_totals(T0 + timedelta(hours=1), T0 + timedelta(hours=2)) == {}


async def test_session_usage_snapshot_latest_wins(session_maker):
    ledger = LedgerRepo(session_maker)
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    recorder = UsageRecorder(ledger)
    await recorder.observe(_usage_event("evt_u1", 3.0), "idn_1")
    await recorder.observe(_usage_event("evt_u2", 4.5, T0 + timedelta(minutes=2)), "idn_1")
    await recorder.observe(_usage_event("evt_u3", 3.5, T0 + timedelta(minutes=1)), "idn_1")
    assert await ledger.session_totals_by_identity() == {"idn_1": Decimal("4.50")}


async def test_session_usage_top_level_total_credits_preferred(session_maker):
    """Official events table: total_credits is a TOP-LEVEL payload field."""
    ledger = LedgerRepo(session_maker)
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    recorder = UsageRecorder(ledger)
    await recorder.observe(
        Event(
            id="evt_top",
            type="session.usage",
            session_id="sess_1",
            processed_at=T0.isoformat(),
            data={"total_credits": 2.75, "model_credits": 2.5, "sandbox_runtime_credits": 0.25},
        ),
        "idn_1",
    )
    assert await ledger.session_totals_by_identity() == {"idn_1": Decimal("2.75")}
    # top-level wins over the nested §08 fallback shape when both are present
    await recorder.observe(
        Event(
            id="evt_both",
            type="session.usage",
            session_id="sess_1",
            processed_at=(T0 + timedelta(minutes=1)).isoformat(),
            data={"total_credits": 3.0, "usage": {"total_credits": 9.99}},
        ),
        "idn_1",
    )
    assert await ledger.session_totals_by_identity() == {"idn_1": Decimal("3.00")}


async def test_malformed_or_unrelated_events_are_ignored(session_maker):
    ledger = LedgerRepo(session_maker)
    recorder = UsageRecorder(ledger)
    await recorder.observe(_span("evt_bad1", "0.5"), "idn_1")  # str is not a number
    await recorder.observe(_span("evt_bad2", True), "idn_1")  # bool is not a number
    await recorder.observe(_span("evt_bad3", None), "idn_1")
    await recorder.observe(
        Event(id="evt_other", type="agent.message", session_id="sess_1", processed_at=""),
        "idn_1",
    )
    assert await ledger.window_totals(T0 - timedelta(hours=1), T0 + timedelta(hours=1)) == {}
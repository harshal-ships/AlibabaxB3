"""LedgerRepo: event-ID dedup, [start, end) windows, latest-wins snapshots."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from b3_backend.store.repos import LedgerRepo, MappingRepo

T0 = datetime(2026, 12, 2, 3, 0, tzinfo=UTC)  # 11:00 Shanghai


async def test_record_increment_dedups_by_event_id(session_maker):
    ledger = LedgerRepo(session_maker)
    assert await ledger.record_increment("evt_1", "idn_1", "sess_1", Decimal("0.12"), T0)
    # redelivery of the same event must not double-count
    assert not await ledger.record_increment("evt_1", "idn_1", "sess_1", Decimal("0.12"), T0)
    await ledger.record_increment("evt_2", "idn_1", "sess_1", Decimal("0.30"), T0)
    totals = await ledger.window_totals(T0 - timedelta(hours=1), T0 + timedelta(hours=1))
    assert totals == {"idn_1": Decimal("0.42")}


async def test_window_totals_half_open_and_grouped(session_maker):
    ledger = LedgerRepo(session_maker)
    end = T0 + timedelta(hours=1)
    await ledger.record_increment("e_start", "idn_1", "s", Decimal("1.00"), T0)  # included
    await ledger.record_increment("e_end", "idn_1", "s", Decimal("2.00"), end)  # excluded
    await ledger.record_increment("e_other", "idn_2", "s", Decimal("0.50"), T0)
    totals = await ledger.window_totals(T0, end)
    assert totals == {"idn_1": Decimal("1.00"), "idn_2": Decimal("0.50")}


async def test_snapshot_latest_wins_and_older_never_overwrites(session_maker):
    ledger = LedgerRepo(session_maker)
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    await ledger.snapshot_session("sess_1", Decimal("5.00"), T0)
    await ledger.snapshot_session("sess_1", Decimal("7.50"), T0 + timedelta(minutes=5))
    # out-of-order older snapshot: must NOT roll the total back
    await ledger.snapshot_session("sess_1", Decimal("6.00"), T0 + timedelta(minutes=1))
    totals = await ledger.session_totals_by_identity()
    assert totals == {"idn_1": Decimal("7.50")}


async def test_session_totals_grouped_by_identity(session_maker):
    ledger = LedgerRepo(session_maker)
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("wa_1", "idn_1")
    await mapping.save_identity("wa_2", "idn_2")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    await mapping.save_session("sess_2", "idn_1", "conv_2")
    await mapping.save_session("sess_3", "idn_2", "conv_3")
    await ledger.snapshot_session("sess_1", Decimal("1.25"), T0)
    await ledger.snapshot_session("sess_2", Decimal("2.25"), T0)
    await ledger.snapshot_session("sess_3", Decimal("9.00"), T0)
    totals = await ledger.session_totals_by_identity()
    assert totals == {"idn_1": Decimal("3.50"), "idn_2": Decimal("9.00")}
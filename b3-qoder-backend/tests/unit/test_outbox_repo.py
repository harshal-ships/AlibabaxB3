"""tool_outbox: claim -> complete -> replay semantics (M3 crash safety)."""

from b3_backend.store.repos import OutboxRepo


async def test_claim_inserts_pending_and_is_idempotent(session_maker):
    outbox = OutboxRepo(session_maker)
    row = await outbox.claim("ev1", "sess_1", "lookup_order")
    assert row.status == "pending"
    assert row.result is None
    assert row.session_id == "sess_1"
    assert row.tool_name == "lookup_order"
    again = await outbox.claim("ev1", "sess_1", "lookup_order")
    assert again.status == "pending"  # insert-ignore, never resets a claim


async def test_complete_persists_result_and_claim_replays_done(session_maker):
    outbox = OutboxRepo(session_maker)
    await outbox.claim("ev1", "sess_1", "lookup_order")
    result = {"order_id": "o1", "status": "shipped"}
    await outbox.complete("ev1", result)
    row = await outbox.claim("ev1", "sess_1", "lookup_order")
    assert row.status == "done"
    assert row.result == result  # redelivery replays the POST, not the action


async def test_distinct_tool_events_are_independent(session_maker):
    outbox = OutboxRepo(session_maker)
    await outbox.claim("ev1", "sess_1", "lookup_order")
    await outbox.complete("ev1", {"status": "sent"})
    row2 = await outbox.claim("ev2", "sess_1", "send_whatsapp_message")
    assert row2.status == "pending"  # one business action per tool event id
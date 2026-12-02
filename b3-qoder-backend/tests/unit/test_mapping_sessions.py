"""MappingRepo session mapping: active lookup, touch, atomic rollover."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.exc import IntegrityError

from b3_backend.store.repos import MappingRepo


async def test_save_and_get_active_session(session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    row = await mapping.get_active_session("conv_1")
    assert row is not None
    assert row.session_id == "sess_1"
    assert row.identity_id == "idn_1"
    assert row.last_turn_at.tzinfo is not None  # normalized to UTC for window math
    assert await mapping.get_active_session("conv_unknown") is None


async def test_touch_updates_last_turn_at(session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    before = (await mapping.get_active_session("conv_1")).last_turn_at  # pyright: ignore[reportOptionalMemberAccess]
    await mapping.touch_session("sess_1")
    after = (await mapping.get_active_session("conv_1")).last_turn_at  # pyright: ignore[reportOptionalMemberAccess]
    assert after >= before
    assert (datetime.now(UTC) - after).total_seconds() < 5


async def test_rollover_archives_old_and_activates_new(session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_old", "idn_1", "conv_1")
    await mapping.rollover_session("sess_old", "sess_new", "idn_1", "conv_1")
    active = await mapping.get_active_session("conv_1")
    assert active is not None and active.session_id == "sess_new"


async def test_second_active_session_for_conversation_is_rejected(session_maker):
    mapping = MappingRepo(session_maker)
    await mapping.save_identity("628120000111", "idn_1")
    await mapping.save_session("sess_1", "idn_1", "conv_1")
    with pytest.raises(IntegrityError):
        await mapping.save_session("sess_2", "idn_1", "conv_1")
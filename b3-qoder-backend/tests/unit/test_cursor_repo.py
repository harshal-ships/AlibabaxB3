"""CursorRepo: CAS-monotonic advance, no rewind under stale expectations."""

from b3_backend.store.repos import CursorRepo


async def test_get_missing_is_none(session_maker):
    repo = CursorRepo(session_maker)
    assert await repo.get("sess_missing") is None


async def test_advance_chain(session_maker):
    repo = CursorRepo(session_maker)
    assert await repo.advance("s1", "evt_a", expected=None) is True
    assert await repo.get("s1") == "evt_a"
    assert await repo.advance("s1", "evt_b", expected="evt_a") is True
    assert await repo.get("s1") == "evt_b"


async def test_stale_expected_does_not_rewind(session_maker):
    repo = CursorRepo(session_maker)
    await repo.advance("s1", "evt_a", expected=None)
    await repo.advance("s1", "evt_b", expected="evt_a")
    # a late consumer still believing the cursor is evt_a must lose the race
    assert await repo.advance("s1", "evt_c", expected="evt_a") is False
    assert await repo.get("s1") == "evt_b"


async def test_insert_when_cursor_exists_loses(session_maker):
    repo = CursorRepo(session_maker)
    await repo.advance("s1", "evt_a", expected=None)
    assert await repo.advance("s1", "evt_x", expected=None) is False
    assert await repo.get("s1") == "evt_a"


async def test_idempotent_same_value_advance(session_maker):
    repo = CursorRepo(session_maker)
    await repo.advance("s1", "evt_a", expected=None)
    assert await repo.advance("s1", "evt_a", expected="evt_a") is True
    assert await repo.get("s1") == "evt_a"


async def test_sessions_are_independent(session_maker):
    repo = CursorRepo(session_maker)
    await repo.advance("s1", "evt_a", expected=None)
    assert await repo.advance("s2", "evt_z", expected=None) is True
    assert await repo.get("s1") == "evt_a"
    assert await repo.get("s2") == "evt_z"
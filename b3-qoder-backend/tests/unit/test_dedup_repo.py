"""DedupRepo: fresh claims, duplicate rejection, stale-lease recovery."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import update

from b3_backend.store.models import Dedup
from b3_backend.store.repos import DedupRepo


async def test_fresh_claim(session_maker):
    repo = DedupRepo(session_maker)
    assert await repo.claim("wa_message", "m1") is True


async def test_inflight_processing_skips(session_maker):
    repo = DedupRepo(session_maker)
    assert await repo.claim("wa_message", "m1") is True
    # fresh lease = another delivery is being handled right now
    assert await repo.claim("wa_message", "m1") is False


async def test_done_rejects_duplicate(session_maker):
    repo = DedupRepo(session_maker)
    assert await repo.claim("wa_message", "m1") is True
    await repo.mark_done("wa_message", "m1")
    assert await repo.claim("wa_message", "m1") is False


async def test_stale_processing_lease_recovered(session_maker):
    repo = DedupRepo(session_maker, stale_seconds=300)
    assert await repo.claim("call", "c1") is True
    # simulate a crashed worker: lease older than the stale threshold
    async with session_maker() as session, session.begin():
        await session.execute(
            update(Dedup)
            .where(Dedup.kind == "call", Dedup.key == "c1")
            .values(updated_at=datetime.now(UTC) - timedelta(seconds=301))
        )
    assert await repo.claim("call", "c1") is True
    # lease was refreshed: an immediate duplicate is in-flight again
    assert await repo.claim("call", "c1") is False


async def test_release_allows_immediate_retry(session_maker):
    repo = DedupRepo(session_maker)
    assert await repo.claim("wa_message", "m1") is True
    await repo.release("wa_message", "m1")
    assert await repo.claim("wa_message", "m1") is True


async def test_reset_processing_keeps_done(session_maker):
    repo = DedupRepo(session_maker)
    await repo.claim("wa_message", "done-one")
    await repo.mark_done("wa_message", "done-one")
    await repo.claim("wa_message", "inflight-one")
    assert await repo.reset_processing() == 1
    assert await repo.claim("wa_message", "done-one") is False  # done survives
    assert await repo.claim("wa_message", "inflight-one") is True  # crash replay


async def test_kinds_are_independent(session_maker):
    repo = DedupRepo(session_maker)
    assert await repo.claim("wa_message", "same-key") is True
    assert await repo.claim("sse_event", "same-key") is True
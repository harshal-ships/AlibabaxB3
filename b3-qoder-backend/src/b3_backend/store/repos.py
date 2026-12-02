from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import Insert, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from b3_backend.store.models import (
    Dedup,
    Identity,
    Session,
    SessionUsage,
    SseCursor,
    ToolOutbox,
    UsageLedger,
)


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    # SQLite hands back naive datetimes; everything is stored as UTC.
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def _insert_ignore(
    session: AsyncSession,
    model: type[Dedup]
    | type[SseCursor]
    | type[Identity]
    | type[ToolOutbox]
    | type[UsageLedger]
    | type[SessionUsage],
    values: dict[str, object],
    index_elements: list[str],
) -> Insert:
    """INSERT ... ON CONFLICT DO NOTHING, portable across Postgres and SQLite."""
    dialect = session.sync_session.get_bind().dialect.name
    insert = pg_insert if dialect == "postgresql" else sqlite_insert
    return insert(model).values(**values).on_conflict_do_nothing(index_elements=index_elements)


class DedupRepo:
    """Exactly-once guard with processing leases. Works on Postgres and SQLite.

    claim(kind, key):
      - new key             -> insert status='processing', return True
      - existing 'done'     -> return False (the ONLY permanent skip)
      - 'processing', fresh -> return False (in flight elsewhere; the next
                               at-least-once redelivery retries it)
      - 'processing', stale -> reclaim the lease (CAS on updated_at), True

    Crash recovery: app startup calls reset_processing() -- in a single-process
    deployment every outstanding lease belongs to the dead process, so replay
    is immediate instead of waiting out stale_seconds. release() drops a lease
    after a handler failure so redelivery retries without the stale wait.
    mark_done() is called only after durable handling; the SSE cursor advances
    after that (locked fix #3 ordering).
    """

    def __init__(self, sessions: async_sessionmaker, *, stale_seconds: int = 300) -> None:
        self._sessions = sessions
        self._stale = timedelta(seconds=stale_seconds)

    async def claim(self, kind: str, key: str) -> bool:
        now = _utcnow()
        async with self._sessions() as session, session.begin():
            stmt = _insert_ignore(
                session,
                Dedup,
                {"kind": kind, "key": key, "status": "processing", "seen_at": now, "updated_at": now},
                ["kind", "key"],
            )
            result = await session.execute(stmt)
            if result.rowcount == 1:
                return True
            row = (
                await session.execute(select(Dedup).where(Dedup.kind == kind, Dedup.key == key))
            ).scalar_one()
            if row.status == "done":
                return False
            if now - _as_utc(row.updated_at) < self._stale:
                return False
            reclaimed = await session.execute(
                update(Dedup)
                .where(
                    Dedup.kind == kind,
                    Dedup.key == key,
                    Dedup.status == "processing",
                    Dedup.updated_at == row.updated_at,
                )
                .values(updated_at=now)
            )
            return reclaimed.rowcount == 1

    async def mark_done(self, kind: str, key: str) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(Dedup)
                .where(Dedup.kind == kind, Dedup.key == key)
                .values(status="done", updated_at=_utcnow())
            )

    async def release(self, kind: str, key: str) -> None:
        """Drop an in-flight lease (handler failed); next claim starts fresh."""
        async with self._sessions() as session, session.begin():
            await session.execute(
                delete(Dedup).where(
                    Dedup.kind == kind, Dedup.key == key, Dedup.status == "processing"
                )
            )

    async def reset_processing(self) -> int:
        """Startup crash recovery: clear all leases left by the dead process."""
        async with self._sessions() as session, session.begin():
            result = await session.execute(delete(Dedup).where(Dedup.status == "processing"))
            return result.rowcount


class CursorRepo:
    """Per-session SSE cursor. CAS advance keeps it monotonic under races.

    advance(expected=...) writes only if the stored cursor still equals the
    caller's last observed value (None = no cursor yet). A stale expected
    loses the race and writes nothing, so a late/replayed consumer can never
    rewind the cursor. Re-advancing to the same value is an idempotent success.
    """

    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions

    async def get(self, session_id: str) -> str | None:
        async with self._sessions() as session:
            result = await session.execute(
                select(SseCursor.last_event_id).where(SseCursor.session_id == session_id)
            )
            return result.scalar_one_or_none()

    async def advance(self, session_id: str, event_id: str, *, expected: str | None) -> bool:
        now = _utcnow()
        async with self._sessions() as session, session.begin():
            if expected is None:
                stmt = _insert_ignore(
                    session,
                    SseCursor,
                    {"session_id": session_id, "last_event_id": event_id, "updated_at": now},
                    ["session_id"],
                )
                result = await session.execute(stmt)
                return result.rowcount == 1
            result = await session.execute(
                update(SseCursor)
                .where(
                    SseCursor.session_id == session_id,
                    SseCursor.last_event_id == expected,
                )
                .values(last_event_id=event_id, updated_at=now)
            )
            return result.rowcount == 1


class MappingRepo:
    """identities + sessions. Rollover = archive old + insert new in ONE txn;
    partial unique index guarantees at most one active session per conversation."""

    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions

    async def get_identity_id(self, external_id: str) -> str | None:
        async with self._sessions() as session:
            result = await session.execute(
                select(Identity.identity_id).where(
                    Identity.external_id == external_id, Identity.deleted_at.is_(None)
                )
            )
            return result.scalar_one_or_none()

    async def save_identity(self, external_id: str, identity_id: str) -> None:
        async with self._sessions() as session, session.begin():
            stmt = _insert_ignore(
                session,
                Identity,
                {"external_id": external_id, "identity_id": identity_id},
                ["external_id"],
            )
            await session.execute(stmt)
            # Correct a stale mapping if the stored identity_id differs.
            await session.execute(
                update(Identity)
                .where(
                    Identity.external_id == external_id,
                    Identity.identity_id != identity_id,
                )
                .values(identity_id=identity_id)
            )
            # Re-creation after a soft delete revives the row (new Forward id).
            await session.execute(
                update(Identity)
                .where(
                    Identity.external_id == external_id,
                    Identity.deleted_at.is_not(None),
                )
                .values(deleted_at=None, enabled=True)
            )

    async def all_identity_ids(self) -> list[str]:
        async with self._sessions() as session:
            result = await session.execute(
                select(Identity.identity_id).where(Identity.deleted_at.is_(None))
            )
            return list(result.scalars())

    async def set_identity_enabled(self, identity_id: str, enabled: bool) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(Identity)
                .where(Identity.identity_id == identity_id)
                .values(enabled=enabled)
            )

    async def archive_identity_sessions(self, identity_id: str) -> None:
        """Forward /clear archives the user's sessions; mirror it locally."""
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(Session)
                .where(Session.identity_id == identity_id, Session.archived.is_(False))
                .values(archived=True)
            )

    async def soft_delete_identity(self, identity_id: str) -> None:
        """Forward DELETE keeps history; locally archive sessions + tombstone
        the mapping in ONE txn so the next message re-creates the identity."""
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(Session)
                .where(Session.identity_id == identity_id, Session.archived.is_(False))
                .values(archived=True)
            )
            await session.execute(
                update(Identity)
                .where(Identity.identity_id == identity_id)
                .values(deleted_at=_utcnow(), enabled=False)
            )

    async def get_active_session(self, conversation: str) -> Session | None:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(Session).where(
                        Session.conversation == conversation, Session.archived.is_(False)
                    )
                )
            ).scalar_one_or_none()
            if row is not None:
                row.last_turn_at = _as_utc(row.last_turn_at)
            return row

    async def save_session(
        self, session_id: str, identity_id: str, conversation: str
    ) -> None:
        now = _utcnow()
        async with self._sessions() as session, session.begin():
            session.add(
                Session(
                    session_id=session_id,
                    identity_id=identity_id,
                    conversation=conversation,
                    last_turn_at=now,
                    created_at=now,
                )
            )

    async def touch_session(self, session_id: str) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(Session)
                .where(Session.session_id == session_id)
                .values(last_turn_at=_utcnow())
            )

    async def rollover_session(
        self, old_session_id: str, new_session_id: str, identity_id: str, conversation: str
    ) -> None:
        """Archive old + insert new in ONE txn (partial unique index holds)."""
        now = _utcnow()
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(Session)
                .where(Session.session_id == old_session_id)
                .values(archived=True)
            )
            session.add(
                Session(
                    session_id=new_session_id,
                    identity_id=identity_id,
                    conversation=conversation,
                    last_turn_at=now,
                    created_at=now,
                )
            )


class OutboxRepo:
    """tool_outbox: claim by tool_event_id PK; result written before
    user.custom_tool_result is posted; posting is retry-safe.

    claim() inserts a 'pending' row if new and returns the stored row: a
    'done' row carries the durable result, so redelivery after a crash
    between action and post replays the POST, never the business action.
    """

    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions

    async def claim(self, tool_event_id: str, session_id: str, tool_name: str) -> ToolOutbox:
        now = _utcnow()
        async with self._sessions() as session, session.begin():
            stmt = _insert_ignore(
                session,
                ToolOutbox,
                {
                    "tool_event_id": tool_event_id,
                    "session_id": session_id,
                    "tool_name": tool_name,
                    "status": "pending",
                    "created_at": now,
                    "updated_at": now,
                },
                ["tool_event_id"],
            )
            await session.execute(stmt)
            return (
                await session.execute(
                    select(ToolOutbox).where(ToolOutbox.tool_event_id == tool_event_id)
                )
            ).scalar_one()

    async def complete(self, tool_event_id: str, result: dict) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                update(ToolOutbox)
                .where(ToolOutbox.tool_event_id == tool_event_id)
                .values(status="done", result=result, updated_at=_utcnow())
            )


class LedgerRepo:
    """usage_ledger (append, event_id PK dedup) + session_usage snapshots.

    §08 usage accounting: span.model_request_end increments are summed after
    deduplication by event ID; session.usage is cumulative, latest value used.
    Windowed reconciliation buckets recorded_at in Asia/Shanghai at query time
    (the caller converts the hour window to UTC before calling window_totals).
    """

    def __init__(self, sessions: async_sessionmaker) -> None:
        self._sessions = sessions

    async def record_increment(
        self,
        event_id: str,
        identity_id: str,
        session_id: str,
        credits: Decimal,
        recorded_at: datetime,
    ) -> bool:
        """Append one model-request increment; False = already recorded (dedup)."""
        async with self._sessions() as session, session.begin():
            stmt = _insert_ignore(
                session,
                UsageLedger,
                {
                    "event_id": event_id,
                    "identity_id": identity_id,
                    "session_id": session_id,
                    "credits": credits,
                    "recorded_at": recorded_at,
                    "created_at": _utcnow(),
                },
                ["event_id"],
            )
            result = await session.execute(stmt)
            return result.rowcount == 1

    async def snapshot_session(
        self, session_id: str, total_credits: Decimal, snapshot_at: datetime
    ) -> None:
        """Cumulative session.usage snapshot; an older snapshot never overwrites."""
        now = _utcnow()
        async with self._sessions() as session, session.begin():
            stmt = _insert_ignore(
                session,
                SessionUsage,
                {
                    "session_id": session_id,
                    "total_credits": total_credits,
                    "snapshot_at": snapshot_at,
                    "updated_at": now,
                },
                ["session_id"],
            )
            await session.execute(stmt)
            await session.execute(
                update(SessionUsage)
                .where(
                    SessionUsage.session_id == session_id,
                    SessionUsage.snapshot_at <= snapshot_at,
                )
                .values(total_credits=total_credits, snapshot_at=snapshot_at, updated_at=now)
            )

    async def window_totals(self, start: datetime, end: datetime) -> dict[str, Decimal]:
        """Ledger credits per Identity in [start, end) (UTC instants)."""
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(UsageLedger.identity_id, func.sum(UsageLedger.credits))
                    .where(UsageLedger.recorded_at >= start, UsageLedger.recorded_at < end)
                    .group_by(UsageLedger.identity_id)
                )
            ).all()
            return {identity_id: Decimal(str(total)) for identity_id, total in rows}

    async def session_totals_by_identity(self) -> dict[str, Decimal]:
        """Latest cumulative total_credits per Identity (snapshot cross-check)."""
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    select(Session.identity_id, func.sum(SessionUsage.total_credits))
                    .join(SessionUsage, SessionUsage.session_id == Session.session_id)
                    .group_by(Session.identity_id)
                )
            ).all()
            return {identity_id: Decimal(str(total)) for identity_id, total in rows}
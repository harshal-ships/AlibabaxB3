from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Identity(Base):
    __tablename__ = "identities"

    external_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    identity_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Soft delete: Forward keeps historical sessions/audit records; the local
    # row stays for FK integrity but stops resolving (a new message re-creates).
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        Index(
            "ix_sessions_lookup",
            "identity_id",
            "conversation",
            "archived",
            "last_turn_at",
        ),
        Index(
            "uq_sessions_active_conversation",
            "conversation",
            unique=True,
            postgresql_where=text("archived = false"),
            sqlite_where=text("archived = 0"),
        ),
    )

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    # No FK: identity rows are soft-deleted and re-created with a NEW Forward
    # identity_id; historical sessions must keep pointing at the old id.
    identity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    conversation: Mapped[str] = mapped_column(String(255), nullable=False)
    archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_turn_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Dedup(Base):
    __tablename__ = "dedup"
    __table_args__ = (
        CheckConstraint("status IN ('processing', 'done')", name="ck_dedup_status"),
    )

    kind: Mapped[str] = mapped_column(String(32), primary_key=True)
    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="processing")
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class SseCursor(Base):
    __tablename__ = "sse_cursors"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    last_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class ToolOutbox(Base):
    __tablename__ = "tool_outbox"

    tool_event_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class UsageLedger(Base):
    __tablename__ = "usage_ledger"

    event_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    identity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    credits: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SessionUsage(Base):
    __tablename__ = "session_usage"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    total_credits: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    snapshot_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow
    )


class IssuedToken(Base):
    """Token METADATA only -- never store the SAT string."""

    __tablename__ = "issued_tokens"

    auth_token_id: Mapped[str] = mapped_column(String(255), primary_key=True)
    identity_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
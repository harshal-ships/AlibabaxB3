"""initial schema: mapping, dedup, cursors, outbox, usage, token metadata

Revision ID: 0001
Revises:
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "identities",
        sa.Column("external_id", sa.String(255), primary_key=True),
        sa.Column("identity_id", sa.String(64), nullable=False, unique=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "sessions",
        sa.Column("session_id", sa.String(64), primary_key=True),
        sa.Column(
            "identity_id",
            sa.String(64),
            sa.ForeignKey("identities.identity_id"),
            nullable=False,
        ),
        sa.Column("conversation", sa.String(255), nullable=False),
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("last_turn_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_sessions_lookup",
        "sessions",
        ["identity_id", "conversation", "archived", "last_turn_at"],
    )
    op.create_index(
        "uq_sessions_active_conversation",
        "sessions",
        ["conversation"],
        unique=True,
        postgresql_where=sa.text("archived = false"),
        sqlite_where=sa.text("archived = 0"),
    )
    op.create_table(
        "dedup",
        sa.Column("kind", sa.String(32), primary_key=True),
        sa.Column("key", sa.String(255), primary_key=True),
        sa.Column(
            "status", sa.String(16), nullable=False, server_default=sa.text("'processing'")
        ),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('processing', 'done')", name="ck_dedup_status"),
    )
    op.create_table(
        "sse_cursors",
        sa.Column("session_id", sa.String(64), primary_key=True),
        sa.Column("last_event_id", sa.String(255), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "tool_outbox",
        sa.Column("tool_event_id", sa.String(255), primary_key=True),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("tool_name", sa.String(128), nullable=False),
        sa.Column(
            "status", sa.String(16), nullable=False, server_default=sa.text("'pending'")
        ),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "usage_ledger",
        sa.Column("event_id", sa.String(255), primary_key=True),
        sa.Column("identity_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("credits", sa.Numeric(12, 2), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_usage_ledger_identity_id", "usage_ledger", ["identity_id"])
    op.create_index("ix_usage_ledger_session_id", "usage_ledger", ["session_id"])
    op.create_table(
        "session_usage",
        sa.Column("session_id", sa.String(64), primary_key=True),
        sa.Column("total_credits", sa.Numeric(12, 2), nullable=False),
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "issued_tokens",
        sa.Column("auth_token_id", sa.String(255), primary_key=True),
        sa.Column("identity_id", sa.String(64), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_issued_tokens_identity_id", "issued_tokens", ["identity_id"])


def downgrade() -> None:
    op.drop_index("ix_issued_tokens_identity_id", table_name="issued_tokens")
    op.drop_table("issued_tokens")
    op.drop_table("session_usage")
    op.drop_index("ix_usage_ledger_session_id", table_name="usage_ledger")
    op.drop_index("ix_usage_ledger_identity_id", table_name="usage_ledger")
    op.drop_table("usage_ledger")
    op.drop_table("tool_outbox")
    op.drop_table("sse_cursors")
    op.drop_table("dedup")
    op.drop_index("uq_sessions_active_conversation", table_name="sessions")
    op.drop_index("ix_sessions_lookup", table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("identities")
"""identity soft delete + drop sessions->identities FK (M5 lifecycle)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-02
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "identities", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)
    )
    # Historical sessions keep the OLD identity_id after a delete + re-create,
    # so the referential link must not be enforced.
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint("sessions_identity_id_fkey", "sessions", type_="foreignkey")
        op.create_index("ix_sessions_identity_id", "sessions", ["identity_id"])
    else:
        # SQLite: batch recreate without the (unnamed, unenforced) FK. The
        # naming convention lets batch mode name the reflected constraint.
        # After a SQLite downgrade the FK is not restored, so drop only if present.
        convention = {"fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"}
        with op.batch_alter_table("sessions", naming_convention=convention) as batch:
            if sa.inspect(op.get_bind()).get_foreign_keys("sessions"):
                batch.drop_constraint("fk_sessions_identity_id_identities", type_="foreignkey")
            batch.create_index("ix_sessions_identity_id", ["identity_id"])


def downgrade() -> None:
    op.drop_index("ix_sessions_identity_id", table_name="sessions")
    if op.get_bind().dialect.name == "postgresql":
        op.create_foreign_key(
            "sessions_identity_id_fkey",
            "sessions",
            "identities",
            ["identity_id"],
            ["identity_id"],
        )
    op.drop_column("identities", "deleted_at")
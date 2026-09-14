"""`panic_alerts` — FR-M11-07, closes another part of D24.

The sixth of the ERD's seven missing entities. The row is written **before** the
incident it raises and keeps its own timestamp and position: the incident is the
*response*, which gets dismissed, reopened and eventually aged out, while this is
the *fact that a guard called for help*, which should outlive all of that.

Revision ID: 011
Revises: 010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "011"
down_revision: str | None = "010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SOURCE_VALUES = ("MOBILE", "WEB")
# `create_type=False`, for the reason migration 010 records: `create_table`
# auto-creates any enum it references, and creating it explicitly as well is a
# `DuplicateObjectError` inside a single run that `checkfirst` never sees.
SOURCE = postgresql.ENUM(*SOURCE_VALUES, name="panicsource", create_type=False)


def upgrade() -> None:
    postgresql.ENUM(*SOURCE_VALUES, name="panicsource").create(op.get_bind(), checkfirst=True)

    op.create_table(
        "panic_alerts",
        sa.Column(
            "panic_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "incident_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("incidents.incident_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column("source", SOURCE, nullable=False, server_default="MOBILE"),
        sa.Column("client_action_id", sa.String(255), nullable=True, unique=True),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_panic_alerts_user_ts", "panic_alerts", ["user_id", sa.text("ts DESC")])


def downgrade() -> None:
    op.drop_index("ix_panic_alerts_user_ts", table_name="panic_alerts")
    op.drop_table("panic_alerts")
    postgresql.ENUM(name="panicsource").drop(op.get_bind(), checkfirst=True)

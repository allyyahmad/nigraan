"""The `notifications` table — FR-M06-09/10/11, closes part of D24.

One of the seven ERD entities (SRS_v2 §7.1) that had never been created, and the
one FR-M06-10's idempotent replay depends on: `idempotency_key` is unique, so a
replay racing another worker is refused by Postgres rather than by a
check-then-act nobody can make atomic.

`LAN_SOCKET` is in the channel enum and not in the ERD. §7.1 lists
`FCM|SMS|WHATSAPP|EMAIL`; BDR-009 later made the authenticated LAN Socket.IO
connection the **primary** dispatch channel with FCM demoted to secondary
(FR-M06-09a). The channel that actually carries a dispatch on site has to be
representable, or the record claims an FCM delivery that went over the LAN.

Revision ID: 010
Revises: 009
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "010"
down_revision: str | None = "009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHANNEL_VALUES = ("LAN_SOCKET", "FCM", "SMS", "WHATSAPP", "EMAIL")
STATUS_VALUES = ("QUEUED", "SENT", "DELIVERED", "FAILED", "UNCONFIGURED")

# **`create_type=False` on the column definitions, and it is not optional.**
# `op.create_table` auto-creates any enum type it references, so a migration
# that *also* creates the type explicitly issues `CREATE TYPE` twice and dies on
# `DuplicateObjectError` — inside one run, so `checkfirst` never sees it. The
# types are created once, below, where `checkfirst` can do its job on a re-run.
CHANNEL = postgresql.ENUM(*CHANNEL_VALUES, name="notificationchannel", create_type=False)
STATUS = postgresql.ENUM(*STATUS_VALUES, name="notificationstatus", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    postgresql.ENUM(*CHANNEL_VALUES, name="notificationchannel").create(bind, checkfirst=True)
    postgresql.ENUM(*STATUS_VALUES, name="notificationstatus").create(bind, checkfirst=True)

    op.create_table(
        "notifications",
        sa.Column(
            "notif_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "incident_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("incidents.incident_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("channel", CHANNEL, nullable=False),
        sa.Column("recipient", sa.String(512), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False, unique=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("status", STATUS, nullable=False, server_default="QUEUED"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.String(512), nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_notifications_incident", "notifications", ["incident_id"])
    op.create_index(
        "ix_notifications_pending",
        "notifications",
        ["queued_at"],
        postgresql_where=sa.text("status = 'QUEUED'"),
    )


def downgrade() -> None:
    op.drop_index("ix_notifications_pending", table_name="notifications")
    op.drop_index("ix_notifications_incident", table_name="notifications")
    op.drop_table("notifications")
    bind = op.get_bind()
    postgresql.ENUM(name="notificationstatus").drop(bind, checkfirst=True)
    postgresql.ENUM(name="notificationchannel").drop(bind, checkfirst=True)

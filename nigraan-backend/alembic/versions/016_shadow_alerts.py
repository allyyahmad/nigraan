"""`shadow_alerts` — FR-M10-07's shadow-alert table, task 5.8.

> Support a **shadow mode** in which the pipeline runs and logs every candidate
> alert to `gatekeeper_metrics` **and a shadow-alert table** without creating
> incidents or notifying anyone. This is how SC-9 is measured during the pilot
> dry-run week without requiring additional footage to be recorded.

**Shadow mode already existed and logged to stdout.** The pipeline has had a
`--shadow` path since Phase 3; it counted frames into `gatekeeper_metrics` and
wrote one `log.info` per suppressed alert. That is enough to see the mechanism
working and **not enough to measure anything**: SC-9 is *"≤ 2 unverified alerts
per camera per 8-hour shift"*, which is a rate over a population, and a rate
cannot be computed from log lines that rotate.

**Deliberately not an `incidents` row with a flag.** The tempting design is a
boolean on `incidents`, and it is wrong twice over: every query in the system
would need to learn to exclude shadow rows — the operator list, the analytics
funnel, the assistant's eight templates, the export's three sources — and each
one that forgot would leak a suppressed alert into somebody's evidence. A
separate table cannot be forgotten, because nothing joins to it by accident.

**No evidence, no notification, no state machine.** A shadow alert is a record
that the pipeline *would have* raised something. It has no lifecycle, nobody
acknowledges it, and it points at no clip: FR-M10-07's whole purpose is to
measure the alert rate without the estate paying for the alerts.

Revision ID: 016
Revises: 015
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "016"
down_revision: str | None = "015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shadow_alerts",
        sa.Column(
            "shadow_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("camera_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("zone_id", postgresql.UUID(as_uuid=True), nullable=True),
        # What the incident *would* have been. Stored as plain strings rather
        # than the `crimeclass`/`incidentsource` enums on purpose: a shadow run
        # exists to try configurations that are not live, and a candidate class
        # the current enum has no value for must still be recordable. A
        # migration to add an enum value should never be what blocks an
        # experiment.
        sa.Column("crime_class", sa.String(length=32), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("priority", sa.String(length=16), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        # Which configuration produced it. **This is what makes shadow mode
        # worth running**: two candidate configs over the same footage are
        # comparable only if each alert says which one raised it.
        sa.Column("config_label", sa.String(length=64), nullable=True),
        sa.Column("correlation_id", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("shadow_id"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.camera_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["zone_id"], ["zones.zone_id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_shadow_alerts_confidence",
        ),
    )
    # SC-9 is a rate per camera per shift, so every query starts by slicing one
    # camera's alerts over a time range.
    op.create_index(
        "ix_shadow_alerts_camera_time",
        "shadow_alerts",
        ["camera_id", sa.text("detected_at DESC")],
    )
    op.create_index("ix_shadow_alerts_time", "shadow_alerts", [sa.text("detected_at DESC")])
    op.create_index("ix_shadow_alerts_config", "shadow_alerts", ["config_label"])


def downgrade() -> None:
    op.drop_index("ix_shadow_alerts_config", table_name="shadow_alerts")
    op.drop_index("ix_shadow_alerts_time", table_name="shadow_alerts")
    op.drop_index("ix_shadow_alerts_camera_time", table_name="shadow_alerts")
    op.drop_table("shadow_alerts")

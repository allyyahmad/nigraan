"""New tables — zones, coverage gaps, gatekeeper metrics, missed detections, evidence

Revision ID: 002
Revises: 001
Create Date: 2026-08-16

Closes **D10, D11, D16, D17** and the Phase-1 part of **D24**.

This migration is **additive only**: `CREATE TYPE` and `CREATE TABLE`, nothing
else. It touches no existing table, so it cannot lose data and its downgrade is
a clean drop. The alterations to `users`, `cameras`, `incidents` and
`incident_events` are deliberately kept out of it and live in `003`, which can
fail or be reverted without taking these tables with it.

**Enum handling.** Two of the columns below reuse types that `001` already
created — `incidentpriority` and `crimeclass`. They are declared with
`create_type=False` and are **not** `.create()`d. Getting this wrong is how
`001` came to be broken for months: a second `CREATE TYPE` aborts the whole
migration, and because Postgres DDL is transactional the rollback leaves an
empty database with no explanation. `alembic revision --autogenerate` does not
add the flag for you.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# ── Types created here ────────────────────────────────────────────────────────
gapcause = postgresql.ENUM(
    "OFFLINE", "DEGRADED", "DISABLED", name="gapcause", create_type=False
)
gatekeeperstage = postgresql.ENUM(
    "FRAME_SKIP",
    "MOTION",
    "PERSON",
    "CHAOS",
    "TIER1",
    "TIER2",
    name="gatekeeperstage",
    create_type=False,
)

# ── Types created by 001 and only referenced here ─────────────────────────────
# Never .create()d in this file.
incidentpriority = postgresql.ENUM(
    "CRITICAL", "HIGH", "MEDIUM", "LOW", name="incidentpriority", create_type=False
)
crimeclass = postgresql.ENUM(
    "Fighting",
    "Assault",
    "Robbery",
    "Shooting",
    "Intrusion",
    name="crimeclass",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    gapcause.create(bind, checkfirst=True)
    gatekeeperstage.create(bind, checkfirst=True)

    # ── zones (D10) ───────────────────────────────────────────────────────────
    # polygon is [[x, y], ...] normalised to 0.0-1.0, not pixels: FR-M02-03
    # permits sub-stream ingestion at a different resolution, and a pixel
    # polygon would silently describe a different region after such a switch.
    #
    # active_schedule is a JSON array of {days, start_time, end_time}. The ERD
    # and §7.4 both model the schedule as a column, not a `zone_schedules`
    # table — it is only ever read whole, alongside its zone.
    op.create_table(
        "zones",
        sa.Column(
            "zone_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("polygon", postgresql.JSONB, nullable=False),
        sa.Column("active_schedule", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("default_priority", incidentpriority, nullable=False, server_default="MEDIUM"),
        sa.Column("is_guard_zone", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    # ── coverage_gaps (D16) ───────────────────────────────────────────────────
    # gap_end NULL means the gap is still open.
    op.create_table(
        "coverage_gaps",
        sa.Column(
            "gap_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("camera_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("gap_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gap_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cause", gapcause, nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.camera_id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_coverage_gaps_camera_start",
        "coverage_gaps",
        ["camera_id", sa.literal_column("gap_start DESC")],
    )

    # ── gatekeeper_metrics (D11) ──────────────────────────────────────────────
    op.create_table(
        "gatekeeper_metrics",
        sa.Column(
            "metric_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("camera_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("bucket_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stage", gatekeeperstage, nullable=False),
        sa.Column("frames_in", sa.Integer, nullable=False, server_default="0"),
        sa.Column("frames_passed", sa.Integer, nullable=False, server_default="0"),
        sa.Column("shadow_mode", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.camera_id"], ondelete="CASCADE"),
    )
    # SRS_v2 §7.4 — mandatory.
    op.create_index(
        "ix_gatekeeper_metrics_camera_bucket",
        "gatekeeper_metrics",
        ["camera_id", sa.literal_column("bucket_start DESC")],
    )

    # ── missed_detections (D11) ───────────────────────────────────────────────
    # user_id is RESTRICT, not CASCADE: deactivating an operator must not delete
    # the positive training examples they contributed.
    op.create_table(
        "missed_detections",
        sa.Column(
            "missed_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("camera_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("crime_class", crimeclass, nullable=False),
        sa.Column("clip_url", sa.String(1024), nullable=True),
        sa.Column("exported", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column(
            "reported_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.camera_id"], ondelete="CASCADE"),
    )
    # SRS_v2 §7.4 — mandatory. Boolean first: the export's only query is
    # "not yet exported, oldest first".
    op.create_index(
        "ix_missed_detections_exported_ts", "missed_detections", ["exported", "event_ts"]
    )

    # ── evidence_records (D17, D24) ───────────────────────────────────────────
    # The blurred copy and the original are separate objects and both are kept.
    # An earlier design stored only the blurred copy while still offering an
    # audited unmask, which then had nothing to return.
    op.create_table(
        "evidence_records",
        sa.Column(
            "evidence_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("incident_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("clip_url", sa.String(1024), nullable=True),
        sa.Column("keyframe_urls", postgresql.JSONB, nullable=True),
        sa.Column("original_clip_url", sa.String(1024), nullable=True),
        sa.Column("original_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("event_onset_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_blurred", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("is_partial", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="CASCADE"),
    )
    op.create_index("ix_evidence_records_incident", "evidence_records", ["incident_id"])
    op.create_index(
        "ix_evidence_records_original_expiry", "evidence_records", ["original_expires_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_evidence_records_original_expiry", table_name="evidence_records")
    op.drop_index("ix_evidence_records_incident", table_name="evidence_records")
    op.drop_table("evidence_records")

    op.drop_index("ix_missed_detections_exported_ts", table_name="missed_detections")
    op.drop_table("missed_detections")

    op.drop_index("ix_gatekeeper_metrics_camera_bucket", table_name="gatekeeper_metrics")
    op.drop_table("gatekeeper_metrics")

    op.drop_index("ix_coverage_gaps_camera_start", table_name="coverage_gaps")
    op.drop_table("coverage_gaps")

    op.drop_table("zones")

    # Only the types this migration created. `incidentpriority` and
    # `crimeclass` belong to 001 and are still in use by `incidents`.
    bind = op.get_bind()
    gatekeeperstage.drop(bind, checkfirst=True)
    gapcause.drop(bind, checkfirst=True)

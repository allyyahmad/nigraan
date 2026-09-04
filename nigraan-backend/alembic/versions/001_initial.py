"""Initial schema — users, audit_logs, cameras, incidents, incident_events

Revision ID: 001
Revises:
Create Date: 2026-05-06 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

# revision identifiers
revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Enable pgcrypto for gen_random_uuid() ──────────────────────────────
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # ── Enums ──────────────────────────────────────────────────────────────
    #
    # Each type is created once, here, and every column below references the
    # object created here rather than re-declaring the values inline.
    #
    # `create_type=False` is what makes that work and is not optional. A
    # column type left at the default emits its own `CREATE TYPE` when its
    # table is built, so the second reference to an enum aborted the migration
    # with `type "userrole" already exists` — and because Postgres DDL is
    # transactional, the whole thing rolled back, leaving a database with no
    # tables and no obvious explanation.
    #
    # `checkfirst=True` on the explicit .create() calls keeps the migration
    # re-runnable against a database that already holds some of the types.
    userrole = postgresql.ENUM(
        "OPERATOR",
        "SECURITY_COMMAND",
        "FIELD_GUARD",
        "ADMIN",
        "SOCIETY_MANAGER",
        name="userrole",
        create_type=False,
    )
    userrole.create(op.get_bind(), checkfirst=True)

    camerastatus = postgresql.ENUM(
        "HEALTHY", "DEGRADED", "OFFLINE", name="camerastatus", create_type=False
    )
    camerastatus.create(op.get_bind(), checkfirst=True)

    crimeclass = postgresql.ENUM(
        "Fighting",
        "Assault",
        "Robbery",
        "Shooting",
        "Intrusion",
        name="crimeclass",
        create_type=False,
    )
    crimeclass.create(op.get_bind(), checkfirst=True)

    incidentpriority = postgresql.ENUM(
        "CRITICAL", "HIGH", "MEDIUM", "LOW", name="incidentpriority", create_type=False
    )
    incidentpriority.create(op.get_bind(), checkfirst=True)

    incidentstatus = postgresql.ENUM(
        "DETECTED",
        "PENDING_VERIFICATION",
        "VERIFIED",
        "DISPATCHED",
        "ACKNOWLEDGED",
        "ON_SCENE",
        "RESOLVED",
        "DISMISSED",
        name="incidentstatus",
        create_type=False,
    )
    incidentstatus.create(op.get_bind(), checkfirst=True)

    # ── users ──────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", userrole, nullable=False),
        sa.Column("full_name", sa.String(255), nullable=False),
        sa.Column("badge_number", sa.String(64), nullable=True),
        sa.Column("fcm_token", sa.String(512), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("failed_attempts", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # ── audit_logs ─────────────────────────────────────────────────────────
    op.create_table(
        "audit_logs",
        sa.Column(
            "log_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(128), nullable=False),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column(
            "ts",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.PrimaryKeyConstraint("log_id"),
    )
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_ts", "audit_logs", ["ts"])

    # ── cameras ────────────────────────────────────────────────────────────
    op.create_table(
        "cameras",
        sa.Column(
            "camera_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("rtsp_url_encrypted", sa.String(1024), nullable=False),
        sa.Column("gps_lat", sa.Float(), nullable=False),
        sa.Column("gps_lng", sa.Float(), nullable=False),
        sa.Column("zone_id", sa.String(128), nullable=True),
        sa.Column("frame_skip", sa.Integer(), nullable=False, server_default=sa.text("3")),
        sa.Column(
            "status",
            camerastatus,
            nullable=False,
            server_default="HEALTHY",
        ),
        sa.Column("last_heartbeat", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_ptz_capable", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("camera_id"),
    )

    # ── incidents ──────────────────────────────────────────────────────────
    op.create_table(
        "incidents",
        sa.Column(
            "incident_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "crime_class",
            crimeclass,
            nullable=False,
        ),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("weapon_present", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("camera_id", sa.String(255), nullable=False),
        sa.Column("detection_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "priority",
            incidentpriority,
            nullable=False,
        ),
        sa.Column(
            "status",
            incidentstatus,
            nullable=False,
            server_default="DETECTED",
        ),
        sa.Column(
            "operator_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "guard_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notification_failed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("dismiss_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("incident_id"),
    )
    op.create_index("ix_incidents_camera_id", "incidents", ["camera_id"])
    op.create_index("ix_incidents_detection_time", "incidents", ["detection_time"])
    op.create_index("ix_incidents_status", "incidents", ["status"])

    # ── incident_events ────────────────────────────────────────────────────
    op.create_table(
        "incident_events",
        sa.Column(
            "event_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "incident_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("incidents.incident_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("actor_role", sa.String(64), nullable=False),
        sa.Column(
            "ts",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("prev_status", sa.String(64), nullable=True),
        sa.Column("new_status", sa.String(64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index("ix_incident_events_incident_id", "incident_events", ["incident_id"])
    op.create_index("ix_incident_events_ts", "incident_events", ["ts"])


def downgrade() -> None:
    op.drop_table("incident_events")
    op.drop_table("incidents")
    op.drop_table("cameras")
    op.drop_table("audit_logs")
    op.drop_table("users")

    # Drop enums
    for name in ["incidentstatus", "incidentpriority", "crimeclass", "camerastatus", "userrole"]:
        op.execute(f"DROP TYPE IF EXISTS {name}")

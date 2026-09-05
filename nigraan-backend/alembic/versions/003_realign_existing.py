"""Realign users, cameras, incidents and incident_events to the v2.1 ERD

Revision ID: 003
Revises: 002
Create Date: 2026-08-16

Closes **D1–D9, D15, D18, D19**.

Unlike `002`, everything here alters a live table: renames, type conversions
and drops. Each is capable of destroying data if it is wrong, which is why it
is a separate revision — `003` can be reverted without taking `002`'s new
tables with it.

**On the two type conversions.** `incidents.camera_id` and `cameras.zone_id`
are currently free-text columns holding no referential guarantee. Converting
them uses `USING col::uuid`, which **fails loudly** on any value that is not a
UUID, and the foreign keys added afterwards fail on any value that is not a real
row. That is the correct behaviour: this schema has never been deployed, both
tables are empty, and a migration that silently discarded unconvertible rows
would be worse than one that stops. On a populated database this needs a data
migration in front of it.

**On `dismiss_reason`.** It is dropped, not converted. Free text cannot be
mechanically mapped onto the bounded set FR-M07-06 specifies, and the whole
reason for the bounded set is that free text cannot drive the active-learning
export.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


CRIMECLASS_V1 = ("Fighting", "Assault", "Robbery", "Shooting", "Intrusion")
CRIMECLASS_ADDED = ("UNCLASSIFIED", "CAMERA_OFFLINE")

incidentsource = postgresql.ENUM(
    "MODEL", "ZONE_RULE", "PANIC", "SYSTEM", name="incidentsource", create_type=False
)
dismissalreason = postgresql.ENUM(
    "FRIENDS_PLAYFUL",
    "CAMERA_ARTEFACT",
    "ANIMAL_VEHICLE",
    "LOW_VIDEO_QUALITY",
    "OTHER",
    name="dismissalreason",
    create_type=False,
)
guardoutcome = postgresql.ENUM(
    "REAL_INCIDENT",
    "NOTHING_FOUND",
    "ALREADY_RESOLVED",
    name="guardoutcome",
    create_type=False,
)
language = postgresql.ENUM("EN", "UR", name="language", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    incidentsource.create(bind, checkfirst=True)
    dismissalreason.create(bind, checkfirst=True)
    guardoutcome.create(bind, checkfirst=True)
    language.create(bind, checkfirst=True)

    # ── D18: crimeclass gains two system sentinels ────────────────────────────
    # UNCLASSIFIED is what an incident gets when Tier-2 fails to name a class
    # (FR-M03-17); CAMERA_OFFLINE is a camera-loss security event
    # (FR-M02-04a). Neither is a learned class — the classifier still has four.
    #
    # ADD VALUE runs inside a transaction on PostgreSQL 12+, but the new label
    # cannot be *used* until this transaction commits. Nothing below uses them.
    for value in CRIMECLASS_ADDED:
        op.execute(f"ALTER TYPE crimeclass ADD VALUE IF NOT EXISTS '{value}'")

    # ── users (D9) ────────────────────────────────────────────────────────────
    # BO-7: the guard app ships Urdu. Language is a property of the person, not
    # of the device, so a guard who signs in on a replacement handset keeps it.
    op.add_column(
        "users",
        sa.Column("language", language, nullable=False, server_default="EN"),
    )

    # ── cameras (D7, D8) ──────────────────────────────────────────────────────
    # BDR-006 removed PTZ auto-tracking: moving a camera invalidates the MOG2
    # background model, blinding the very stage that decides what to look at.
    op.drop_column("cameras", "is_ptz_capable")
    op.add_column(
        "cameras",
        sa.Column("prefer_substream", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.execute("ALTER TABLE cameras ALTER COLUMN zone_id TYPE uuid USING zone_id::uuid")
    op.create_foreign_key(
        "fk_cameras_zone_id", "cameras", "zones", ["zone_id"], ["zone_id"], ondelete="SET NULL"
    )

    # ── incidents ─────────────────────────────────────────────────────────────
    # D1 — a weapon is a *signal* that raises an existing alert's priority by
    # one level (BDR-007), never a fact that raises an alert on its own. The
    # old name invited the second reading.
    op.alter_column("incidents", "weapon_present", new_column_name="weapon_signal")

    # D5 — a real foreign key, not a loose string.
    op.execute("ALTER TABLE incidents ALTER COLUMN camera_id TYPE uuid USING camera_id::uuid")
    op.create_foreign_key(
        "fk_incidents_camera_id",
        "incidents",
        "cameras",
        ["camera_id"],
        ["camera_id"],
        ondelete="RESTRICT",
    )

    # D2/D19 — without `source` nothing can distinguish a rule-raised Intrusion
    # from a model detection (BDR-003). Added with a default so existing rows
    # backfill, then the default is dropped: every future insert must say where
    # the incident came from rather than inheriting a guess.
    op.add_column(
        "incidents",
        sa.Column("source", incidentsource, nullable=False, server_default="MODEL"),
    )
    op.alter_column("incidents", "source", server_default=None)

    # D3
    op.add_column("incidents", sa.Column("zone_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_incidents_zone_id", "incidents", "zones", ["zone_id"], ["zone_id"], ondelete="SET NULL"
    )
    op.add_column("incidents", sa.Column("guard_outcome", guardoutcome, nullable=True))
    op.add_column("incidents", sa.Column("correlation_id", sa.String(64), nullable=True))

    # D4 — see the module docstring on why this is a drop, not a conversion.
    op.drop_column("incidents", "dismiss_reason")
    op.add_column("incidents", sa.Column("dismissal_reason", dismissalreason, nullable=True))

    # D15 — routing and lifecycle state introduced by BDR-008 and the review
    # passes that followed it.
    op.add_column(
        "incidents",
        sa.Column("auto_verified", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "incidents", sa.Column("is_stale", sa.Boolean, nullable=False, server_default=sa.false())
    )
    op.add_column(
        "incidents",
        sa.Column("unassignable", sa.Boolean, nullable=False, server_default=sa.false()),
    )
    op.add_column("incidents", sa.Column("contributing_sources", postgresql.JSONB, nullable=True))
    op.add_column("incidents", sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True))
    # The first anomalous sample of the escalating run. Evidence anchors to
    # this, not to incident creation, which lags the event by several seconds
    # (FR-M03-05a).
    op.add_column(
        "incidents", sa.Column("event_onset_time", sa.DateTime(timezone=True), nullable=True)
    )

    # ── incident_events (D6) ──────────────────────────────────────────────────
    # The mobile offline queue already sends `client_action_id`; the server has
    # been discarding it, so a transition whose response was lost gets applied
    # twice on flush. The partial unique index is what actually prevents that —
    # the column alone would only document the intent.
    op.add_column("incident_events", sa.Column("client_action_id", sa.String(64), nullable=True))
    op.add_column("incident_events", sa.Column("correlation_id", sa.String(64), nullable=True))
    op.create_index(
        "uq_incident_events_client_action",
        "incident_events",
        ["incident_id", "client_action_id"],
        unique=True,
        postgresql_where=sa.text("client_action_id IS NOT NULL"),
    )

    # ── Indexes (SRS_v2 §7.4) ─────────────────────────────────────────────────
    # The three single-column indexes 001 created are prefixes of the composites
    # §7.4 specifies, so they are redundant once these exist — a leading-column
    # lookup uses the composite. `ix_incidents_detection_time` is kept: it is
    # the standalone `(detection_time DESC)` entry, and for a single-column
    # btree the stored direction does not matter because Postgres scans
    # backwards at the same cost.
    op.drop_index("ix_incidents_camera_id", table_name="incidents")
    op.drop_index("ix_incidents_status", table_name="incidents")
    op.drop_index("ix_incident_events_incident_id", table_name="incident_events")

    op.create_index("ix_incidents_status_priority", "incidents", ["status", "priority"])
    op.create_index(
        "ix_incidents_camera_detection",
        "incidents",
        ["camera_id", sa.literal_column("detection_time DESC")],
    )
    op.create_index(
        "ix_incidents_zone_detection",
        "incidents",
        ["zone_id", sa.literal_column("detection_time DESC")],
    )
    op.create_index("ix_incident_events_incident_ts", "incident_events", ["incident_id", "ts"])


def downgrade() -> None:
    op.drop_index("ix_incident_events_incident_ts", table_name="incident_events")
    op.drop_index("ix_incidents_zone_detection", table_name="incidents")
    op.drop_index("ix_incidents_camera_detection", table_name="incidents")
    op.drop_index("ix_incidents_status_priority", table_name="incidents")
    op.create_index("ix_incident_events_incident_id", "incident_events", ["incident_id"])
    op.create_index("ix_incidents_status", "incidents", ["status"])
    op.create_index("ix_incidents_camera_id", "incidents", ["camera_id"])

    op.drop_index("uq_incident_events_client_action", table_name="incident_events")
    op.drop_column("incident_events", "correlation_id")
    op.drop_column("incident_events", "client_action_id")

    op.drop_column("incidents", "event_onset_time")
    op.drop_column("incidents", "reopened_at")
    op.drop_column("incidents", "contributing_sources")
    op.drop_column("incidents", "unassignable")
    op.drop_column("incidents", "is_stale")
    op.drop_column("incidents", "auto_verified")

    op.drop_column("incidents", "dismissal_reason")
    op.add_column("incidents", sa.Column("dismiss_reason", sa.Text, nullable=True))

    op.drop_column("incidents", "correlation_id")
    op.drop_column("incidents", "guard_outcome")
    op.drop_constraint("fk_incidents_zone_id", "incidents", type_="foreignkey")
    op.drop_column("incidents", "zone_id")
    op.drop_column("incidents", "source")

    op.drop_constraint("fk_incidents_camera_id", "incidents", type_="foreignkey")
    op.execute("ALTER TABLE incidents ALTER COLUMN camera_id TYPE varchar(255) USING camera_id::text")
    op.alter_column("incidents", "weapon_signal", new_column_name="weapon_present")

    op.drop_constraint("fk_cameras_zone_id", "cameras", type_="foreignkey")
    op.execute("ALTER TABLE cameras ALTER COLUMN zone_id TYPE varchar(128) USING zone_id::text")
    op.drop_column("cameras", "prefer_substream")
    op.add_column(
        "cameras",
        sa.Column("is_ptz_capable", sa.Boolean, nullable=False, server_default=sa.false()),
    )

    op.drop_column("users", "language")

    # ── Reversing D18 ─────────────────────────────────────────────────────────
    # Postgres has no `ALTER TYPE ... DROP VALUE`, so the only way to shrink an
    # enum is to build a new type and swap every column over. This fails, by
    # design, if any row actually uses UNCLASSIFIED or CAMERA_OFFLINE: those
    # rows have no representation in the narrower type, and silently rewriting
    # them to some other class would corrupt the training data the export
    # reads. Both columns are converted, because `missed_detections` still
    # exists at this point — 002's downgrade runs after this one.
    op.execute("ALTER TYPE crimeclass RENAME TO crimeclass_old")
    op.execute("CREATE TYPE crimeclass AS ENUM " + str(CRIMECLASS_V1))
    op.execute(
        "ALTER TABLE incidents ALTER COLUMN crime_class TYPE crimeclass "
        "USING crime_class::text::crimeclass"
    )
    op.execute(
        "ALTER TABLE missed_detections ALTER COLUMN crime_class TYPE crimeclass "
        "USING crime_class::text::crimeclass"
    )
    op.execute("DROP TYPE crimeclass_old")

    bind = op.get_bind()
    language.drop(bind, checkfirst=True)
    guardoutcome.drop(bind, checkfirst=True)
    dismissalreason.drop(bind, checkfirst=True)
    incidentsource.drop(bind, checkfirst=True)

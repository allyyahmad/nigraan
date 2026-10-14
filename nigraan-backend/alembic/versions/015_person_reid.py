"""`persons` and `person_sightings` — M04's schema, task 5.10.

**These were recorded as done and never existed.** Drift item **D24** tracked
seven ERD entities the build was missing and was closed at 3.37, whose log entry
called `assistant_queries` *"the seventh and last"*. Four of the seven existed.
`persons`, `person_sightings` and `model_evaluations` had no model file, no
migration and no table, and `incidents.person_id` was absent — found on
2026-09-16 by checking this task's premises before starting it, and recorded at
3.47. This migration supplies M04's three.

**No embedding column, and that is FR-M04-03 rather than an omission.** The
128-dimensional OSNet vectors live in a Redis-backed index with cosine search
and bounded retention; the requirement is explicit that *"a dedicated
vector-database module is NOT required at this data volume"*. Postgres holds the
*sightings* — where and when a person was seen — which is what a trail is drawn
from and what survives the index expiring. The ERD agrees: `PERSON_SIGHTING` has
`bbox`, `cosine_score` and `is_new_identity`, and no vector.

Somebody will eventually want to add one here, so the reason is written down:
an embedding in Postgres would outlive the 90-day purge FR-M04-09 mandates, and
FR-M04-07's *"zero face vectors stored"* audit is easier to hold when there is
exactly one place vectors can be.

**`ON DELETE` is chosen per relationship, not uniformly.** A purge under
FR-M04-09 deletes a person; it must not delete the incidents that person was
linked to, so `incidents.person_id` is `SET NULL`. A sighting, by contrast, has
no meaning without its person, so those cascade.

Revision ID: 015
Revises: 014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "015"
down_revision: str | None = "014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "persons",
        sa.Column(
            "person_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        # An identity's window. `last_seen` is what FR-M04-09's purge reads, so
        # it is maintained on every sighting rather than derived at query time.
        sa.Column("first_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("person_id"),
        # A person cannot have been last seen before they were first seen. Cheap
        # to state, and it catches a clock or ordering bug at the write rather
        # than as an inexplicable empty trail weeks later.
        sa.CheckConstraint("last_seen >= first_seen", name="ck_persons_window"),
    )
    # FR-M04-09's purge: "rows with no sightings inside the retention window".
    op.create_index("ix_persons_last_seen", "persons", [sa.text("last_seen DESC")])

    op.create_table(
        "person_sightings",
        sa.Column(
            "sighting_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("person_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("camera_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot_url", sa.String(length=1024), nullable=True),
        # `none_as_null=True` throughout, for the reason migration 008 records:
        # a Python `None` written to JSONB is stored as the JSON value `null`,
        # which satisfies `IS NOT NULL` and makes an absent value look present.
        sa.Column("bbox", postgresql.JSONB(none_as_null=True), nullable=True),
        # Null for the sighting that *created* an identity — there was nothing
        # to compare it against. A score of 0.0 would read as "no resemblance",
        # which is a different and wrong claim.
        sa.Column("cosine_score", sa.Float(), nullable=True),
        sa.Column("is_new_identity", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("incident_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("sighting_id"),
        sa.ForeignKeyConstraint(["person_id"], ["persons.person_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["camera_id"], ["cameras.camera_id"], ondelete="CASCADE"),
        # A resolved incident may be purged long before the sighting is; the
        # sighting is still a true record of who was where.
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.incident_id"], ondelete="SET NULL"),
        sa.CheckConstraint(
            "cosine_score IS NULL OR (cosine_score >= -1.0 AND cosine_score <= 1.0)",
            name="ck_person_sightings_cosine_range",
        ),
        # A new identity has nothing to have matched against, and a match has to
        # say how well it matched. Stating both directions makes the pair
        # impossible to get half right.
        sa.CheckConstraint(
            "(is_new_identity AND cosine_score IS NULL) "
            "OR (NOT is_new_identity AND cosine_score IS NOT NULL)",
            name="ck_person_sightings_new_identity_has_no_score",
        ),
    )
    # SRS §7.4's index plan, verbatim: `(person_id, ts)` draws one person's
    # trail in order; `(camera_id, ts DESC)` answers "who was on this camera
    # recently", which is FR-M04-04's 30-minute cross-camera sweep.
    op.create_index("ix_person_sightings_person_ts", "person_sightings", ["person_id", "ts"])
    op.create_index(
        "ix_person_sightings_camera_ts", "person_sightings", ["camera_id", sa.text("ts DESC")]
    )
    op.create_index("ix_person_sightings_incident", "person_sightings", ["incident_id"])

    # The ERD's `INCIDENT }|..|| PERSON : "may link"`.
    op.add_column("incidents", sa.Column("person_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_incidents_person_id",
        "incidents",
        "persons",
        ["person_id"],
        ["person_id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_incidents_person_id", "incidents", ["person_id"])


def downgrade() -> None:
    op.drop_index("ix_incidents_person_id", table_name="incidents")
    op.drop_constraint("fk_incidents_person_id", "incidents", type_="foreignkey")
    op.drop_column("incidents", "person_id")

    op.drop_index("ix_person_sightings_incident", table_name="person_sightings")
    op.drop_index("ix_person_sightings_camera_ts", table_name="person_sightings")
    op.drop_index("ix_person_sightings_person_ts", table_name="person_sightings")
    op.drop_table("person_sightings")

    op.drop_index("ix_persons_last_seen", table_name="persons")
    op.drop_table("persons")

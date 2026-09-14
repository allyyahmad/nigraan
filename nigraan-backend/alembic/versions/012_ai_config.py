"""`ai_config` — FR-M13-05, closing drift item **D39**.

Gatekeeper thresholds lived in `settings` and were read when a `Gatekeeper` was
constructed, so changing one needed a process restart. FR-M13-05 requires these
to apply within 5 seconds without one, and FR-M03-05 says the same of the
aggregator's K and N.

**The seeded row carries today's values, unchanged.** Every default below equals
the corresponding `app/core/config.py` default, so this migration moves where a
threshold is read from and not what it is. A migration that also retuned the
gatekeeper would invalidate every measurement taken either side of it.

**One row, enforced by the database.** `CHECK (config_id = 1)` rather than an
application guard: two rows would mean two pipelines disagreeing about a
threshold with no way to tell which an operator was looking at.

Revision ID: 012
Revises: 011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "012"
down_revision: str | None = "011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "ai_config",
        sa.Column("config_id", sa.Integer(), nullable=False),
        # -- gatekeeper: live today ------------------------------------------
        sa.Column("motion_min_ratio", sa.Float(), server_default="0.02", nullable=False),
        sa.Column("motion_max_ratio", sa.Float(), server_default="0.60", nullable=False),
        sa.Column("person_conf_threshold", sa.Float(), server_default="0.25", nullable=False),
        sa.Column("chaos_threshold", sa.Float(), server_default="0.08", nullable=False),
        # -- stored, inert until their Phase 5 components exist ---------------
        sa.Column("tier1_confidence", sa.Float(), server_default="0.50", nullable=False),
        sa.Column("aggregator_k", sa.Integer(), server_default="3", nullable=False),
        sa.Column("aggregator_n", sa.Integer(), server_default="5", nullable=False),
        sa.Column("weapon_detector_fps", sa.Float(), server_default="1.0", nullable=False),
        sa.Column(
            "low_light_enabled",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column(
            "reid_similarity_threshold", sa.Float(), server_default="0.75", nullable=False
        ),
        sa.Column(
            "reid_embedding_interval_seconds",
            sa.Float(),
            server_default="2.0",
            nullable=False,
        ),
        # -- provenance -------------------------------------------------------
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("updated_by", sa.dialects.postgresql.UUID(as_uuid=True), nullable=True),
        sa.PrimaryKeyConstraint("config_id"),
        sa.CheckConstraint("config_id = 1", name="ck_ai_config_singleton"),
        sa.CheckConstraint(
            "motion_min_ratio >= 0 AND motion_min_ratio < motion_max_ratio "
            "AND motion_max_ratio <= 1",
            name="ck_ai_config_motion_ratios",
        ),
        sa.CheckConstraint(
            "person_conf_threshold > 0 AND person_conf_threshold <= 1",
            name="ck_ai_config_person_conf",
        ),
        sa.CheckConstraint(
            "chaos_threshold >= 0 AND chaos_threshold <= 1", name="ck_ai_config_chaos"
        ),
        sa.CheckConstraint(
            "tier1_confidence >= 0 AND tier1_confidence <= 1", name="ck_ai_config_tier1"
        ),
        sa.CheckConstraint(
            "aggregator_k >= 1 AND aggregator_n >= 1 AND aggregator_k <= aggregator_n",
            name="ck_ai_config_k_of_n",
        ),
        sa.CheckConstraint("weapon_detector_fps > 0", name="ck_ai_config_weapon_fps"),
        sa.CheckConstraint(
            "reid_similarity_threshold >= 0 AND reid_similarity_threshold <= 1",
            name="ck_ai_config_reid_similarity",
        ),
        sa.CheckConstraint(
            "reid_embedding_interval_seconds > 0", name="ck_ai_config_reid_interval"
        ),
    )

    # The row itself. Every column has a server default, so naming only the key
    # keeps this insert and the model's `default_row()` from drifting apart —
    # there is one place the numbers live, and it is the column definitions.
    op.execute(sa.text("INSERT INTO ai_config (config_id) VALUES (1)"))


def downgrade() -> None:
    op.drop_table("ai_config")

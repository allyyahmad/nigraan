"""The weapon detector's rate becomes FR-M03-09's duty cycle — task 5.9a, D64.

> **FR-M03-09** — Run a parallel weapon sub-detector on Bouncer-2-passing frames
> at a configurable reduced rate (default: **1 in 3**).

Migration 012 stored that rate as `weapon_detector_fps = 1.0`, a frames-per-
second figure the requirement never used. "1 in 3 Bouncer-2 passes" is a duty
cycle over frames that contain people; a per-second rate cannot express it, and
the two diverge exactly when it matters — a busy scene produces more Bouncer-2
passes per second, and a fixed rate would sample a fight *less* densely than a
quiet corridor.

The column is replaced by `weapon_detector_stride` (run on one pass in N).
**The old value is not converted**, because no conversion exists: a rate in
seconds says nothing about passes. Nothing ever read it — the detector did not
exist until this task — so every row takes the requirement's default of 3.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "025"
down_revision: str | None = "024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_ai_config_weapon_fps", "ai_config", type_="check")
    op.drop_column("ai_config", "weapon_detector_fps")
    op.add_column(
        "ai_config",
        sa.Column("weapon_detector_stride", sa.Integer(), server_default="3", nullable=False),
    )
    op.create_check_constraint(
        "ck_ai_config_weapon_stride", "ai_config", "weapon_detector_stride >= 1"
    )


def downgrade() -> None:
    op.drop_constraint("ck_ai_config_weapon_stride", "ai_config", type_="check")
    op.drop_column("ai_config", "weapon_detector_stride")
    op.add_column(
        "ai_config",
        sa.Column("weapon_detector_fps", sa.Float(), server_default="1.0", nullable=False),
    )
    op.create_check_constraint("ck_ai_config_weapon_fps", "ai_config", "weapon_detector_fps > 0")

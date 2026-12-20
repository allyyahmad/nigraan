"""Tier-1 v4's threshold: 0.23 where the row still holds v3's 0.10.

Tier-1 v4 replaces v3 in `models/tier1` (the v3 file is kept in
`models/tier1_v3_before_v4`). Its `preprocessing.json` gives its own operating
point, **0.23**: the highest threshold keeping 95 % of reachable CCTV-validation
events with K=3 of N=5. The pipeline applies `ai_config.tier1_confidence`, not
the file, so without this v4 would run at v3's 0.10.

Measured back to back on the demo laptop, 20 minutes each on the same cameras
(2026-12-10): v3 at 0.10 passed 99 % of the stacks it scored, so Tier-1 filtered
nothing; v4 at 0.23 passed 69 %. Crimes named by Tier-2 were the same (31 and
32), its wasted "normal" checks fell from 50 to 39, escalations folded into a
running check from 111 to 51, and neither run timed out.

**Only an untouched value moves,** as in migration 024: a row still at 0.10 is
v3's calibration; anything else is an administrator's decision (FR-M03-16). The
downgrade moves only 0.23 back.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "029"
down_revision: str | None = "028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

V3 = 0.10
V4 = 0.23


def upgrade() -> None:
    op.alter_column("ai_config", "tier1_confidence", server_default=str(V4))
    op.execute(
        sa.text(
            "UPDATE ai_config SET tier1_confidence = :new WHERE abs(tier1_confidence - :old) < 1e-9"
        ).bindparams(new=V4, old=V3)
    )


def downgrade() -> None:
    op.alter_column("ai_config", "tier1_confidence", server_default=f"{V3:.2f}")
    op.execute(
        sa.text(
            "UPDATE ai_config SET tier1_confidence = :old WHERE abs(tier1_confidence - :new) < 1e-9"
        ).bindparams(new=V4, old=V3)
    )

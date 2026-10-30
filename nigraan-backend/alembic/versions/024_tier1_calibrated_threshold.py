"""Tier-1's threshold becomes the trained model's calibrated one — task 5.4.

`ai_config.tier1_confidence` was seeded at **0.50** by migration 012, a
placeholder chosen before any model existed. The trained Tier-1 v3 ships its
own operating point in `preprocessing.json`: **0.10**, "the highest threshold
reaching recall ≥ 0.95 on validation" — which is FR-M03-13's recall target for
every gate, stated as a number.

At 0.50 the same model reaches recall **0.80** on validation. Every fifth
anomalous stack would be voted normal before the K-of-N window saw it, and a
frame an early gate discards cannot be recovered downstream (FR-M03-13). The
cascade would be precision-tuned at exactly the stage the SRS forbids it.

**Only an untouched value moves.** A row still at 0.50 is the seed; anything
else is an administrator's decision under FR-M03-16 and is left alone. The
downgrade mirrors that: only 0.10 goes back.

The pipeline also reports the calibrated value against the applied one at boot,
so a later model with a different operating point says so rather than running
on this one's.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "024"
down_revision: str | None = "023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEEDED = 0.50
CALIBRATED = 0.10


def upgrade() -> None:
    op.alter_column("ai_config", "tier1_confidence", server_default=str(CALIBRATED))
    op.execute(
        sa.text(
            "UPDATE ai_config SET tier1_confidence = :new WHERE abs(tier1_confidence - :old) < 1e-9"
        ).bindparams(new=CALIBRATED, old=SEEDED)
    )


def downgrade() -> None:
    op.alter_column("ai_config", "tier1_confidence", server_default=f"{SEEDED:.2f}")
    op.execute(
        sa.text(
            "UPDATE ai_config SET tier1_confidence = :old WHERE abs(tier1_confidence - :new) < 1e-9"
        ).bindparams(new=CALIBRATED, old=SEEDED)
    )

"""Low-light enhancement on by default — task 5.12, FR-M03-01.

> **FR-M03-01** — MUST. Apply CLAHE + gamma correction to frames whose mean
> Y-channel luminance falls below a configurable threshold, before motion
> detection.

Migration 012 seeded `ai_config.low_light_enabled = false` when no enhancer
existed. Left there, a MUST would ship switched off: every night frame would
reach MOG2 and Bouncer 2 unenhanced unless somebody found the toggle.

**On is safe because the enhancer is conditional.** It acts only on frames
below the luminance threshold, so a lit scene is untouched whatever the toggle
says. The toggle remains FR-M13-05's administrator override — for a camera whose
night footage enhancement makes worse, which SC-4's measurement may yet show.

**Every row moves.** No administrator choice can be lost: until task 5.12 the
toggle reached nothing (O-11), so a `false` in the table is the seed, not a
decision.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "026"
down_revision: str | None = "025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column("ai_config", "low_light_enabled", server_default=sa.text("true"))
    op.execute("UPDATE ai_config SET low_light_enabled = true")


def downgrade() -> None:
    op.alter_column("ai_config", "low_light_enabled", server_default=sa.text("false"))
    op.execute("UPDATE ai_config SET low_light_enabled = false")

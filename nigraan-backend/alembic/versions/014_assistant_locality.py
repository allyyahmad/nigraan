"""`ai_config.cloud_generation_enabled` — FR-M12-12/13, closing drift item **D21**.

**Default `false`, and the default is the requirement.** FR-M12-12: incident
specifics do not leave the premises *by default, in connected mode as well as
partitioned*. A column defaulting to true, or added nullable and interpreted as
permissive, would make the promise depend on a deployment step.

D21 was assumed covered by task 6.3 — the on-device fallback — which answers a
different question: 6.3 is *"does generation still work when the link is down"*,
this is *"where does generation happen when the link is up"*.

Revision ID: 014
Revises: 013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "014"
down_revision: str | None = "013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "ai_config",
        sa.Column(
            "cloud_generation_enabled",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("ai_config", "cloud_generation_enabled")

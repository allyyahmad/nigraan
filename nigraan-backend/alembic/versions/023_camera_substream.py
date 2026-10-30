"""Camera sub-stream address — FR-M02-03, B3.

`cameras.prefer_substream` existed with nothing to prefer: a camera serves its
low-resolution profile at a path of its own, and only the main stream's address
was stored. This adds the sub-stream's, encrypted like the main one
(FR-M02-05), and NULL for every existing camera, which keeps ingesting its main
stream as before.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "023"
down_revision: str | None = "022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "cameras", sa.Column("rtsp_substream_url_encrypted", sa.String(2048), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("cameras", "rtsp_substream_url_encrypted")

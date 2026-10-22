"""Account administration — B2, FR-M13-02, FR-M01-19 (SRS v2.7).

Two columns on `users`, both for the administrator's accounts screen:

- `must_change_password`: an administrator who sets or resets a password knows
  it, so the person must choose their own at their next sign-in, and until they
  do the server refuses them everything but that (FR-M01-19). Default false, so
  every existing account carries on as it is.
- `locked_by_admin_at`: an administrator's lock. The automatic lockout after
  wrong passwords (`locked_until`, FR-M01-04) expires by itself; an
  administrator's lock lasts until an administrator, or the console unlock
  (FR-M01-05), lifts it, and the sign-in says who locked it. Kept apart so
  neither meaning is read as the other.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "020"
down_revision: str | None = "019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )
    op.add_column(
        "users", sa.Column("locked_by_admin_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("users", "locked_by_admin_at")
    op.drop_column("users", "must_change_password")

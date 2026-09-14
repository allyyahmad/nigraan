"""Duty state and guard position on USER — closes drift item **D33**.

D33 has been open since the Phase-3 codebase review, recorded as blocking three
requirements. Auditing M08 for task 4.8 found it is **six**, across three
modules:

* **FR-M06-02a** — CRITICAL is "dispatched immediately to the nearest on-duty
  guard". Without a roster the fast path stops at `VERIFIED`.
* **FR-M06-04a** — the escalation sweep auto-assigns "the nearest on-duty
  guard".
* **FR-M08-02/03/04** — the command dashboard draws on-duty guard badges,
  assigns from them, and pre-selects the nearest.
* **FR-M07-16** — the operator surface dispatches "using the same
  nearest-on-duty pre-selection as M08".

`find_nearest_on_duty_guard` has returned `None` unconditionally the whole time,
which routed every case to FR-M06-04b's `UNASSIGNABLE` flag. That was the right
stub — guessing a guard would have dispatched a real person on the strength of
an ordering that meant nothing — but it is the wrong end state.

**The position is the latest fix, not a trail.** Dispatch asks who is nearest
*now*. Eight guards pinging every 30 seconds (FR-M08-02) would write about
23 000 rows a day to answer a question that only ever reads the most recent one.

Revision ID: 009
Revises: 008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "009"
down_revision: str | None = "008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DUTY_STATUS = sa.Enum("OFF_DUTY", "ON_DUTY", "ON_SCENE", name="dutystatus")


def upgrade() -> None:
    DUTY_STATUS.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "users",
        sa.Column(
            "duty_status", DUTY_STATUS, nullable=False, server_default="OFF_DUTY"
        ),
    )
    op.add_column("users", sa.Column("duty_changed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("last_lat", sa.Float(), nullable=True))
    op.add_column("users", sa.Column("last_lng", sa.Float(), nullable=True))
    op.add_column(
        "users", sa.Column("last_position_at", sa.DateTime(timezone=True), nullable=True)
    )

    # The dispatch query is "guards who are on shift", and on an estate with a
    # handful of staff among operators, managers and admins that is a small
    # slice of a small table. Partial, so off-duty rows cost nothing to keep.
    op.create_index(
        "ix_users_on_duty",
        "users",
        ["duty_status"],
        postgresql_where=sa.text("duty_status <> 'OFF_DUTY'"),
    )


def downgrade() -> None:
    op.drop_index("ix_users_on_duty", table_name="users")
    for column in ("last_position_at", "last_lng", "last_lat", "duty_changed_at", "duty_status"):
        op.drop_column("users", column)
    DUTY_STATUS.drop(op.get_bind(), checkfirst=True)

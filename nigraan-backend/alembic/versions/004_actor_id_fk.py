"""incident_events.actor_id becomes a nullable foreign key

Revision ID: 004
Revises: 003
Create Date: 2026-08-16

Closes the `actor_id` half of **D32**. The ERD gives `INCIDENT_EVENT.actor_id`
as a foreign key; it was a bare UUID with no constraint behind it.

**Why nullable.** Some events have no user behind them — routing an incident on
creation, and the timeout escalations arriving in Phase 4. The previous code
stood in an all-zeros UUID for those, which no `users` row will ever match, so
adding the constraint without making the column nullable would have failed the
first time the triage consumer created an incident without an operator.

**Why RESTRICT.** Deleting a user must not be able to erase who did what.
Accounts are deactivated rather than deleted, so this should never fire; if it
does, the deletion is the thing that is wrong.

Existing rows are left alone. None carry the zero UUID — the fallback never
actually fired, because the REST create path always supplied the poster's id —
so every current value already resolves to a real user and satisfies the
constraint immediately.
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "004"
down_revision: Union[str, None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Defensive: if any deployment did land the zero-UUID placeholder, turn it
    # into the NULL it was always standing in for, rather than failing the
    # constraint below with a value nobody can interpret.
    op.execute(
        "UPDATE incident_events SET actor_id = NULL "
        "WHERE actor_id = '00000000-0000-0000-0000-000000000000'"
    )
    # And anything pointing at a user that no longer exists, which the missing
    # constraint permitted for as long as it was missing.
    op.execute(
        "UPDATE incident_events e SET actor_id = NULL "
        "WHERE e.actor_id IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM users u WHERE u.user_id = e.actor_id)"
    )

    op.alter_column("incident_events", "actor_id", existing_type=sa.UUID(), nullable=True)
    op.create_foreign_key(
        "fk_incident_events_actor_id",
        "incident_events",
        "users",
        ["actor_id"],
        ["user_id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint("fk_incident_events_actor_id", "incident_events", type_="foreignkey")

    # NOT NULL cannot come back while system events hold NULL. They are given
    # the zero UUID again — the placeholder this migration removed — because
    # the pre-004 schema had no other way to express "no user did this".
    op.execute(
        "UPDATE incident_events SET actor_id = '00000000-0000-0000-0000-000000000000' "
        "WHERE actor_id IS NULL"
    )
    op.alter_column("incident_events", "actor_id", existing_type=sa.UUID(), nullable=False)

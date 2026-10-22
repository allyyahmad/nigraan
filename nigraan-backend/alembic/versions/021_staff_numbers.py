"""Staff numbers — FR-M13-02a (SRS v2.8).

Every account gets a badge number the server assigns when it is created, in
order, never reused and never changed: the person's ID across the system,
from the accounts screen to the guard app and the audit trail. Role-neutral
(`NG-0007`), because a role can change and an ID must not.

- `staff_number_seq` counts them, and `next_staff_number()` formats the next
  one, so any insert that leaves the column out (the API, the seed, a test)
  is numbered the same way. Four digits, more once there are ten thousand.
- `nigraan_app` is granted the sequence: it is not the owner (migration 017).
- Existing accounts are renumbered in the order they were created, whatever
  badge they had, and the column becomes required and unique.

The downgrade keeps the numbers and drops only the rule and the counter.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "021"
down_revision: str | None = "020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE staff_number_seq START 1")
    # The application's role (migration 017) takes numbers and reads the next
    # one for the form; the function itself is executable by anyone.
    op.execute("GRANT USAGE, SELECT ON SEQUENCE staff_number_seq TO nigraan_app")
    op.execute(
        """
        CREATE FUNCTION next_staff_number() RETURNS text
        LANGUAGE sql VOLATILE AS $$
            SELECT 'NG-' || lpad(n::text, greatest(4, length(n::text)), '0')
            FROM (SELECT nextval('staff_number_seq') AS n) AS next
        $$
        """
    )
    op.execute(
        """
        UPDATE users SET badge_number = numbered.badge
        FROM (
            SELECT user_id, next_staff_number() AS badge
            FROM (SELECT user_id FROM users ORDER BY created_at, user_id) AS ordered
        ) AS numbered
        WHERE users.user_id = numbered.user_id
        """
    )
    op.alter_column(
        "users",
        "badge_number",
        existing_type=sa.String(64),
        nullable=False,
        server_default=sa.text("next_staff_number()"),
    )
    op.create_unique_constraint("uq_users_badge_number", "users", ["badge_number"])


def downgrade() -> None:
    op.drop_constraint("uq_users_badge_number", "users", type_="unique")
    op.alter_column(
        "users", "badge_number", existing_type=sa.String(64), nullable=True, server_default=None
    )
    op.execute("DROP FUNCTION next_staff_number()")
    op.execute("DROP SEQUENCE staff_number_seq")

"""Single-use links to choose a password: invitations and password resets.

`account_links` keeps the SHA-256 of each emailed token, who it is for, what it
is for, when it expires, and when it was used or replaced (`app/models/account_link.py`).

**The application role may read and write it; the read-only role may not read
it.** Migration 017 gives `nigraan_readonly` SELECT on every new table by
default, so a missing grant fails loudly. This is the one table where the
default is wrong: the assistant's role has no business with links into
accounts, hashed or not, so it is revoked here.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy import text
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "028"
down_revision: str | None = "027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "account_links",
        sa.Column(
            "link_id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_account_links_user_id", "account_links", ["user_id"])
    op.execute(
        text(
            """
            DO $$
            BEGIN
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nigraan_app') THEN
                    GRANT SELECT, INSERT, UPDATE, DELETE ON account_links TO nigraan_app;
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'nigraan_readonly') THEN
                    REVOKE ALL ON account_links FROM nigraan_readonly;
                END IF;
            END $$;
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_account_links_user_id", table_name="account_links")
    op.drop_table("account_links")

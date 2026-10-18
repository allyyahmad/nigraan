"""Second factor — FR-M01-12 (SRS v2.6), B20.

Three columns on `users` for a TOTP authenticator, required of administrators
and security command:

- `totp_secret_encrypted`: the shared secret, encrypted at rest with the
  camera key (`app/core/crypto.py`), NULL until enrolment is confirmed.
- `totp_enabled_at`: when it was confirmed; NULL means the next sign-in enrols.
- `totp_recovery_hashes`: SHA-256 of each unused recovery code.

Every existing account starts unenrolled: an administrator or security command
account enrols at its next sign-in. The seed enrols the two development
accounts with a published secret (`app/seed.py`).
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "022"
down_revision: str | None = "021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("totp_secret_encrypted", sa.Text(), nullable=True))
    op.add_column("users", sa.Column("totp_enabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "users",
        sa.Column(
            "totp_recovery_hashes",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "totp_recovery_hashes")
    op.drop_column("users", "totp_enabled_at")
    op.drop_column("users", "totp_secret_encrypted")

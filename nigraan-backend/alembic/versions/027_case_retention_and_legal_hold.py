"""Case retention and legal hold on evidence.

A verified incident's blurred evidence is copied to `cases/` (task 5.x, the
case folder). Until now nothing ever deleted those copies, and the unblurred
original was stretched to a year, against FR-M05-04b's 30 days. This adds what
the policy needs:

- `evidence_records.case_expires_at` / `case_deleted_at`: the case copies are
  kept a year from verification, then deleted and audited by the nightly sweep.
- `incidents.evidence_hold_at` / `_by` / `_reason`: an administrator's legal
  hold, with a stated reason, that stops every deletion of the incident's
  footage until it is released.

**Existing case copies get a year from now.** Their verification time is not
recorded on the row, and a year from the migration is never shorter than a year
from verification. Originals already stretched to a year by the case folder are
brought back to 30 days from upload, as FR-M05-04b requires; the sweep removes
any past that tonight, audited as usual.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "027"
down_revision: str | None = "026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "evidence_records", sa.Column("case_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "evidence_records", sa.Column("case_deleted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "incidents", sa.Column("evidence_hold_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "incidents",
        sa.Column(
            "evidence_hold_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("incidents", sa.Column("evidence_hold_reason", sa.Text(), nullable=True))

    op.execute(
        """
        UPDATE evidence_records
           SET case_expires_at = now() + interval '365 days'
         WHERE case_expires_at IS NULL
           AND (clip_url LIKE 'cases/%'
                OR keyframe_urls::text LIKE '%"cases/%')
        """
    )
    op.execute(
        """
        UPDATE evidence_records
           SET original_expires_at = uploaded_at + interval '30 days'
         WHERE original_deleted_at IS NULL
           AND original_expires_at > uploaded_at + interval '31 days'
        """
    )


def downgrade() -> None:
    op.drop_column("incidents", "evidence_hold_reason")
    op.drop_column("incidents", "evidence_hold_by")
    op.drop_column("incidents", "evidence_hold_at")
    op.drop_column("evidence_records", "case_deleted_at")
    op.drop_column("evidence_records", "case_expires_at")

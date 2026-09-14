"""Record when an original was deleted, not just when it was due — task 4.4b.

FR-M05-05 requires **410 Gone with the deletion timestamp** when an unmask is
asked for footage that retention has removed. Task 4.5a could not answer that
honestly, and the gap is the one the 4.4b task row warns about: *an endpoint
that cannot tell "deleted on policy" from "never existed" is the one answer a
reviewer must not get.*

Once the sweep nulls `original_clip_url`, a row that was swept looks exactly
like a row whose extraction never produced an original — which happens whenever
FR-M05-07 degrades to keyframes-only, or the buffer held nothing. Both said
"gone", and the 410 quoted `original_expires_at`, a date that for the second
case is in the *future* and describes an object that never existed.

With this column the three states separate:

* `original_deleted_at` set — deleted on policy, and this is the timestamp the
  requirement asks for.
* no original, no deletion — none was ever produced. Nothing was lost, and a
  reviewer should be told that rather than shown a date.
* an original still present but past its expiry — due, and the sweep has not run
  yet. Refused all the same, because the promise is about the date.

Revision ID: 007
Revises: 006
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "007"
down_revision: str | None = "006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "evidence_records",
        sa.Column("original_deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    # The sweep finds work by expiry; this index is what keeps it from scanning
    # the whole table every night as the estate grows.
    op.create_index(
        "ix_evidence_records_sweep",
        "evidence_records",
        ["original_expires_at"],
        postgresql_where=sa.text("original_deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_evidence_records_sweep", table_name="evidence_records")
    op.drop_column("evidence_records", "original_deleted_at")

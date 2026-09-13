"""Record the unblurred keyframes, not only the unblurred clip — task 4.5.

FR-M05-04a says the pre-blur clip **and keyframes** go to the restricted prefix,
but names one column for both: `evidence_records.original_clip_url`. Task 4.4
had nowhere else to put them, so it wrote the restricted keyframe keys into
`keyframe_urls` — the column its own model documents as *"a JSON array of
blurred keyframe URLs"*.

Nothing leaked: `is_blurred` was written `False` and `ObjectStore.presign`
refuses a restricted key outright. But task 4.5 fills `keyframe_urls` with the
blurred set it is named for, and the unblurred stills need to still be findable
— FR-M05-05's unmask returns *the original*, which is three stills as well as a
clip.

**Derivable is not the same as recorded.** The restricted key is a pure function
of the incident id and an index, so these could be reconstructed — right up to
the first clip where one still was skipped because the buffer had no frame near
that offset, at which point the reconstruction points at an object that does not
exist. What was written is a fact about storage, so it is stored.

Revision ID: 006
Revises: 005
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "006"
down_revision: str | None = "005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "evidence_records",
        sa.Column("original_keyframe_urls", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )

    # Rows written by task 4.4 hold *restricted* keys in `keyframe_urls`. Move
    # them to the column that now means that, and leave `keyframe_urls` empty:
    # those incidents genuinely have no blurred stills, and an empty list is the
    # truthful answer rather than a set of keys an operator cannot be shown.
    op.execute(
        """
        UPDATE evidence_records
           SET original_keyframe_urls = keyframe_urls,
               keyframe_urls = NULL
         WHERE is_blurred = false
           AND keyframe_urls IS NOT NULL
        """
    )


def downgrade() -> None:
    op.execute(
        """
        UPDATE evidence_records
           SET keyframe_urls = original_keyframe_urls
         WHERE is_blurred = false
           AND original_keyframe_urls IS NOT NULL
        """
    )
    op.drop_column("evidence_records", "original_keyframe_urls")

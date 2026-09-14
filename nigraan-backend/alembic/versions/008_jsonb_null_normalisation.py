"""JSON `null` is not SQL NULL, and the difference audited a lie — task 4.4b.

SQLAlchemy's JSON types default to `none_as_null=False`: a Python `None` written
to a JSONB column is stored as the JSON **value** `null`, not as SQL NULL. The
column then reads back as `None` in Python while, in SQL, `IS NULL` is false and
`IS NOT NULL` is **true**.

Found by running the retention sweep against a future date. Task 4.4b's query
asked for rows that still had something to delete —

    original_clip_url IS NOT NULL OR original_keyframe_urls IS NOT NULL

— and matched **10 rows whose stills were `null`**: incidents where extraction
degraded to nothing (FR-M05-07) or the buffer was empty. Each would have been
marked `original_deleted_at`, had an `EVIDENCE_ORIGINAL_DELETED` entry written
against it, and reported a deletion that never happened — in the one artefact
whose entire value is being trustworthy. Worse, the row would then answer
FR-M05-05's unmask with "deleted under the retention policy" for footage that
never existed.

The models now declare `none_as_null=True`. This migration repairs what was
already written, on every nullable JSONB column in the schema rather than only
the two that were caught — the mistake is a property of the default, so anywhere
the default applied is suspect.

`zones.polygon` and `zones.active_schedule` are `nullable=False` and always hold
a real list; they are left alone.

Revision ID: 008
Revises: 007
"""

from collections.abc import Sequence

from alembic import op

revision: str = "008"
down_revision: str | None = "007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: table, column — every nullable JSONB column in the schema.
_COLUMNS = (
    ("evidence_records", "keyframe_urls"),
    ("evidence_records", "original_keyframe_urls"),
    ("incidents", "contributing_sources"),
    ("audit_logs", "details"),
)


def upgrade() -> None:
    for table, column in _COLUMNS:
        op.execute(
            f"UPDATE {table} SET {column} = NULL WHERE {column} = 'null'::jsonb"  # noqa: S608
        )


def downgrade() -> None:
    # Deliberately empty. Turning SQL NULL back into JSON `null` would restore
    # the defect, and nothing distinguishes the rows this migration changed from
    # rows that were always SQL NULL.
    pass

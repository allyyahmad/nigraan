"""`assistant_queries` — FR-M12-07, closing the last of drift item **D24**.

The seventh and final ERD entity that had never been created. It is the audit
trail behind BDR-005's claim that the model never composes SQL: the template id
and the bound parameters are stored separately, so a reviewer can reconstruct
exactly what ran without taking anybody's word for it.

Revision ID: 013
Revises: 012
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "013"
down_revision: str | None = "012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "assistant_queries",
        sa.Column(
            "query_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("intent", sa.String(length=32), nullable=False),
        sa.Column("template_id", sa.String(length=64), nullable=True),
        # `none_as_null=True` throughout, for the reason migration 008 records:
        # a Python `None` written to JSONB is stored as the JSON value `null`,
        # which satisfies `IS NOT NULL` and makes an absent value look present.
        sa.Column("parameters", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("response", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("query_id"),
    )
    op.create_index("ix_assistant_queries_user_id", "assistant_queries", ["user_id"])
    op.create_index(
        "ix_assistant_queries_user_time",
        "assistant_queries",
        ["user_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "ix_assistant_queries_time", "assistant_queries", [sa.text("created_at DESC")]
    )


def downgrade() -> None:
    op.drop_index("ix_assistant_queries_time", table_name="assistant_queries")
    op.drop_index("ix_assistant_queries_user_time", table_name="assistant_queries")
    op.drop_index("ix_assistant_queries_user_id", table_name="assistant_queries")
    op.drop_table("assistant_queries")

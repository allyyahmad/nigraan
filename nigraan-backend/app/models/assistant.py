"""`assistant_queries` — FR-M12-07, closing the last of drift item **D24**.

> Log every request, resolved intent, template identifier, bound parameters,
> row count and response.

**Six things, and the reason for each is different.** The *request* is what the
operator actually typed, which is the only way to find out that the router keeps
misreading a phrase people use. The *intent* and *template id* say what it
decided, so a wrong answer can be traced to a wrong choice rather than argued
about. The *parameters* are the values that reached the database — the audit
trail BDR-005 rests on, because "the model never composes SQL" is a claim
somebody should be able to check after the fact rather than take on trust. The
*row count* distinguishes "no incidents matched" from "the query failed", which
look identical in a chat window. And the *response* is what the operator was
told, which is what they will quote back.

**Every request is logged, including the ones that answered nothing.** An
unrecognised question is the most interesting row in this table: it is a request
the estate wanted and the assistant could not serve, and a table containing only
successes would report a capability it does not have.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AssistantQuery(Base):
    """One request to the assistant, and what it did about it."""

    __tablename__ = "assistant_queries"

    query_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    #: Who asked. Not nullable: the rate limit is per user (FR-M12-08) and an
    #: unattributable request could not be counted against anybody.
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)

    #: Verbatim. Truncated by the API before it reaches here, not here — a row
    #: that silently shortened the question would make the "why did it read it
    #: that way" question unanswerable.
    question: Mapped[str] = mapped_column(Text, nullable=False)

    #: `QUERY`, `NARRATION`, `BRIEFING` or `UNKNOWN`. Stored as a string rather
    #: than an enum: skills are added by code changes and a migration per skill
    #: is friction with no safety behind it, since nothing branches on the
    #: stored value.
    intent: Mapped[str] = mapped_column(String(32), nullable=False)

    #: `None` for an unrecognised question or a non-query skill.
    template_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    #: The bound values, as JSON. **This is the evidence for BDR-005**: a
    #: reviewer reads the template by its id and the values from here, and can
    #: reconstruct exactly what ran without trusting that nothing was
    #: interpolated. `none_as_null=True` for the reason migration 008 records —
    #: a Python `None` stored as JSON `null` satisfies `IS NOT NULL`.
    parameters: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)

    #: Rows the statement returned. `None` when no statement ran, which is a
    #: different fact from zero and is why this is nullable.
    row_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    #: What the operator was shown.
    response: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)

    #: How long it took, end to end. Recorded because the assistant shares a CPU
    #: budget with the detection pipeline (risk R15), and "the assistant is
    #: slow" needs a number before it can be a decision.
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    #: Set when the request failed. Kept beside the successes rather than in a
    #: separate table: the interesting query is "what did this user ask today",
    #: and an answer that omits the failures is the wrong answer.
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        server_default=text("now()"),
        nullable=False,
    )

    __table_args__ = (
        # The two questions actually asked of this table: what has this user
        # been asking, and what has everyone been asking lately.
        Index("ix_assistant_queries_user_time", "user_id", text("created_at DESC")),
        Index("ix_assistant_queries_time", text("created_at DESC")),
    )


__all__ = ["AssistantQuery"]

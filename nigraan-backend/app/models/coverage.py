"""CoverageGap — a period during which a camera was not watching.

Closes drift item **D16**.

FR-M02-04a treats camera loss as a security event rather than a maintenance
detail, and FR-M02-04b requires the system to be able to answer *"were we blind
here?"* for any window of time. Without this table it cannot: a camera that
went offline for two hours leaves no trace once it comes back, so an operator
reviewing an incident has no way to know the adjacent camera was dark, and the
suspect trail in M04 cannot mark its own blind spots.

Written by M02 when a camera's status changes. `gap_end` stays NULL while the
gap is ongoing, so an open gap is `WHERE gap_end IS NULL`.
"""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Index, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_values


class GapCause(str, enum.Enum):
    """Why coverage was lost.

    The distinction matters when reading a gap back: DISABLED was a decision
    somebody made, the other two were failures. An operator asking "were we
    blind here?" is owed that difference.
    """

    OFFLINE = "OFFLINE"
    DEGRADED = "DEGRADED"
    DISABLED = "DISABLED"


class CoverageGap(Base):
    __tablename__ = "coverage_gaps"

    gap_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.camera_id", ondelete="CASCADE"),
        nullable=False,
    )

    gap_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # NULL while the gap is still open. A camera that never comes back has a
    # row that stays open indefinitely, which is the correct reading of it.
    gap_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    cause: Mapped[GapCause] = mapped_column(
        Enum(GapCause, name="gapcause", values_callable=enum_values), nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Not in SRS_v2 §7.4's index plan, which predates D16. Added because the
    # only question this table exists to answer — "was this camera blind
    # during this window?" — is a range scan per camera, and it is asked once
    # per incident review and once per suspect-trail segment.
    __table_args__ = (Index("ix_coverage_gaps_camera_start", "camera_id", text("gap_start DESC")),)

"""`ShadowAlert` — what the pipeline would have raised, FR-M10-07, task 5.8.

A shadow alert is **not a suppressed incident**. It has no lifecycle, nobody
acknowledges it, it points at no evidence and it notifies no one. It is a
measurement: *the pipeline, configured this way, on this footage, would have
interrupted an operator at this moment.*

SC-9 is the number it exists to produce — *"≤ 2 unverified alerts per camera
per 8-hour shift on normal footage"* — and `EVAL_PLAN.md` treats that as the
metric that actually determines deployability. A model with excellent F1 that
cries wolf four times a shift is a model nobody will be looking at by week two.

See migration 016 for why this is a separate table rather than a flag on
`incidents`.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ShadowAlert(Base):
    __tablename__ = "shadow_alerts"

    shadow_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )

    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cameras.camera_id", ondelete="CASCADE"), nullable=False
    )
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("zones.zone_id", ondelete="SET NULL"), nullable=True
    )

    #: Plain strings, not the `crimeclass` enum — see migration 016. A shadow
    #: run exists to try configurations that are not live, and needing a
    #: migration to record a candidate class would make the experiment wait on
    #: a schema change.
    crime_class: Mapped[str] = mapped_column(String(32), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[str | None] = mapped_column(String(16), nullable=True)

    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    #: Which configuration raised it. Two candidate configs over the same
    #: footage are only comparable if each alert says which one produced it.
    config_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    __table_args__ = (
        CheckConstraint(
            "confidence IS NULL OR (confidence >= 0 AND confidence <= 1)",
            name="ck_shadow_alerts_confidence",
        ),
        Index("ix_shadow_alerts_camera_time", "camera_id", text("detected_at DESC")),
        Index("ix_shadow_alerts_time", text("detected_at DESC")),
        Index("ix_shadow_alerts_config", "config_label"),
    )

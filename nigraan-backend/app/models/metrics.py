"""The two tables M10 needs to state how well detection is actually working.

Closes drift item **D11**.

They live together because they are the two halves of the same question, and
neither is meaningful alone:

- `GatekeeperMetric` measures the **funnel** — how many frames each stage
  dropped. It shows where recall could be leaking, per camera, over time.
- `MissedDetection` measures **recall in the field** — real events the system
  never alerted on, reported by the operator who noticed.

Risk R11 is that the cascade multiplies recall loss if any stage is
precision-tuned, and per-stage drop logging plus missed-detection reporting are
its two mitigations. Dismissals alone cannot substitute: an active-learning
loop fed only false positives biases the model away from recall, which is
exactly what FR-M07-08 exists to prevent.
"""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_values
from app.models.incident import CrimeClass


class GatekeeperStage(str, enum.Enum):
    """The stages of the cascade, in the order frames meet them.

    The three Bouncers are the cascade proper (SRS_v2 §3.2). TIER1 and TIER2
    are included because the funnel is only readable end to end — knowing that
    Bouncer 2 passed 10% of frames says nothing useful without knowing what
    Tier-1 did with them.

    Deliberately absent: the weapon detector, the zone rule engine and Re-ID.
    Those are **parallel branches, not cascade stages** (FR-M03-08/09), and
    recording them here would imply a funnel position they do not occupy.
    """

    FRAME_SKIP = "FRAME_SKIP"
    MOTION = "MOTION"
    PERSON = "PERSON"
    CHAOS = "CHAOS"
    TIER1 = "TIER1"
    TIER2 = "TIER2"


class GatekeeperMetric(Base):
    """Frames in and frames out, per stage, per camera, per time bucket.

    Written batched, not per frame: at ~80 frames/second entering Bouncer 1
    across eight cameras, a row per frame per stage would out-write every other
    table in the system combined and buy no extra insight. M03 accumulates
    counters in memory and flushes one row per (camera, stage, bucket).
    """

    __tablename__ = "gatekeeper_metrics"

    metric_id: Mapped[uuid.UUID] = mapped_column(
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

    # Start of the aggregation window this row covers.
    bucket_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    stage: Mapped[GatekeeperStage] = mapped_column(
        Enum(GatekeeperStage, name="gatekeeperstage", values_callable=enum_values),
        nullable=False,
    )

    frames_in: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    frames_passed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Shadow mode (FR-M10-07) runs a candidate model alongside the live one
    # without acting on its output. Its counters must be recorded and must
    # never be mixed into the live funnel, so the flag is part of the row
    # rather than a separate table.
    shadow_mode: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # SRS_v2 §7.4 — mandatory. Every M10 chart is "this camera, over this
    # period", which without it is a sequential scan of the largest table here.
    __table_args__ = (
        Index("ix_gatekeeper_metrics_camera_bucket", "camera_id", text("bucket_start DESC")),
    )


#: The gatekeeper cascade in order, for reporting a funnel. `TIER1`/`TIER2` are
#: appended by whatever runs them — the gatekeeper does not.
#:
#: **Defined here rather than in `gatekeeper/cascade.py`, which is where it used
#: to live.** It is a tuple of enum members and nothing more, but importing it
#: from the cascade pulled the bouncers — and with them OpenCV and Shapely —
#: into the API process, which is the precise cost `app/pipeline/snapshots.py`
#: exists to avoid. Found at task 4.7 by asking `sys.modules` what the routers
#: had loaded.
CASCADE_ORDER: tuple[GatekeeperStage, ...] = (
    GatekeeperStage.FRAME_SKIP,
    GatekeeperStage.MOTION,
    GatekeeperStage.PERSON,
    GatekeeperStage.CHAOS,
)

#: The whole funnel as M10 draws it: the cascade, then the learned path. Kept
#: separate from `CASCADE_ORDER` because the counters walk that tuple to decide
#: where a frame stopped, and the learned stages are not reached that way.
FUNNEL_ORDER: tuple[GatekeeperStage, ...] = (
    *CASCADE_ORDER,
    GatekeeperStage.TIER1,
    GatekeeperStage.TIER2,
)


class MissedDetection(Base):
    """A real event the system failed to alert on, reported by an operator.

    FR-M07-08. The clip is extracted from M02's ring buffer at report time,
    which is why reporting is only possible while the event is still inside the
    buffer window — a limitation of the mechanism, not of the record.
    """

    __tablename__ = "missed_detections"

    missed_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )

    # The operator who reported it. RESTRICT rather than CASCADE: a deactivated
    # account must not silently delete the positive training examples it
    # contributed, and staff turnover would otherwise erode the recall
    # measurement over time.
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=False,
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.camera_id", ondelete="CASCADE"),
        nullable=False,
    )

    # When the event actually happened, which is not when it was reported —
    # the operator enters it, defaulting to now.
    event_ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Reuses the existing `crimeclass` Postgres type. UNCLASSIFIED and
    # CAMERA_OFFLINE are members of that type after D18 but are not meaningful
    # here: an operator reporting a miss names what they saw.
    crime_class: Mapped[CrimeClass] = mapped_column(
        Enum(CrimeClass, name="crimeclass", values_callable=enum_values), nullable=False
    )

    clip_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    # Whether M10's active-learning export has already collected this row.
    exported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # SRS_v2 §7.4 — mandatory. Column order matches the export's only query,
    # "everything not yet exported, oldest first", so the low-cardinality
    # boolean leads and the scan is a bounded range rather than a filter over
    # the whole table.
    __table_args__ = (Index("ix_missed_detections_exported_ts", "exported", "event_ts"),)

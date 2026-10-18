import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, Float, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_values


class CameraStatus(str, enum.Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    OFFLINE = "OFFLINE"


class Camera(Base):
    __tablename__ = "cameras"

    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    # AES-256 Fernet ciphertext (FR-M02-05, `app.core.crypto`). 2048 because
    # Fernet output is base64 and runs ~1.4x the plaintext plus an envelope.
    rtsp_url_encrypted: Mapped[str] = mapped_column(String(2048), nullable=False)
    gps_lat: Mapped[float] = mapped_column(Float, nullable=False)
    gps_lng: Mapped[float] = mapped_column(Float, nullable=False)
    # **Which part of the estate this camera watches — a label, not a link.**
    #
    # This was `zone_id`, a foreign key into `zones`, and it was the wrong half
    # of drift item **D36**. `zones.camera_id` says *whose frame a polygon is
    # drawn in* and is load-bearing; this column said *which area a camera
    # covers*, which two cameras on one stretch of wall legitimately share. One
    # name for two relationships made them look like one, and the pair was a
    # real cycle needing `use_alter` and a two-phase seed.
    #
    # It also made **FR-M02-04a** wrong: a singular id pointing the wrong way
    # meant a camera going dark consulted one zone's arming schedule, and on
    # this estate not always the zone in its own frame. Migration 018 has the
    # measurements. Covering zones are now resolved from `zones.camera_id`.
    #
    # Free text, because an estate area is what the society calls it. A table
    # of areas would be a second thing to keep in step with the map, and
    # nothing joins on it.
    area: Mapped[str | None] = mapped_column(String(255), nullable=True)
    frame_skip: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    status: Mapped[CameraStatus] = mapped_column(
        Enum(CameraStatus, name="camerastatus", values_callable=enum_values),
        default=CameraStatus.HEALTHY,
        nullable=False,
    )
    last_heartbeat: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # BDR-006 removed PTZ auto-tracking: moving a camera invalidates the MOG2
    # background model, blinding the stage that decides what is worth looking at.
    #
    # prefer_substream lets M02 ingest the camera's lower-resolution stream
    # (FR-M02-03). This is why zone polygons are stored normalised rather than
    # in pixels — the two streams do not share a resolution.
    prefer_substream: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # The sub-stream's own address (migration 023), encrypted like the main one.
    # Cameras serve their low-resolution profile at a separate path, so the
    # preference above had nothing to switch to until this existed; with it set
    # and preferred, the pipeline ingests the sub-stream (FR-M02-03).
    rtsp_substream_url_encrypted: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    @property
    def has_substream(self) -> bool:
        return self.rtsp_substream_url_encrypted is not None

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

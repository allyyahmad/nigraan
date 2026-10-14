"""Zone — a restricted region of a camera frame, plus the hours it is restricted.

Closes drift item **D10**.

Zones are how Intrusion is detected. Per **BDR-003** the learned classifier has
**four** classes and Intrusion is not among them: it is a deterministic
predicate — was a person's ground point inside an active polygon during that
polygon's active hours (FR-M03-08). Nothing about this table is advisory; it is
the entire feature.

Read by M03's rule engine, written only by M13 (see MODULES_v2 M03 §data
ownership). An incident raised this way carries `source = ZONE_RULE`, which is
the only reliable way to tell it apart from a model detection.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_values
from app.models.incident import IncidentPriority


class Zone(Base):
    __tablename__ = "zones"

    zone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)

    # **The camera whose frame this polygon is drawn in.**
    #
    # A polygon is stored in normalised frame coordinates, which describe a
    # region of one camera's view and mean nothing without it. Until this
    # column existed the only link was `cameras.zone_id` (now `cameras.area`),
    # pointing the other way and allowing exactly one zone per camera — so an
    # operator could draw the gate or the flower bed but not both, the normal case
    # (IDEA.md 102: "configurable per camera", 235: "draws zone polygons").
    # `ZoneRuleEngine.evaluate()` had always taken a *set* of zone ids for
    # "the zones covering this camera"; the schema could not supply one.
    #
    # CASCADE: the polygon is meaningless once its camera is gone. Incidents
    # keep their own `zone_id` and are unaffected.
    camera_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        # **No `use_alter` since migration 018.** It was there because
        # `cameras.zone_id` pointed back here, which SQLAlchemy could not
        # topologically sort and warned it might refuse outright. That column
        # is now `cameras.area`, a label with no foreign key, so this is the
        # only edge between the two tables and the cycle is gone — along with
        # the seed's second pass. See drift item **D36**.
        ForeignKey("cameras.camera_id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # Polygon vertices as [[x, y], ...] in **normalised** frame coordinates,
    # each in [0, 1].
    #
    # Normalised rather than pixel coordinates because FR-M02-03 lets M02
    # ingest a camera's sub-stream, which has a different resolution from its
    # main stream. A polygon stored in pixels would silently describe a
    # different region of the scene the moment ingestion switched streams —
    # and a misconfigured zone produces constant intrusion alerts, which is
    # risk M03-R6.
    #
    # JSONB, not PostGIS: these are points in a camera frame, not on the earth,
    # and the point-in-polygon test runs in the pipeline with Shapely
    # (TECH_STACK_REVIEW §11). A geospatial extension would buy nothing.
    polygon: Mapped[list] = mapped_column(JSONB, nullable=False)

    # A list of ZoneSchedule objects — see app/schemas/zone.py for the shape
    # and its validation. Each entry is {days: [0-6], start_time, end_time}
    # with 0 = Sunday, times as 'HH:MM', and a window may wrap midnight.
    #
    # Stored as JSON on the zone rather than as a `zone_schedules` table,
    # per the ERD (SRS_v2 §7.1) and §7.4's index plan, which lists no such
    # table. The schedule is only ever read as a whole, alongside its zone,
    # by an in-memory rule engine that caches it — so a child table would add
    # a join and a second write path to buy nothing. Drift item D10's wording
    # ("Zone, ZoneSchedule models") describes two shapes, not two tables.
    #
    # An empty list means the zone is never active, not always active. A zone
    # restricted around the clock carries one window of 00:00–23:59.
    active_schedule: Mapped[list] = mapped_column(JSONB, nullable=False, server_default="[]")

    # Priority for incidents this zone raises. Reuses the existing
    # `incidentpriority` Postgres type; a parallel type with the same four
    # values would be a second thing to keep in step.
    default_priority: Mapped[IncidentPriority] = mapped_column(
        Enum(IncidentPriority, name="incidentpriority", values_callable=enum_values),
        default=IncidentPriority.MEDIUM,
        nullable=False,
    )

    # Guard zones suppress weapon signals for a carrier inside them during a
    # registered guard shift (FR-M03-10) — a guard's own sidearm must not
    # raise the priority of every alert on their patrol route. Suppression is
    # by zone and shift only; appearance matching is forbidden (BDR-007).
    is_guard_zone: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Soft delete. The rule engine skips inactive zones, but incidents already
    # raised keep a resolvable `zone_id`, so deleting the row outright would
    # strip context from historical incidents.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

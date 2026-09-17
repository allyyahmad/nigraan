"""Bounded payloads for narration and briefing — FR-M12-03, FR-M12-04.

**The bound is the requirement, not an optimisation.** FR-M12-03:

> Generate plain-English incident narrative from a **bounded structured
> payload** assembled by the backend (incident record, event log, trail summary,
> guard outcome). The model SHALL NOT receive database access, arbitrary rows,
> or free-form retrieval.

So this module is the *only* thing that touches the database on the narration
path, and what it returns is a frozen dataclass with a closed field set. A
narrator — deterministic today, a local model at task 6.3 — is handed one of
these and nothing else: no session, no query function, no incident id it could
look something else up with. `test_assistant_narration.py` asserts that by
inspecting the narrator's call signature, because "we just won't pass it a
session" is a convention and this needs to be a property.

**Why that matters more here than it looks.** BDR-005 removed free-form SQL from
the query skill; narration is the other door into the same data, and a model
that could ask follow-up questions of the database would put it straight back.
The payload is the door being nailed shut.

**FR-M12-12 is the reason the payload is small as well as closed.** Incident
specifics do not leave the premises by default, and if cloud generation is ever
enabled (FR-M12-13) the camera names, zone names and identifiers have to be
redactable. A payload assembled here as a typed structure can be redacted field
by field; a blob of joined rows cannot.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.camera import Camera, CameraStatus
from app.models.incident import Incident, IncidentEvent, IncidentStatus
from app.models.person import PersonSighting
from app.models.zone import Zone
from app.pipeline.reid.trail import Trail, TrailPoint, find_blind_spots


@dataclass(frozen=True, slots=True)
class NarrationPayload:
    """Everything a narrator is allowed to know about one incident.

    Frozen and closed. A narrator that wants another fact has to come back here
    and have it added — which is a code change with a review, and is the point.
    """

    incident_id: uuid.UUID
    crime_class: str
    source: str
    priority: str
    status: str
    confidence: float
    weapon_signal: bool
    detected_at: datetime
    onset_at: datetime | None
    camera_name: str
    zone_name: str | None
    #: `(when, what, who)` per FR-M12-03's "event log", already ordered.
    timeline: tuple[tuple[datetime, str, str], ...] = ()
    guard_outcome: str | None = None
    dismissal_reason: str | None = None
    #: FR-M12-03 names a trail summary. Re-ID is task **5.10** and does not
    #: exist, so this is `None` and the narrator says nothing about movement
    #: rather than inventing a journey. Kept in the shape now so 5.10 fills a
    #: field rather than changing the contract.
    trail_summary: str | None = None
    auto_verified: bool = False
    unassignable: bool = False


@dataclass(frozen=True, slots=True)
class BriefingPayload:
    """FR-M12-04's six facts, plus the comparison that makes them mean anything."""

    generated_at: datetime
    window_start: datetime
    window_end: datetime
    #: Counts keyed by class and by priority.
    by_class: dict[str, int] = field(default_factory=dict)
    by_priority: dict[str, int] = field(default_factory=dict)
    total: int = 0
    dismissed: int = 0
    resolved: int = 0
    #: Cameras by status — FR-M12-04's "camera health".
    camera_health: dict[str, int] = field(default_factory=dict)
    #: Still needing attention, as `(incident_id, class, priority, camera)`.
    unresolved: tuple[tuple[uuid.UUID, str, str, str], ...] = ()
    busiest_zone: str | None = None
    busiest_camera: str | None = None
    #: **The comparison FR-M12-04 asks for.** A count with nothing to compare it
    #: to tells a manager nothing: eleven incidents is calm or alarming
    #: depending entirely on what eleven usually is.
    trailing_7day_average: float = 0.0

    @property
    def dismissal_rate(self) -> float:
        return (self.dismissed / self.total) if self.total else 0.0

    @property
    def versus_average(self) -> float:
        """How far from normal, as a multiple. `1.0` is an ordinary night."""
        return (self.total / self.trailing_7day_average) if self.trailing_7day_average else 0.0


async def trail_summary_for(db: AsyncSession, incident: Incident) -> str | None:
    """One sentence about movement — FR-M12-03's `trail_summary`, closing **O-12**.

    **Only for an incident somebody has linked to a person.** FR-M04-04a is
    explicit that a trail's subject is chosen explicitly, and a narrator has no
    operator to do the choosing — a briefing generated at 06:00 has nobody at
    all. Running a fresh Re-ID search here and summarising whatever came back
    would put a guessed subject into prose, in the one place where no one would
    see the guess being made. So this reads `incidents.person_id` and returns
    `None` when it is unset, which is every incident today.

    Derived from `person_sightings` rather than from the Redis index, and that
    is deliberate too: the index expires in hours (FR-M04-03) while a briefing
    may describe a night that has already ended. The sightings are the durable
    record; the vectors were only ever how they were found.
    """
    if incident.person_id is None:
        return None

    rows = (
        (
            await db.execute(
                select(PersonSighting)
                .where(PersonSighting.person_id == incident.person_id)
                .order_by(PersonSighting.ts)
            )
        )
        .scalars()
        .all()
    )
    if len(rows) < 2:
        # One sighting is not a journey, and "seen once" is already implied by
        # the incident itself.
        return None

    points = [
        TrailPoint(
            sighting_id=row.sighting_id,
            camera_id=row.camera_id,
            ts=row.ts,
            score=row.cosine_score or 1.0,
            is_subject=row.incident_id == incident.incident_id,
        )
        for row in rows
    ]
    trail = Trail(
        subject_sighting_id=points[0].sighting_id,
        points=points,
        blind_spots=find_blind_spots(points),
        threshold=settings.REID_SIMILARITY_THRESHOLD,
        window=timedelta(minutes=settings.REID_TRAIL_MINUTES),
    )
    return trail.summary()


async def narration_payload(db: AsyncSession, incident_id: uuid.UUID) -> NarrationPayload | None:
    """Assemble one incident's payload. `None` when there is no such incident.

    Three queries and no more. Everything a narrator sees is decided here.
    """
    incident = (
        await db.execute(select(Incident).where(Incident.incident_id == incident_id))
    ).scalar_one_or_none()
    if incident is None:
        return None

    camera_name = (
        await db.execute(select(Camera.name).where(Camera.camera_id == incident.camera_id))
    ).scalar_one_or_none()

    zone_name = None
    if incident.zone_id is not None:
        zone_name = (
            await db.execute(select(Zone.name).where(Zone.zone_id == incident.zone_id))
        ).scalar_one_or_none()

    events = (
        (
            await db.execute(
                select(IncidentEvent)
                .where(IncidentEvent.incident_id == incident_id)
                .order_by(IncidentEvent.ts)
            )
        )
        .scalars()
        .all()
    )

    return NarrationPayload(
        incident_id=incident.incident_id,
        crime_class=incident.crime_class.value,
        source=incident.source.value,
        priority=incident.priority.value,
        status=incident.status.value,
        confidence=incident.confidence,
        weapon_signal=incident.weapon_signal,
        detected_at=incident.detection_time,
        onset_at=incident.event_onset_time,
        # The id rather than a blank when a camera has been deleted: an incident
        # that outlived its camera still happened somewhere.
        camera_name=camera_name or str(incident.camera_id)[:8],
        zone_name=zone_name,
        timeline=tuple(
            (event.ts, event.event_type, event.actor_role or "SYSTEM") for event in events
        ),
        guard_outcome=incident.guard_outcome.value if incident.guard_outcome else None,
        dismissal_reason=incident.dismissal_reason.value if incident.dismissal_reason else None,
        auto_verified=incident.auto_verified,
        unassignable=incident.unassignable,
        trail_summary=await trail_summary_for(db, incident),
    )


#: What "overnight" means for the briefing. 18:00 the previous evening to 06:00,
#: which is the shift a handover actually covers — a calendar day would put the
#: interesting hours in the middle of the report rather than at its start.
OVERNIGHT_FROM_HOUR = 18
OVERNIGHT_TO_HOUR = 6


def overnight_window(now: datetime | None = None) -> tuple[datetime, datetime]:
    """The shift the morning briefing is about."""
    moment = now or datetime.now(timezone.utc)
    today = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    end = today + timedelta(hours=OVERNIGHT_TO_HOUR)
    if moment < end:
        # Before 06:00 the briefing is still about the shift now ending.
        end = moment
    return today - timedelta(hours=24 - OVERNIGHT_FROM_HOUR), end


async def briefing_payload(db: AsyncSession, *, now: datetime | None = None) -> BriefingPayload:
    """FR-M12-04's facts, assembled in one place.

    **Aggregates, never rows** — except the unresolved list, which is capped.
    A briefing is read in ninety seconds before a shift; a hundred lines of
    incident is not a briefing, it is the queue the operator already has.
    """
    start, end = overnight_window(now)

    rows = (
        await db.execute(
            select(Incident.crime_class, Incident.priority, Incident.status).where(
                Incident.detection_time >= start, Incident.detection_time < end
            )
        )
    ).all()

    by_class: dict[str, int] = {}
    by_priority: dict[str, int] = {}
    dismissed = resolved = 0
    for crime_class, priority, status in rows:
        by_class[crime_class.value] = by_class.get(crime_class.value, 0) + 1
        by_priority[priority.value] = by_priority.get(priority.value, 0) + 1
        if status is IncidentStatus.DISMISSED:
            dismissed += 1
        elif status is IncidentStatus.RESOLVED:
            resolved += 1

    health = dict(
        (
            await db.execute(
                select(Camera.status, func.count())
                .where(Camera.is_active.is_(True))
                .group_by(Camera.status)
            )
        ).all()
    )

    unresolved = (
        await db.execute(
            select(Incident.incident_id, Incident.crime_class, Incident.priority, Camera.name)
            .join(Camera, Camera.camera_id == Incident.camera_id)
            .where(
                Incident.detection_time >= start,
                Incident.detection_time < end,
                Incident.status.not_in([IncidentStatus.RESOLVED, IncidentStatus.DISMISSED]),
            )
            .order_by(Incident.detection_time.desc())
            .limit(10)
        )
    ).all()

    busiest_camera = (
        await db.execute(
            select(Camera.name)
            .join(Incident, Incident.camera_id == Camera.camera_id)
            .where(Incident.detection_time >= start, Incident.detection_time < end)
            .group_by(Camera.name)
            .order_by(func.count().desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    busiest_zone = (
        await db.execute(
            select(Zone.name)
            .join(Incident, Incident.zone_id == Zone.zone_id)
            .where(Incident.detection_time >= start, Incident.detection_time < end)
            .group_by(Zone.name)
            .order_by(func.count().desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    # The trailing average excludes the window being reported, or tonight's
    # spike would raise the very number it is supposed to be measured against
    # and a bad night would look ordinary.
    prior = (
        await db.execute(
            select(func.count()).where(
                Incident.detection_time >= start - timedelta(days=7),
                Incident.detection_time < start,
            )
        )
    ).scalar_one()

    return BriefingPayload(
        generated_at=now or datetime.now(timezone.utc),
        window_start=start,
        window_end=end,
        by_class=by_class,
        by_priority=by_priority,
        total=len(rows),
        dismissed=dismissed,
        resolved=resolved,
        camera_health={
            (status.value if isinstance(status, CameraStatus) else str(status)): count
            for status, count in health.items()
        },
        unresolved=tuple(
            (incident_id, crime_class.value, priority.value, camera)
            for incident_id, crime_class, priority, camera in unresolved
        ),
        busiest_zone=busiest_zone,
        busiest_camera=busiest_camera,
        trailing_7day_average=prior / 7.0,
    )


__all__ = [
    "BriefingPayload",
    "NarrationPayload",
    "briefing_payload",
    "narration_payload",
    "overnight_window",
]

"""The manager's review and the AI's record — F6, B6 and B9.

**B6: where and when, from incidents a person verified.** The heatmap, the
trends and patrol planning count incidents that reached `VERIFIED` (whatever
happened after), never those still awaiting a decision or dismissed: a map of
false alarms would send patrols after the camera that sees most shadows.
Patrol planning is counts and recency only, with no risk score (FR-M09-03):
a score would claim to know which corner is dangerous, which nothing here can
support. Hours and weekdays are the estate's own (Asia/Karachi).

**B9: only what the estate records.** Per-class precision, recall and F1, the
confusion matrix, the three test sets, the scene-bias ablation, low-light and
Re-ID Rank-1 all come from evaluation runs of trained models, and none has run
yet (`IMPLEMENTATION_PLAN.md` 5.1 to 5.4): the answer says so instead of
inventing a figure. What the estate does record is reported: the false-alarm
rate from shadow mode per camera-hour (FR-M10-06), the alert rate per zone
(FR-M10-12) and the dismissal rate by day, flagged above 30 % (FR-M10-11).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.router import router
from app.auth.deps import require_role
from app.db.session import get_db
from app.models.camera import Camera
from app.models.incident import CrimeClass, Incident, IncidentStatus
from app.models.metrics import GatekeeperMetric
from app.models.shadow import ShadowAlert
from app.models.user import User, UserRole
from app.models.zone import Zone
from app.pipeline.gatekeeper.metrics import BUCKET_MINUTES

_REVIEWERS = (UserRole.SOCIETY_MANAGER, UserRole.SECURITY_COMMAND, UserRole.ADMIN)
Reviewer = Annotated[User, Depends(require_role(*_REVIEWERS))]
Days = Annotated[
    int,
    Query(
        ge=1, le=365, description="The window, in days; the page offers 7, 30 and 90 (FR-M09-01)"
    ),
]

#: Reached a person's verification, whatever happened after.
VERIFIED_EVER = (
    IncidentStatus.VERIFIED,
    IncidentStatus.DISPATCHED,
    IncidentStatus.ACKNOWLEDGED,
    IncidentStatus.ON_SCENE,
    IncidentStatus.RESOLVED,
)
TZ = "Asia/Karachi"
DISMISSAL_FLAG = 0.30


def _since(days: int) -> datetime:
    return datetime.now(timezone.utc) - timedelta(days=days)


# ── B6 ───────────────────────────────────────────────────────────────────────


class HeatPoint(BaseModel):
    camera_id: str
    name: str
    lat: float
    lng: float
    count: int


class Heatmap(BaseModel):
    days: int
    crime_class: str | None
    total: int
    points: list[HeatPoint]


@router.get("/heatmap", response_model=Heatmap)
async def heatmap(
    _: Reviewer,
    db: Annotated[AsyncSession, Depends(get_db)],
    days: Days = 30,
    crime_class: CrimeClass | None = None,
) -> Heatmap:
    """Verified incidents per camera position, for the map (FR-M09-01, FR-M08-07)."""
    query = (
        select(
            Camera.camera_id,
            Camera.name,
            Camera.gps_lat,
            Camera.gps_lng,
            func.count(Incident.incident_id),
        )
        .join(Incident, Incident.camera_id == Camera.camera_id)
        .where(Incident.detection_time >= _since(days), Incident.status.in_(VERIFIED_EVER))
        .group_by(Camera.camera_id)
        .order_by(func.count(Incident.incident_id).desc())
    )
    if crime_class is not None:
        query = query.where(Incident.crime_class == crime_class)
    rows = (await db.execute(query)).all()
    points = [
        HeatPoint(camera_id=str(c), name=n, lat=la, lng=lo, count=k) for c, n, la, lo, k in rows
    ]
    return Heatmap(
        days=days,
        crime_class=crime_class.value if crime_class else None,
        total=sum(p.count for p in points),
        points=points,
    )


class Trends(BaseModel):
    days: int
    total: int
    #: 24 counts, midnight first, in the estate's time.
    by_hour: list[int]
    #: 7 counts, Monday first.
    by_weekday: list[int]
    #: The last twelve months, oldest first: ("2026-10", count).
    by_month: list[tuple[str, int]]
    peak_hour: int | None
    peak_weekday: int | None


@router.get("/trends", response_model=Trends)
async def trends(
    _: Reviewer, db: Annotated[AsyncSession, Depends(get_db)], days: Days = 30
) -> Trends:
    """When verified incidents happen: by hour, weekday and month, with peaks (FR-M09-02)."""
    local = func.timezone(TZ, Incident.detection_time)
    window = [Incident.detection_time >= _since(days), Incident.status.in_(VERIFIED_EVER)]
    hour_of = func.extract("hour", local)
    day_of = func.extract("isodow", local)
    month_of = func.to_char(local, "YYYY-MM")

    by_hour = [0] * 24
    hours = await db.execute(select(hour_of, func.count()).where(*window).group_by(hour_of))
    for hour, count in hours.all():
        by_hour[int(hour)] = count
    by_weekday = [0] * 7
    weekdays = await db.execute(select(day_of, func.count()).where(*window).group_by(day_of))
    for dow, count in weekdays.all():
        by_weekday[int(dow) - 1] = count
    year_ago = datetime.now(timezone.utc) - timedelta(days=365)
    months = await db.execute(
        select(month_of, func.count())
        .where(Incident.detection_time >= year_ago, Incident.status.in_(VERIFIED_EVER))
        .group_by(month_of)
        .order_by(month_of)
    )
    by_month = [(month, count) for month, count in months.all()]
    total = sum(by_hour)
    return Trends(
        days=days,
        total=total,
        by_hour=by_hour,
        by_weekday=by_weekday,
        by_month=by_month,
        peak_hour=by_hour.index(max(by_hour)) if total else None,
        peak_weekday=by_weekday.index(max(by_weekday)) if total else None,
    )


class PatrolPlace(BaseModel):
    name: str
    kind: Literal["camera", "zone"]
    count: int
    last_seen: datetime


class PatrolHour(BaseModel):
    #: The first hour of a three-hour window, in the estate's time.
    start_hour: int
    count: int


class Patrol(BaseModel):
    days: int
    hours: list[PatrolHour]
    places: list[PatrolPlace]


@router.get("/patrol", response_model=Patrol)
async def patrol(
    _: Reviewer, db: Annotated[AsyncSession, Depends(get_db)], days: Days = 30
) -> Patrol:
    """Where and when to walk: the busiest three-hour windows and places, by
    count and how recently, with no risk score (FR-M09-03)."""
    t = await trends(_, db, days)
    windows = [
        PatrolHour(start_hour=h, count=sum(t.by_hour[(h + i) % 24] for i in range(3)))
        for h in range(24)
    ]
    hours = sorted(windows, key=lambda w: -w.count)[:3] if t.total else []

    window = [Incident.detection_time >= _since(days), Incident.status.in_(VERIFIED_EVER)]
    cameras = (
        await db.execute(
            select(Camera.name, func.count(Incident.incident_id), func.max(Incident.detection_time))
            .join(Incident, Incident.camera_id == Camera.camera_id)
            .where(*window)
            .group_by(Camera.name)
        )
    ).all()
    zones = (
        await db.execute(
            select(Zone.name, func.count(Incident.incident_id), func.max(Incident.detection_time))
            .join(Incident, Incident.zone_id == Zone.zone_id)
            .where(*window)
            .group_by(Zone.name)
        )
    ).all()
    places = [
        PatrolPlace(name=n, kind="camera", count=k, last_seen=last) for n, k, last in cameras
    ] + [PatrolPlace(name=n, kind="zone", count=k, last_seen=last) for n, k, last in zones]
    places.sort(key=lambda p: (-p.count, -p.last_seen.timestamp()))
    return Patrol(days=days, hours=hours, places=places[:6])


# ── B9 ───────────────────────────────────────────────────────────────────────


class ShadowRate(BaseModel):
    alerts: int
    camera_hours: float
    per_camera_hour: float | None
    #: NFR-ACC-5's measure: unverified alerts per camera per 8-hour shift.
    per_camera_shift: float | None
    target_per_shift: float = 2.0


class ZoneRate(BaseModel):
    zone: str
    alerts: int
    per_day: float


class DismissalDay(BaseModel):
    day: str
    raised: int
    dismissed: int
    rate: float
    flagged: bool


class ModelReview(BaseModel):
    days: int
    #: Why per-class precision, recall and F1 and the rest are absent.
    evaluation: str
    #: The rule every accuracy figure is computed against (FR-M10-05).
    event_rule: str
    shadow: ShadowRate
    zones: list[ZoneRate]
    dismissals: list[DismissalDay]


#: SRS §9.1, word for word, as `EVAL_PLAN.md` §1 quotes it.
EVENT_RULE = (
    "A predicted event is a true positive if its time interval overlaps a ground-truth event of the "
    "same class within a ±5-second tolerance, matched one-to-one, greedily by start time."
)


@router.get("/model-review", response_model=ModelReview)
async def model_review(
    _: Reviewer, db: Annotated[AsyncSession, Depends(get_db)], days: Days = 30
) -> ModelReview:
    """What the estate records about how the AI is doing (FR-M10-06, -11, -12)."""
    since = _since(days)

    alerts = (
        await db.execute(
            select(func.count()).select_from(ShadowAlert).where(ShadowAlert.detected_at >= since)
        )
    ).scalar_one()
    buckets = (
        await db.execute(
            select(
                func.count(
                    func.distinct(
                        func.concat(GatekeeperMetric.camera_id, GatekeeperMetric.bucket_start)
                    )
                )
            ).where(GatekeeperMetric.shadow_mode.is_(True), GatekeeperMetric.bucket_start >= since)
        )
    ).scalar_one()
    camera_hours = buckets * BUCKET_MINUTES / 60
    per_hour = alerts / camera_hours if camera_hours else None
    shadow = ShadowRate(
        alerts=alerts,
        camera_hours=round(camera_hours, 1),
        per_camera_hour=round(per_hour, 3) if per_hour is not None else None,
        per_camera_shift=round(per_hour * 8, 2) if per_hour is not None else None,
    )

    zone_rows = (
        await db.execute(
            select(Zone.name, func.count(Incident.incident_id))
            .join(Incident, Incident.zone_id == Zone.zone_id)
            .where(Incident.detection_time >= since)
            .group_by(Zone.name)
            .order_by(func.count(Incident.incident_id).desc())
        )
    ).all()
    zones = [ZoneRate(zone=n, alerts=k, per_day=round(k / days, 2)) for n, k in zone_rows]

    local_day = func.to_char(func.timezone(TZ, Incident.detection_time), "YYYY-MM-DD")
    day_rows = (
        await db.execute(
            select(
                local_day,
                func.count(),
                func.count().filter(Incident.status == IncidentStatus.DISMISSED),
            )
            .where(Incident.detection_time >= since)
            .group_by(local_day)
            .order_by(local_day)
        )
    ).all()
    dismissals = [
        DismissalDay(
            day=day,
            raised=raised,
            dismissed=dismissed,
            rate=round(dismissed / raised, 3) if raised else 0.0,
            flagged=bool(raised) and dismissed / raised > DISMISSAL_FLAG,
        )
        for day, raised, dismissed in day_rows
    ]

    return ModelReview(
        days=days,
        evaluation=(
            "No evaluation run is recorded yet. Per-class precision, recall and F1, the confusion matrix, "
            "the three test sets, the scene-bias control, low light and re-identification come from "
            "evaluating the trained models, which has not happened."
        ),
        event_rule=EVENT_RULE,
        shadow=shadow,
        zones=zones,
        dismissals=dismissals,
    )

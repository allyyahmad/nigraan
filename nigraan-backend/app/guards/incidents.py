"""What a guard is allowed to see and do — FR-M11-03/04/07, task 4.9.

**A guard cannot call `/incidents`, and that is correct.** The listing endpoint
is gated to OPERATOR, SECURITY_COMMAND and ADMIN: a field guard has no business
reading the whole estate's incident queue. But FR-M11-03 puts an
"active-assignment card" on their home screen and FR-M11-04 gives them an
incident detail view, so they need *their own*. `GET /guards/me/incidents` is
that, and the filter is not a parameter the client chooses — it is the token.

The guard app has been calling `/incidents/my` against a mock since it was
written. This is the real thing under a name that matches the rest of the
first-person surface (`/guards/me/duty`, `/guards/me/location`).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.rls import system_scope
from app.db.session import get_db
from app.incidents.duty import haversine_metres
from app.incidents.service import create_incident
from app.incidents.socketio_emitter import RealtimeEmitter
from app.incidents.state_machine import transitions_for
from app.models.camera import Camera
from app.models.incident import (
    CrimeClass,
    Incident,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
)
from app.models.panic import PanicAlert, PanicSource
from app.models.user import User, UserRole
from app.notifications.service import notify_panic, notify_raised
from app.schemas.guard import GuardIncident, PanicOut, PanicRequest
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

router = APIRouter(prefix="/guards/me", tags=["guards"])

#: Statuses a guard still has something to do about. A resolved incident is
#: history; their home screen is a work list, not an archive.
_ACTIVE = (
    IncidentStatus.DISPATCHED,
    IncidentStatus.ACKNOWLEDGED,
    IncidentStatus.ON_SCENE,
)


@router.get("/incidents", response_model=list[GuardIncident])
async def my_incidents(
    user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
    active_only: bool = True,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[GuardIncident]:
    """The incidents assigned to *this* guard — FR-M11-03, FR-M11-04.

    **Scoped by the token, never by a parameter.** A `guard_id` in the query
    string would let any guard read any other's assignments, and the guard app's
    mock has been passing one since it was written.
    """
    query = select(Incident).where(Incident.guard_id == user.user_id)
    if active_only:
        query = query.where(Incident.status.in_(_ACTIVE))
    rows = (
        (await db.execute(query.order_by(Incident.detection_time.desc()).limit(limit)))
        .scalars()
        .all()
    )
    camera_ids = {incident.camera_id for incident in rows}
    cameras = (
        {
            c.camera_id: c
            for c in (
                await db.execute(select(Camera).where(Camera.camera_id.in_(camera_ids)))
            ).scalars()
        }
        if camera_ids
        else {}
    )
    out: list[GuardIncident] = []
    for incident in rows:
        camera = cameras.get(incident.camera_id)
        item = GuardIncident.model_validate(
            {
                "incident_id": incident.incident_id,
                "camera_id": incident.camera_id,
                "crime_class": incident.crime_class.value,
                "priority": incident.priority.value,
                "status": incident.status.value,
                "source": incident.source.value,
                "detection_time": incident.detection_time,
                "guard_id": incident.guard_id,
                # From the server's table, so the app keeps no copy of its own.
                "allowed_transitions": [
                    s.value for s in transitions_for(incident.status, UserRole.FIELD_GUARD)
                ],
                "camera_name": camera.name if camera else None,
                "camera_area": camera.area if camera else None,
                "lat": camera.gps_lat if camera else None,
                "lng": camera.gps_lng if camera else None,
            }
        )
        out.append(item)
    return out


async def _camera_for_panic(
    db: AsyncSession, user: User, lat: float | None, lng: float | None
) -> uuid.UUID | None:
    """Which camera this alarm belongs to.

    **The guard does not choose it.** They are running, or hiding, or holding a
    phone one-handed; asking them which camera covers this corner of the estate
    is a question only a map can answer. In order of confidence:

    1. The camera nearest the position they just sent.
    2. The camera nearest their last stored fix — they were somewhere recently.
    3. The camera of whatever they are currently assigned to.

    `None` only when all three are empty, which means the system knows nothing
    about where this guard is and says so rather than picking one at random.
    """
    if lat is None or lng is None:
        lat, lng = user.last_lat, user.last_lng

    if lat is not None and lng is not None:
        cameras = (
            (await db.execute(select(Camera).where(Camera.is_active.is_(True)))).scalars().all()
        )
        if cameras:
            nearest = min(cameras, key=lambda c: haversine_metres(lat, lng, c.gps_lat, c.gps_lng))
            return nearest.camera_id

    assigned = (
        await db.execute(
            select(Incident.camera_id)
            .where(Incident.guard_id == user.user_id, Incident.status.in_(_ACTIVE))
            .order_by(Incident.detection_time.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    return assigned


@router.post("/panic", response_model=PanicOut, status_code=status.HTTP_201_CREATED)
async def panic(
    body: PanicRequest,
    user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> PanicOut:
    """FR-M11-07: a guard calling for help.

    **The alert row is written before the incident**, and if incident creation
    then fails the row still stands. The fact that somebody pressed the button
    is the part that must not be lost; the incident is the response to it.

    **The incident is CRITICAL and enters `VERIFIED`** — FR-M06-02a's fast path,
    with no human asked to confirm that a guard pressing panic meant it. That
    also auto-dispatches it, and the guard who pressed is **excluded from the
    candidates**: FR-M11-07a fans this out to *other* guards, and the nearest
    on-duty guard to a panicking guard is, by construction, themselves.

    Idempotent on `client_action_id`, because FR-M11-08's offline queue replays
    and a pressed button must not become two CRITICAL incidents.
    """
    if body.client_action_id:
        existing = (
            await db.execute(
                select(PanicAlert).where(PanicAlert.client_action_id == body.client_action_id)
            )
        ).scalar_one_or_none()
        if existing is not None:
            log.info("panic %s replayed; returning the original", body.client_action_id)
            return PanicOut.model_validate(existing)

    camera_id = await _camera_for_panic(db, user, body.lat, body.lng)
    if camera_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Cannot place this alert: no position was sent, none is stored for you, "
                "and you have no active assignment."
            ),
        )

    alert = PanicAlert(
        user_id=user.user_id,
        lat=body.lat,
        lng=body.lng,
        source=PanicSource.MOBILE,
        client_action_id=body.client_action_id,
        ts=datetime.now(timezone.utc),
    )
    db.add(alert)
    await db.flush()

    incident = await create_incident(
        db,
        {
            "camera_id": camera_id,
            "crime_class": CrimeClass.UNCLASSIFIED,
            # A guard pressed a button. No model ran, and `confidence` is
            # meaningless here — the same reasoning the zone rule and the
            # camera-loss event already follow.
            "confidence": 0.0,
            "source": IncidentSource.PANIC,
            "priority": IncidentPriority.CRITICAL,
            "detection_time": alert.ts,
        },
        exclude_guard=user.user_id,
    )
    alert.incident_id = incident.incident_id
    # **The read-back is part of the same operation, and needs the same
    # scope.** The incident this guard just raised carries `guard_id = NULL`,
    # so `incidents_select_guard` does not match it and the guard cannot see
    # the row they caused. Without this, `refresh` raised
    # `InvalidRequestError: Could not refresh instance` *after* a successful
    # commit — the alarm was recorded and the response was a 500, which is the
    # worst possible way for a panic button to fail.
    async with system_scope(db):
        await db.commit()
        await db.refresh(alert)
        await db.refresh(incident)

    log.critical(
        "PANIC: %s (%s) pressed the button at %s,%s — incident %s raised",
        user.full_name,
        user.email,
        body.lat,
        body.lng,
        incident.incident_id,
    )

    # Announced and notified on the same paths everything else uses, so a panic
    # cannot reach a surface the rest of the system does not.
    try:
        await RealtimeEmitter().incident_created(incident)
        # Verified on raising, as every CRITICAL is: the rooms and the alert
        # email, then the dispatch to the guard sent to help.
        async with system_scope(db):
            await notify_raised(db, redis, incident)
        # Every other guard on duty, not only the one sent (FR-M11-07a). The
        # guard may not read the other guards' rows, so this runs as the system.
        async with system_scope(db):
            await notify_panic(db, redis, incident, user.user_id, user.full_name)
    except Exception:
        log.exception("panic incident %s raised but not announced", incident.incident_id)

    return PanicOut.model_validate(alert)

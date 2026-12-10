"""Lookout: share the people being followed with every guard on duty.

The guard dispatched to an incident can miss a suspect who has already moved on; the guards near
where he went next cannot see him unless they are told. So the control room can *share* the people
it chose in the suspect trail. Every on-duty guard's app then shows, for each of them:

* the whole-body picture of that person, **face blurred** (the same crop the trail shows), and
* where the trail last placed them, camera and time, updating as the trail does.

**Decided by a person, and narrow.** Only the operator's chosen subjects are shared (never the
system's suggestions on their own), the sharing is audited, it reaches only guards on duty, and it
ends by itself when the incident is resolved or dismissed (or after `LOOKOUT_HOURS`). The face stays
blurred: an unblurred face for the field is a decision for Security Command, not built here.

Kept in Redis, not the database: a lookout is live operational state that expires with the
incident, and the audit log is where the record of who shared what, and when, is kept.
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.models.camera import Camera
from app.models.incident import Incident, IncidentStatus
from app.models.person import PersonSighting
from app.models.user import DutyStatus, User, UserRole
from app.utils.audit import audit_log
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

LOOKOUT_KEY = "lookout:{incident_id}"
LOOKOUT_INDEX = "lookout:active"
LOOKOUT_HOURS = 4
MAX_SUBJECTS = 6
#: Where each shared person was seen, most recent first; the phone shows the first few.
MAX_PLACES = 4
CLOSED = {IncidentStatus.RESOLVED, IncidentStatus.DISMISSED}

Sharer = Annotated[
    User, Depends(require_role(UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN))
]
Guard = Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))]

incidents_router = APIRouter(prefix="/incidents", tags=["reid"])
guards_router = APIRouter(prefix="/guards", tags=["guards"])


class LookoutShare(BaseModel):
    subject_sighting_ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_SUBJECTS)


class LookoutState(BaseModel):
    incident_id: uuid.UUID
    shared: bool
    subject_sighting_ids: list[uuid.UUID] = []
    shared_at: datetime | None = None
    shared_by: str | None = None


class LookoutPlace(BaseModel):
    camera_name: str
    area: str | None = None
    last_seen: datetime
    confirmed: bool
    snapshot_url: str | None = None


class LookoutPerson(BaseModel):
    subject_sighting_id: uuid.UUID
    snapshot_url: str | None = None
    last_seen: LookoutPlace | None = None
    places: list[LookoutPlace] = []


class LookoutOut(BaseModel):
    incident_id: uuid.UUID
    crime_class: str
    camera_name: str
    area: str | None = None
    detection_time: datetime
    shared_at: datetime
    people: list[LookoutPerson]


async def _read(redis, incident_id: uuid.UUID) -> dict | None:
    raw = await redis.get(LOOKOUT_KEY.format(incident_id=incident_id))
    return json.loads(raw) if raw else None


async def _on_duty_guards(db: AsyncSession) -> list[uuid.UUID]:
    rows = await db.execute(
        select(User.user_id).where(
            User.role == UserRole.FIELD_GUARD,
            User.is_active.is_(True),
            User.duty_status.in_((DutyStatus.ON_DUTY, DutyStatus.ON_SCENE)),
        )
    )
    return [r for (r,) in rows.all()]


async def _tell_guards(db: AsyncSession, incident_id: uuid.UUID, *, shared: bool) -> None:
    """One small event per on-duty guard, in their own room; the app then asks for the details.

    `shared` says which way it changed: the phone buzzes for a share, not for an ending.
    """
    from app.incidents.socketio_emitter import RealtimeEmitter

    emitter = RealtimeEmitter()
    for guard_id in await _on_duty_guards(db):
        try:
            await emitter.emit_to_guard(
                guard_id, "lookout:updated", {"incident_id": str(incident_id), "shared": shared}
            )
        except Exception:  # a guard's socket being away must not undo the sharing
            log.warning("lookout for %s: could not notify guard %s", incident_id, guard_id)


@incidents_router.get("/{incident_id}/lookout", response_model=LookoutState)
async def lookout_state(incident_id: uuid.UUID, _user: Sharer) -> LookoutState:
    data = await _read(await get_redis(), incident_id)
    if not data:
        return LookoutState(incident_id=incident_id, shared=False)
    return LookoutState(
        incident_id=incident_id,
        shared=True,
        subject_sighting_ids=[uuid.UUID(s) for s in data["subjects"]],
        shared_at=datetime.fromisoformat(data["shared_at"]),
        shared_by=data.get("shared_by"),
    )


@incidents_router.put("/{incident_id}/lookout", response_model=LookoutState)
async def share_lookout(
    incident_id: uuid.UUID,
    body: LookoutShare,
    user: Sharer,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> LookoutState:
    """Share these people with every guard on duty (replaces an earlier share for this incident)."""
    incident = await db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This incident no longer exists.")
    if incident.status in CLOSED:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This incident is closed, so its people can no longer be shared.",
        )
    subjects = list(dict.fromkeys(body.subject_sighting_ids))
    found = (
        (await db.execute(select(PersonSighting).where(PersonSighting.sighting_id.in_(subjects))))
        .scalars()
        .all()
    )
    if len(found) != len(subjects) or any(s.camera_id != incident.camera_id for s in found):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Choose people seen on this incident's camera."
        )

    now = datetime.now(timezone.utc)
    data = {
        "subjects": [str(s) for s in subjects],
        "shared_at": now.isoformat(),
        "shared_by": user.full_name,
    }
    redis = await get_redis()
    await redis.set(
        LOOKOUT_KEY.format(incident_id=incident_id), json.dumps(data), ex=LOOKOUT_HOURS * 3600
    )
    await redis.sadd(LOOKOUT_INDEX, str(incident_id))
    await audit_log(
        db,
        action="LOOKOUT_SHARED",
        user_id=user.user_id,
        details={"incident_id": str(incident_id), "subjects": data["subjects"]},
    )
    await db.commit()
    await _tell_guards(db, incident_id, shared=True)
    return LookoutState(
        incident_id=incident_id,
        shared=True,
        subject_sighting_ids=subjects,
        shared_at=now,
        shared_by=user.full_name,
    )


@incidents_router.delete("/{incident_id}/lookout", response_model=LookoutState)
async def stop_lookout(
    incident_id: uuid.UUID, user: Sharer, db: Annotated[AsyncSession, Depends(get_db)]
) -> LookoutState:
    redis = await get_redis()
    await redis.delete(LOOKOUT_KEY.format(incident_id=incident_id))
    await redis.srem(LOOKOUT_INDEX, str(incident_id))
    await audit_log(
        db,
        action="LOOKOUT_STOPPED",
        user_id=user.user_id,
        details={"incident_id": str(incident_id)},
    )
    await db.commit()
    await _tell_guards(db, incident_id, shared=False)
    return LookoutState(incident_id=incident_id, shared=False)


async def _person(
    db: AsyncSession, incident: Incident, subject_id: uuid.UUID, cameras: dict[uuid.UUID, Camera]
) -> LookoutPerson | None:
    """The shared person: their picture, and where the trail places them, newest first."""
    from app.reid.router import _snapshot, incident_trail

    subject = await db.get(PersonSighting, subject_id)
    if subject is None:
        return None
    trail = await incident_trail(incident.incident_id, None, db, subject_sighting_id=subject_id)

    def place(camera_id, last_seen, confirmed, snapshot):
        cam = cameras.get(camera_id)
        return LookoutPlace(
            camera_name=cam.name if cam else "a camera",
            area=cam.area if cam else None,
            last_seen=last_seen,
            confirmed=confirmed,
            snapshot_url=snapshot,
        )

    places = [
        place(s.camera_id, s.last_seen, True, s.snapshot_url) for s in trail.stops if s.has_subject
    ]
    places += [place(p.camera_id, p.last_seen, False, p.snapshot_url) for p in trail.possible]
    places.sort(key=lambda p: p.last_seen, reverse=True)
    return LookoutPerson(
        subject_sighting_id=subject_id,
        snapshot_url=_snapshot(subject.snapshot_url),
        last_seen=places[0] if places else None,
        places=places[:MAX_PLACES],
    )


@guards_router.get("/me/lookouts", response_model=list[LookoutOut])
async def my_lookouts(_guard: Guard) -> list[LookoutOut]:
    """Every shared lookout of an open incident, for a guard on duty.

    **Read as the system, after authorising in Python.** Row-level security lets a guard read only
    the incidents assigned to them, so under their own identity every other incident looks absent
    and the lookout would be taken for closed. Here the caller has already been checked (a guard,
    on duty), and only what the control room chose to share is read: the incident's class and
    camera, and the shared people's trail. Nothing else of the incident leaves this function.
    """
    from app.db.rls import system_scope
    from app.db.session import SessionLocal

    if _guard.duty_status not in (DutyStatus.ON_DUTY, DutyStatus.ON_SCENE):
        return []  # off duty: nothing to look out for
    redis = await get_redis()
    out: list[LookoutOut] = []
    async with SessionLocal() as db, system_scope(db):
        cameras = {c.camera_id: c for c in (await db.execute(select(Camera))).scalars().all()}
        for raw_id in sorted(await redis.smembers(LOOKOUT_INDEX)):
            incident_id = uuid.UUID(raw_id.decode() if isinstance(raw_id, bytes) else raw_id)
            data = await _read(redis, incident_id)
            incident = await db.get(Incident, incident_id)
            if not data or incident is None or incident.status in CLOSED:
                # expired, or the incident is over: the lookout ends with it
                await redis.delete(LOOKOUT_KEY.format(incident_id=incident_id))
                await redis.srem(LOOKOUT_INDEX, str(incident_id))
                continue
            people = []
            for s in data["subjects"]:
                try:
                    person = await _person(db, incident, uuid.UUID(s), cameras)
                except Exception:
                    log.exception("lookout %s: could not build the trail for %s", incident_id, s)
                    person = None
                if person:
                    people.append(person)
            cam = cameras.get(incident.camera_id)
            out.append(
                LookoutOut(
                    incident_id=incident_id,
                    crime_class=getattr(incident.crime_class, "value", str(incident.crime_class)),
                    camera_name=cam.name if cam else "a camera",
                    area=cam.area if cam else None,
                    detection_time=incident.detection_time,
                    shared_at=datetime.fromisoformat(data["shared_at"]),
                    people=people,
                )
            )
    out.sort(key=lambda lookout: lookout.shared_at, reverse=True)
    return out


__all__ = ["guards_router", "incidents_router"]

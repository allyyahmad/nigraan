"""Duty state, GPS pings, and who is nearest — closing D33.

Three endpoints, and the split between them is about who is allowed to say what.

`POST /guards/me/duty` and `POST /guards/me/location` are **first-person only**.
The guard app's mock posts a `guard_id` in the body and task 4.9 is scheduled to
stop it; accepting one would let any guard put a colleague on duty, or take them
off it in the middle of an incident. The subject comes from the token, which is
why the paths say `me`.

`GET /guards/on-duty` and `GET /guards/nearest` are the other direction — what
the command dashboard reads to draw FR-M08-02's badges and pre-select
FR-M08-04's assignment. A guard does not get them: knowing where every colleague
is standing is a supervisor's view, not a peer's.

**Position freshness is reported, never assumed.** A fix from the start of a
shift is not a location, and a badge that claims otherwise sends someone to the
wrong gate. Every response that carries a position carries its age.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user, require_role
from app.db.session import get_db
from app.incidents.duty import POSITION_FRESH_SECONDS, candidates_for
from app.models.camera import Camera
from app.models.user import DutyStatus, User, UserRole
from app.schemas.guard import (
    DutyState,
    DutyUpdate,
    GuardOnDuty,
    NearestGuard,
    NearestGuardResponse,
    PositionUpdate,
    PushToken,
)

log = logging.getLogger(__name__)

router = APIRouter(prefix="/guards", tags=["guards"])

#: Who may see where the guards are. Not a guard: a colleague's position is a
#: supervisor's view.
_WATCHERS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)


def _age(stamped: datetime | None, now: datetime) -> float | None:
    if stamped is None:
        return None
    if stamped.tzinfo is None:
        stamped = stamped.replace(tzinfo=timezone.utc)
    return (now - stamped).total_seconds()


def _state(user: User, now: datetime | None = None) -> DutyState:
    moment = now or datetime.now(timezone.utc)
    age = _age(user.last_position_at, moment)
    out = DutyState.model_validate(user)
    out.position_fresh = age is not None and age <= POSITION_FRESH_SECONDS
    return out


@router.get("/me/duty", response_model=DutyState)
async def my_duty(
    user: Annotated[User, Depends(get_current_user)],
) -> DutyState:
    """A guard's own shift state. Anyone may ask about themselves."""
    return _state(user)


@router.post("/me/duty", response_model=DutyState)
async def set_my_duty(
    body: DutyUpdate,
    user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DutyState:
    """Go on or off shift — FR-M11-03's toggle.

    Going **off** duty clears the stored position. A guard who has finished
    their shift should not still be a dot on a map, and a stale fix left behind
    is exactly the kind of thing that ranks somebody "nearest" an hour after
    they went home.
    """
    now = datetime.now(timezone.utc)
    previous = user.duty_status
    user.duty_status = body.status
    user.duty_changed_at = now

    if body.status is DutyStatus.OFF_DUTY:
        user.last_lat = user.last_lng = None
        user.last_position_at = None
    elif body.lat is not None and body.lng is not None:
        user.last_lat, user.last_lng = body.lat, body.lng
        user.last_position_at = now

    await db.commit()
    await db.refresh(user)
    log.info("guard %s: %s -> %s", user.email, previous.value, user.duty_status.value)
    return _state(user, now)


@router.post("/me/location", response_model=DutyState)
async def report_my_location(
    body: PositionUpdate,
    user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DutyState:
    """A GPS ping — FR-M08-02, every 30 seconds while on duty.

    **Refused off duty**, and that is a privacy position rather than a
    validation nicety: a guard who has gone home is not being tracked by this
    system, and the surest way to guarantee that is to have nowhere to put the
    reading.
    """
    if user.duty_status is DutyStatus.OFF_DUTY:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Positions are only recorded while on duty",
        )

    now = datetime.now(timezone.utc)
    user.last_lat, user.last_lng, user.last_position_at = body.lat, body.lng, now
    await db.commit()
    await db.refresh(user)
    return _state(user, now)


@router.put("/me/push-token", status_code=status.HTTP_204_NO_CONTENT)
async def register_push_token(
    body: PushToken,
    user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Where push reaches this guard's phone — FR-M11-01, the app's half.

    The guard app sends its Expo push address after signing in, and `null` on
    signing out, so a phone handed to the next shift does not keep receiving
    the last guard's dispatches. A phone handed over without signing out is
    covered too: the address is taken off any other account that had it, so
    one phone is one guard's. Sent through Expo's push service
    (`notifications/push.py`); the LAN socket is the primary path either way
    (BDR-009).
    """
    if body.token:
        await db.execute(
            update(User)
            .where(User.fcm_token == body.token, User.user_id != user.user_id)
            .values(fcm_token=None)
        )
    user.fcm_token = body.token
    await db.commit()


@router.get("/on-duty", response_model=list[GuardOnDuty])
async def guards_on_duty(
    _user: Annotated[User, Depends(require_role(*_WATCHERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[GuardOnDuty]:
    """FR-M08-02's badges: everyone on shift, with how old their fix is."""
    now = datetime.now(timezone.utc)
    guards = (
        (
            await db.execute(
                select(User)
                .where(
                    User.role == UserRole.FIELD_GUARD,
                    User.is_active.is_(True),
                    User.duty_status != DutyStatus.OFF_DUTY,
                )
                .order_by(User.full_name)
            )
        )
        .scalars()
        .all()
    )

    out: list[GuardOnDuty] = []
    for guard in guards:
        age = _age(guard.last_position_at, now)
        out.append(
            GuardOnDuty(
                user_id=guard.user_id,
                full_name=guard.full_name,
                badge_number=guard.badge_number,
                duty_status=guard.duty_status,
                lat=guard.last_lat,
                lng=guard.last_lng,
                last_position_at=guard.last_position_at,
                position_fresh=age is not None and age <= POSITION_FRESH_SECONDS,
                position_age_seconds=age,
            )
        )
    return out


@router.get("/nearest", response_model=NearestGuardResponse)
async def nearest_guard(
    camera_id: uuid.UUID,
    _user: Annotated[User, Depends(require_role(*_WATCHERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> NearestGuardResponse:
    """FR-M08-04 and FR-M07-16's pre-selection, with the full ranking behind it.

    The whole list comes back, not just the winner: FR-M08-04 says the operator
    "may override", and an override is a choice between people rather than a
    free-text box. `by_distance` says whether the ordering was a measurement —
    an operator overriding a guess deserves to know it was one.
    """
    exists = (
        await db.execute(select(Camera.camera_id).where(Camera.camera_id == camera_id))
    ).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")

    ranked = await candidates_for(db, camera_id=camera_id)
    rendered = [
        NearestGuard(
            user_id=c.user_id,
            full_name=c.full_name,
            duty_status=c.duty_status,
            metres=c.metres,
            by_distance=c.located,
        )
        for c in ranked
    ]
    return NearestGuardResponse(
        camera_id=camera_id,
        nearest=rendered[0] if rendered else None,
        candidates=rendered,
    )

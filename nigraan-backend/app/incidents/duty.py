"""Who is on duty, and who is nearest — drift item **D33**, now closed.

This was a stub for three phases, and deliberately: FR-M06-02a and FR-M06-04a
both say "the nearest **on-duty** guard", and `USER` had neither a shift state
nor a position. The two bad options were to guess a guard — dispatching a real
person on an ordering that means nothing, while *looking* like it works — or to
leave the escalation timer unbuilt until the roster arrived. So the seam
returned `None`, which routes to FR-M06-04b's `UNASSIGNABLE`, and the reason was
logged.

Migration 009 adds the columns. This is the real body, and nothing that calls it
changed.

**Three decisions worth stating.**

*Only guards are candidates, and only guards on shift.* `ON_DUTY` outranks
`ON_SCENE` — a guard already at an incident may be *offered* another, because
FR-M11-05 says they must be able to decline, but they are not the default pick
while somebody free is standing by.

*A stale position is not a position.* A guard eight hours into a shift whose
last GPS ping was forty minutes ago is on duty, but "nearest" computed from that
fix is a guess dressed as a measurement. Guards with fresh pings are ranked by
distance; the rest are a fallback, and the log says which happened.

*Distance is haversine, computed in Python.* The candidate set is a handful of
people, so this is a sort over a short list rather than a reason to add PostGIS.
Equirectangular would be fine at estate scale and haversine is no harder to
read, so the exact one wins.
"""

from __future__ import annotations

import logging
import math
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.camera import Camera
from app.models.user import DutyStatus, User, UserRole

log = logging.getLogger(__name__)

#: D33 is closed: `USER` has duty state and a position. Read by the escalation
#: sweep so its log line can distinguish "no roster exists" from "everyone is
#: off shift" — which look identical from outside and mean very different things.
DUTY_ROSTER_AVAILABLE = True

#: How recent a GPS ping must be to rank a guard by distance. FR-M08-02 pings
#: every 30 s, so three minutes tolerates a handful of missed ones — a phone in
#: a pocket behind a wall — without trusting a fix from the start of the shift.
POSITION_FRESH_SECONDS = 180

#: Shift order. `ON_DUTY` first; `ON_SCENE` only when nobody is free.
_ASSIGNABLE: tuple[DutyStatus, ...] = (DutyStatus.ON_DUTY, DutyStatus.ON_SCENE)


@dataclass(frozen=True, slots=True)
class Candidate:
    """A guard who could attend, and how confident we are about where they are."""

    user_id: uuid.UUID
    full_name: str
    duty_status: DutyStatus
    metres: float | None
    position_age: float | None

    @property
    def located(self) -> bool:
        return self.metres is not None


def haversine_metres(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in metres.

    Pure, because it is the part worth testing: a transposed latitude and
    longitude, or degrees fed to `sin` without conversion, produce a number that
    looks like a distance and ranks guards in the wrong order — and nothing
    downstream can tell.
    """
    radius = 6_371_000.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def rank(candidates: list[Candidate]) -> list[Candidate]:
    """Best first: free before busy, located before not, then nearest.

    **Located beats unlocated even when the unlocated guard might be closer** —
    an unknown position cannot be compared, and putting it first would make the
    ordering depend on who happened to have signal.
    """
    return sorted(
        candidates,
        key=lambda c: (
            _ASSIGNABLE.index(c.duty_status),
            0 if c.located else 1,
            c.metres if c.metres is not None else 0.0,
            str(c.user_id),
        ),
    )


async def candidates_for(
    db: AsyncSession,
    *,
    camera_id: uuid.UUID,
    now: datetime | None = None,
    exclude: uuid.UUID | None = None,
) -> list[Candidate]:
    """Every assignable guard, ranked. Empty when nobody is on shift.

    **`exclude` exists for the panic button.** FR-M11-07a fans a panic alert out
    to *other* guards, and the nearest on-duty guard to a guard pressing panic
    is, by construction, themselves. Dispatching somebody to their own alarm is
    not a response.
    """
    moment = now or datetime.now(timezone.utc)

    camera = (
        await db.execute(select(Camera).where(Camera.camera_id == camera_id))
    ).scalar_one_or_none()

    guards = (
        (
            await db.execute(
                select(User).where(
                    User.role == UserRole.FIELD_GUARD,
                    User.is_active.is_(True),
                    User.duty_status.in_(_ASSIGNABLE),
                    *([User.user_id != exclude] if exclude is not None else []),
                )
            )
        )
        .scalars()
        .all()
    )

    out: list[Candidate] = []
    for guard in guards:
        metres = age = None
        if guard.last_position_at is not None:
            stamped = guard.last_position_at
            if stamped.tzinfo is None:
                stamped = stamped.replace(tzinfo=timezone.utc)
            age = (moment - stamped).total_seconds()
            fresh = age <= POSITION_FRESH_SECONDS
            if fresh and camera is not None and guard.last_lat is not None:
                metres = haversine_metres(
                    guard.last_lat, guard.last_lng, camera.gps_lat, camera.gps_lng
                )
        out.append(
            Candidate(
                user_id=guard.user_id,
                full_name=guard.full_name,
                duty_status=guard.duty_status,
                metres=metres,
                position_age=age,
            )
        )
    return rank(out)


async def find_nearest_on_duty_guard(
    db: AsyncSession,
    *,
    camera_id: uuid.UUID,
    zone_id: uuid.UUID | None = None,
    exclude: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """The guard who should attend this incident, or `None` if there is none.

    `None` remains a first-class outcome, not an error — FR-M06-04b exists for
    exactly the case where nobody is on shift, and it now means that rather than
    "the roster was never built".
    """
    ranked = await candidates_for(db, camera_id=camera_id, exclude=exclude)
    if not ranked:
        log.info(
            "no guard is on shift for camera %s; the incident will be flagged "
            "unassignable per FR-M06-04b",
            camera_id,
        )
        return None

    best = ranked[0]
    if best.located:
        log.info(
            "assigning %s (%s) to camera %s — %.0f m away, fix %.0fs old",
            best.full_name,
            best.duty_status.value,
            camera_id,
            best.metres,
            best.position_age or 0.0,
        )
    else:
        # Said plainly, because "nearest" is not what happened. The guard is on
        # shift, which is the part that matters; the ordering was not distance.
        log.warning(
            "assigning %s (%s) to camera %s **without a usable position** — "
            "no on-duty guard has pinged within %ds, so this is not a nearest-guard choice",
            best.full_name,
            best.duty_status.value,
            camera_id,
            POSITION_FRESH_SECONDS,
        )
    return best.user_id


def stale_after(now: datetime | None = None) -> datetime:
    """The cutoff a position must be newer than to count. Exposed so the API can
    report freshness with the same rule dispatch uses."""
    return (now or datetime.now(timezone.utc)) - timedelta(seconds=POSITION_FRESH_SECONDS)

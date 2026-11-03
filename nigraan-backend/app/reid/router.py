"""`GET /incidents/{id}/trail` — FR-M04-04 and -04a, task 5.10.

**Two endpoints, because FR-M04-04a insists the subject is chosen:**

- `GET /incidents/{id}/trail/candidates` — who was in frame when this incident
  was raised. The operator picks one.
- `GET /incidents/{id}/trail?subject_sighting_id=…` — the trail for that person.

> **FR-M04-04a — The subject of a trail SHALL be chosen explicitly.** A
> detection frame typically contains several people — a fight has at least two
> — so "the suspect's embedding" is not well defined.

**A single endpoint that guessed would be easier to build and easier to use,
and that is the trap.** The obvious heuristics — largest box, most central,
highest confidence — are all wrong in the case this system exists for: in a
fight the largest box is as likely to be the victim as the attacker, and a
trail is a document that follows somebody around an estate for half an hour.
An operator who is *handed* a trail will believe it; an operator who *picks* a
subject knows exactly what claim they made.

**Read-only, and deliberately so.** Nothing here writes `incidents.person_id`.
Linking an incident to an identity is an assertion about a person, and it
belongs behind a deliberate action with an audit row, not behind a `GET` that a
dashboard fires on page load.

**`OPERATOR` and above.** A trail is a movement history of somebody who has not
been accused of anything; `FIELD_GUARD` gets the incident and its evidence, not
a map of a resident's afternoon.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.core.config import settings
from app.db.session import get_db
from app.evidence.storage import ObjectStore
from app.models.incident import Incident
from app.models.person import PersonSighting
from app.models.user import User, UserRole
from app.pipeline.reid.index import Candidate, EmbeddingIndex
from app.pipeline.reid.trail import build_trail
from app.schemas.reid import CandidateOut, TrailOut, TrailPointOut
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

router = APIRouter(prefix="/incidents", tags=["reid"])

#: How far either side of the detection to look for people who were in frame.
#: Narrow: these are candidates for *this* incident, not everybody who passed
#: the camera that hour.
CANDIDATE_WINDOW = timedelta(seconds=30)

Reader = Annotated[
    User,
    Depends(require_role(UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)),
]


_store = ObjectStore()


def _snapshot(key: str | None) -> str | None:
    """A signed URL for a sighting's face-blurred picture (FR-M04-04a)."""
    if not key:
        return None
    try:
        return _store.presign(key)
    except Exception:
        log.warning("could not sign the picture %s", key)
        return None


async def _incident(incident_id: uuid.UUID, db: AsyncSession) -> Incident:
    incident = (
        await db.execute(select(Incident).where(Incident.incident_id == incident_id))
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "incident not found")
    return incident


@router.get("/{incident_id}/trail/candidates", response_model=list[CandidateOut])
async def trail_candidates(
    incident_id: uuid.UUID,
    _reader: Reader,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[CandidateOut]:
    """Who was in frame around this incident — FR-M04-04a's explicit choice.

    Returns an empty list where Re-ID has recorded nothing, which is the normal
    state today: there are no OSNet weights, so `build_embedder()` declines and
    no sightings are written. An empty list is the honest answer, and the
    surface is expected to say "no candidates" rather than to hide the feature.
    """
    incident = await _incident(incident_id, db)
    at = incident.detection_time

    rows = (
        (
            await db.execute(
                select(PersonSighting)
                .where(
                    PersonSighting.camera_id == incident.camera_id,
                    PersonSighting.ts >= at - CANDIDATE_WINDOW,
                    PersonSighting.ts <= at + CANDIDATE_WINDOW,
                )
                .order_by(PersonSighting.ts)
            )
        )
        .scalars()
        .all()
    )

    return [
        CandidateOut(
            sighting_id=row.sighting_id,
            person_id=row.person_id,
            camera_id=row.camera_id,
            ts=row.ts,
            bbox=row.bbox,
            snapshot_url=_snapshot(row.snapshot_url),
            is_new_identity=row.is_new_identity,
        )
        for row in rows
    ]


@router.get("/{incident_id}/trail", response_model=TrailOut)
async def incident_trail(
    incident_id: uuid.UUID,
    _reader: Reader,
    db: Annotated[AsyncSession, Depends(get_db)],
    subject_sighting_id: Annotated[uuid.UUID, Query(description="Which person to follow")],
) -> TrailOut:
    """The chosen person's movements across the estate — FR-M04-04.

    **The subject is a required query parameter with no default.** There is no
    "pick one for me" path, by design; see the module note.
    """
    incident = await _incident(incident_id, db)

    subject = await db.get(PersonSighting, subject_sighting_id)
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "sighting not found")
    if subject.camera_id != incident.camera_id:
        # A subject from a different camera is not necessarily wrong, but it is
        # not something any surface should be producing, and silently accepting
        # it would make a mis-wired client look like a working one.
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "the subject was not seen on this incident's camera"
        )

    window = timedelta(minutes=settings.REID_TRAIL_MINUTES)
    index = EmbeddingIndex(await get_redis())

    # **The subject's own vector is the query**, read back out of the index
    # rather than recomputed: recomputing needs the crop, the crop needs the
    # frame, and the frame is long gone. A trail is drawn from what was
    # recorded at the time, which is the only version that can be audited.
    candidates: list[Candidate] = []
    vector = await index.vector_for(subject.sighting_id)
    if vector is not None:
        candidates = await index.search(vector, within=window, now=subject.ts)
    else:
        log.info(
            "no embedding left for sighting %s — its trail has aged out of the index",
            subject.sighting_id,
        )

    trail = build_trail(
        subject_sighting_id=subject.sighting_id,
        subject_camera_id=subject.camera_id,
        subject_ts=subject.ts,
        candidates=candidates,
        window=window,
    )

    return TrailOut(
        incident_id=incident.incident_id,
        subject_sighting_id=trail.subject_sighting_id,
        threshold=trail.threshold,
        window_minutes=int(window.total_seconds() // 60),
        summary=trail.summary(),
        points=[
            TrailPointOut(
                sighting_id=p.sighting_id,
                camera_id=p.camera_id,
                ts=p.ts,
                score=p.score,
                is_subject=p.is_subject,
            )
            for p in trail.points
        ],
        blind_spots=[{"after": b.after, "before": b.before} for b in trail.blind_spots],
    )

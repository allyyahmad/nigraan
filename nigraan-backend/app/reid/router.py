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

import asyncio
import logging
import time
import uuid
from datetime import datetime, timedelta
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
from app.pipeline.reid.subjects import suggest_subjects
from app.pipeline.reid.trail import Trail, build_trail
from app.pipeline.reid.verify import PossibleStop, check, get_verifier, possible_elsewhere
from app.schemas.reid import (
    CandidateOut,
    PossibleStopOut,
    RoutePreviewOut,
    SuggestedSubjectOut,
    TrailOut,
    TrailPointOut,
    TrailStopOut,
)
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

router = APIRouter(prefix="/incidents", tags=["reid"])

#: How far either side of the detection to look for people who were in frame.
#: Narrow: these are candidates for *this* incident, not everybody who passed
#: the camera that hour.
CANDIDATE_WINDOW = timedelta(seconds=30)
#: Who to choose from: those in frame this close to the alert, when anybody was.
#: A sighting every 2 s for a minute showed the same few people 50 times over.
CANDIDATE_MOMENT = timedelta(seconds=8)
#: Boxes overlapping this much are taken to be the same person.
CANDIDATE_SAME_PERSON_IOU = 0.2
CANDIDATE_LIMIT = 12

Reader = Annotated[
    User,
    Depends(require_role(UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)),
]


_store = ObjectStore()


def _iou(a: list, b: list) -> float:
    """Overlap of two `[x, y, w, h]` boxes."""
    width = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])
    height = min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    both = width * height
    return both / (a[2] * a[3] + b[2] * b[3] - both)


def people_at_the_moment(rows: list[PersonSighting], at: datetime) -> list[PersonSighting]:
    """One sighting per person in frame at the alert, nearest the alert first.

    By position in the frame, not by `person_id`: identities chain (one held 58
    of 59 sightings) and also fragment (12 for a fight between a few people), so
    neither count is a count of people. Which of them to follow stays the
    operator's choice (FR-M04-04a).
    """
    near = [r for r in rows if abs(r.ts - at) <= CANDIDATE_MOMENT] or rows
    kept: list[PersonSighting] = []
    for row in sorted(near, key=lambda r: abs(r.ts - at)):
        if row.bbox and any(
            other.bbox and _iou(row.bbox, other.bbox) >= CANDIDATE_SAME_PERSON_IOU for other in kept
        ):
            continue
        kept.append(row)
        if len(kept) == CANDIDATE_LIMIT:
            break
    return kept


#: A trail's second check costs seconds; the console asks for the same trail
#: again as it re-renders, so the answer is kept per subject for a while.
#: **For a while, not for good**: during a live incident the subject keeps
#: walking, and an answer frozen at the first request never showed a later
#: look-alike. Kept `CHECKED_FOR_SECONDS`, with when it was worked out.
_checked: dict[uuid.UUID, tuple[float, tuple[list[PossibleStop], str | None]]] = {}
CHECKED_FOR_SECONDS = 60.0

#: One index per API process, so its vector cache outlives a request. A fresh
#: index per trail fetched every vector in the window from Redis, every time
#: the console refreshed the trail.
_shared_index: EmbeddingIndex | None = None


async def _index() -> EmbeddingIndex:
    global _shared_index
    if _shared_index is None:
        _shared_index = EmbeddingIndex(await get_redis())
    return _shared_index


def _pictures(keys: dict[uuid.UUID, str]) -> dict[uuid.UUID, object]:
    import cv2
    import numpy as np

    out = {}
    for sighting, key in keys.items():
        try:
            image = cv2.imdecode(np.frombuffer(_store.get(key), np.uint8), cv2.IMREAD_COLOR)
        except Exception:
            log.warning("could not read the picture %s", key)
            continue
        if image is not None:
            out[sighting] = image
    return out


async def _possible(
    db: AsyncSession, subject: PersonSighting, candidates: list[Candidate], shown: set[uuid.UUID]
) -> tuple[list[PossibleStop], str | None]:
    """D70: look-alikes on other cameras, each re-checked by the stronger model."""
    kept = _checked.get(subject.sighting_id)
    if kept is not None and time.monotonic() - kept[0] < CHECKED_FOR_SECONDS:
        return kept[1]
    stops = possible_elsewhere(
        subject_sighting_id=subject.sighting_id,
        subject_camera_id=subject.camera_id,
        subject_ts=subject.ts,
        candidates=candidates,
        shown=shown,
    )
    verifier = get_verifier()
    if stops and verifier is not None:
        wanted = [subject.sighting_id, *(s for stop in stops for s in stop.sighting_ids)]
        rows = await db.execute(
            select(PersonSighting.sighting_id, PersonSighting.snapshot_url).where(
                PersonSighting.sighting_id.in_(wanted)
            )
        )
        keys = {sighting: key for sighting, key in rows.all() if key}
        pictures = await asyncio.to_thread(_pictures, keys)
        if subject.sighting_id in pictures:
            await asyncio.to_thread(check, verifier, pictures[subject.sighting_id], pictures, stops)
    result = (stops, verifier.name if verifier else None)
    if len(_checked) > 128:
        _checked.clear()
    _checked[subject.sighting_id] = (time.monotonic(), result)
    return result


#: How long a person's route stays fresh on the server. The console refreshes an
#: open trail on this rhythm, and suggestions for several people share it, so
#: opening an incident costs each person's search once a minute at most.
ROUTE_FRESH_SECONDS = 60.0
_routes: dict[uuid.UUID, tuple[float, tuple[Trail, list[Candidate]]]] = {}


async def _route(subject: PersonSighting) -> tuple[Trail, list[Candidate]]:
    """The subject's route and the candidates it was drawn from, kept a minute.

    The index search behind it reads every sighting on every camera in the trail
    window, so it is shared: the suggestions' previews and the full trail of
    whoever the operator then picks are one search, not two.
    """
    if settings.DEMO_MODE:
        # DEMO ONLY: the scripted suspect's fixed sightings, in time order.
        from app.demo.scripted import scripted_route

        scripted = await scripted_route(subject.sighting_id, subject.camera_id, subject.ts)
        if scripted is not None:
            return scripted, []
    kept = _routes.get(subject.sighting_id)
    if kept is not None and time.monotonic() - kept[0] < ROUTE_FRESH_SECONDS:
        return kept[1]

    window = timedelta(minutes=settings.REID_TRAIL_MINUTES)
    index = await _index()
    # **The subject's own vector is the query**, read back out of the index
    # rather than recomputed: recomputing needs the crop, the crop needs the
    # frame, and the frame is long gone. A trail is drawn from what was
    # recorded at the time, which is the only version that can be audited.
    candidates: list[Candidate] = []
    vector = await index.vector_for(subject.sighting_id)
    if vector is not None:
        # Oldest and newest alike: the default cap of 200 keeps only the newest,
        # which cut a person's earlier movements off the trail.
        # Below the floor too: those are the rivals `build_trail` checks a link against (D69).
        candidates = await index.search(
            vector, within=window, now=subject.ts, threshold=-1.0, limit=20000
        )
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
    if len(_routes) > 256:
        _routes.clear()
    _routes[subject.sighting_id] = (time.monotonic(), (trail, candidates))
    return trail, candidates


def _preview(subject: PersonSighting, trail: Trail) -> RoutePreviewOut:
    stops = trail.stops
    if not stops:
        return RoutePreviewOut(cameras=1, moved=False)
    last = max(stops, key=lambda s: s.last_seen)
    return RoutePreviewOut(
        cameras=len({s.camera_id for s in stops}),
        last_camera_id=last.camera_id,
        last_seen=last.last_seen,
        moved=last.camera_id != subject.camera_id,
    )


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
    return [_candidate(row) for row in await _people(incident, db)]


async def _people(incident: Incident, db: AsyncSession) -> list[PersonSighting]:
    """One sighting per person in frame at the incident's alert."""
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
    return people_at_the_moment(list(rows), at)


def _candidate(row: PersonSighting) -> CandidateOut:
    return CandidateOut(
        sighting_id=row.sighting_id,
        person_id=row.person_id,
        camera_id=row.camera_id,
        ts=row.ts,
        bbox=row.bbox,
        snapshot_url=_snapshot(row.snapshot_url),
        is_new_identity=row.is_new_identity,
    )


@router.get("/{incident_id}/trail/suggested", response_model=list[SuggestedSubjectOut])
async def trail_suggested(
    incident_id: uuid.UUID,
    _reader: Reader,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[SuggestedSubjectOut]:
    """The people the system suggests following, best first, each with a preview
    of where their route has got to.

    **Suggested, never followed on the system's own say (FR-M04-04a).** These
    are persons of interest, the people in contact with others when the alert
    was raised (`app/pipeline/reid/subjects.py` says what that does and does not
    mean), and the model cannot tell an attacker from the person attacked. The
    console shows them first with their previews and the operator picks whom to
    follow, from these or anyone else in `/trail/candidates`. The previews come
    from the same minute-long route cache as the full trail, so the pick costs no
    second search.
    """
    incident = await _incident(incident_id, db)
    chosen = suggest_subjects(await _people(incident, db), limit=settings.REID_AUTO_SUBJECTS)
    routes = await asyncio.gather(*(_route(s.sighting) for s in chosen))
    return [
        SuggestedSubjectOut(
            **_candidate(s.sighting).model_dump(),
            rank=s.rank,
            contacts=s.contacts,
            reason=s.reason,
            route=_preview(s.sighting, trail),
        )
        for s, (trail, _) in zip(chosen, routes, strict=True)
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
    trail, candidates = await _route(subject)

    stops = trail.stops
    possible, verifier = await _possible(
        db, subject, candidates, {p.sighting_id for p in trail.points}
    )
    floor = settings.REID_VERIFY_THRESHOLD
    offered = [p for p in possible if verifier is None or (p.check_score or 0.0) >= floor]
    pictures: dict[uuid.UUID, str | None] = {}
    wanted = [s.sighting_id for s in stops] + [p.sighting_ids[0] for p in offered]
    if wanted:
        rows = await db.execute(
            select(PersonSighting.sighting_id, PersonSighting.snapshot_url).where(
                PersonSighting.sighting_id.in_(wanted)
            )
        )
        pictures = {sighting: key for sighting, key in rows.all()}

    return TrailOut(
        stops=[
            TrailStopOut(
                camera_id=s.camera_id,
                first_seen=s.first_seen,
                last_seen=s.last_seen,
                sightings=s.sightings,
                best_score=s.best_score,
                snapshot_url=_snapshot(pictures.get(s.sighting_id)),
                has_subject=s.has_subject,
            )
            for s in stops
        ],
        possible=[
            PossibleStopOut(
                camera_id=p.camera_id,
                first_seen=p.first_seen,
                last_seen=p.last_seen,
                sightings=p.sightings,
                quick_score=p.best_score,
                check_score=p.check_score,
                snapshot_url=_snapshot(pictures.get(p.sighting_ids[0])),
            )
            for p in sorted(offered, key=lambda p: -(p.check_score or p.best_score))
        ],
        possible_ruled_out=len(possible) - len(offered),
        verify_threshold=floor,
        verifier=verifier,
        cross_camera_threshold=settings.REID_CROSS_CAMERA_THRESHOLD,
        weak_links_hidden=trail.links_left_out,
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

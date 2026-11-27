"""Possible sightings on other cameras, re-checked by a stronger model — D70.

The confirmed route (`trail.py`, D68) claims a move only on evidence the
live model cannot fake, and on this estate's footage that means it claims
almost none: at a cross-camera floor of 0.76 it drew 21 moves between cameras
that share no footage against 3 true ones. So the trail also offers what the
model *can* honestly give, which is candidates for a person to check:

1. **Possible stops**: runs of sightings on other cameras that the live model
   (`osnet_x0_25_msmt17`, fast enough to run on every person) scores above a
   loose floor, outside the time the person is still on their own camera.
2. **A second opinion** on each, from `osnet_ain_x1_0_msmt17`, too slow to run
   live (about 0.5 s a crop here) but better at telling people apart: in
   `compare_reid.py` it found the true person 40 % of the time against the live
   model's 16 %, at the same 1 % lookalike rate. It runs only on the handful of
   candidates a trail shows, on the face-blurred pictures already stored.

**Neither is a claim that the person moved.** The surface shows these as
"possibly seen", with pictures, for the operator to judge (FR-M04-04a's spirit:
the system proposes, a person decides).
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from app.core.config import settings
from app.pipeline.reid.index import Candidate

log = logging.getLogger(__name__)


@dataclass(slots=True)
class PossibleStop:
    """A run of look-alike sightings on another camera."""

    camera_id: uuid.UUID
    first_seen: datetime
    last_seen: datetime
    sightings: int
    best_score: float
    #: The strongest few, best first: the pictures the second check compares.
    sighting_ids: list[uuid.UUID] = field(default_factory=list)
    #: The stronger model's cosine, once checked.
    check_score: float | None = None


def possible_elsewhere(
    *,
    subject_sighting_id: uuid.UUID,
    subject_camera_id: uuid.UUID,
    subject_ts: datetime,
    candidates: list[Candidate],
    shown: set[uuid.UUID],
    floor: float | None = None,
    limit: int | None = None,
    per_stop: int = 3,
) -> list[PossibleStop]:
    """The best runs of look-alikes on other cameras, outside the person's own visit.

    `shown` are sightings already on the confirmed route, which are not repeated.
    """
    floor = settings.REID_POSSIBLE_THRESHOLD if floor is None else floor
    limit = settings.REID_POSSIBLE_LIMIT if limit is None else limit
    gap = timedelta(seconds=settings.REID_STOP_GAP_SECONDS)

    # The subject's own visit, from the confirmed floor: nobody is on another
    # camera while this one still has them.
    here = sorted(
        (
            c
            for c in candidates
            if c.camera_id == subject_camera_id and c.score >= settings.REID_SIMILARITY_THRESHOLD
        ),
        key=lambda c: c.ts,
    )
    home_from = home_to = subject_ts
    for c in here:
        if home_from - gap <= c.ts <= home_to + gap:
            home_from, home_to = min(home_from, c.ts), max(home_to, c.ts)

    stops: list[PossibleStop] = []
    elsewhere = sorted(
        (
            c
            for c in candidates
            if c.camera_id != subject_camera_id
            and c.sighting_id not in shown
            and c.sighting_id != subject_sighting_id
            and c.score >= floor
        ),
        key=lambda c: (str(c.camera_id), c.ts),
    )
    run: list[Candidate] = []
    for c in [*elsewhere, None]:
        if run and (c is None or c.camera_id != run[-1].camera_id or c.ts - run[-1].ts > gap):
            if not (run[0].ts <= home_to and run[-1].ts >= home_from):
                best = sorted(run, key=lambda r: -r.score)
                stops.append(
                    PossibleStop(
                        camera_id=run[0].camera_id,
                        first_seen=run[0].ts,
                        last_seen=run[-1].ts,
                        sightings=len(run),
                        best_score=best[0].score,
                        sighting_ids=[r.sighting_id for r in best[:per_stop]],
                    )
                )
            run = []
        if c is not None:
            run.append(c)
    stops.sort(key=lambda s: -s.best_score)
    return stops[:limit]


class Verifier:
    """The second opinion: the stronger Re-ID model, loaded once, one call at a time."""

    def __init__(self, weights: Path) -> None:
        from app.pipeline.reid.embedder import OSNetEmbedder

        self._embedder = OSNetEmbedder(weights)
        self._lock = threading.Lock()
        self.name = weights.name

    def embed(self, crop: np.ndarray) -> np.ndarray:
        with self._lock:
            vector = np.asarray(self._embedder.embed(crop), dtype=np.float32)
        norm = float(np.linalg.norm(vector))
        return vector / norm if norm > 0 else vector


_verifier: Verifier | None = None
_verifier_failed = False


def get_verifier() -> Verifier | None:
    """The configured verifier, or `None`: without it, possible stops are shown unchecked."""
    global _verifier, _verifier_failed
    if _verifier is not None or _verifier_failed:
        return _verifier
    path = Path(settings.REID_VERIFY_MODEL_PATH) if settings.REID_VERIFY_MODEL_PATH else None
    if path is None or not path.is_file():
        _verifier_failed = True
        log.info("no Re-ID verification model; possible sightings are shown unchecked")
        return None
    try:
        _verifier = Verifier(path)
        log.info("Re-ID verification ready: %s", path.name)
    except Exception:
        _verifier_failed = True
        log.exception("could not load the Re-ID verification model %s", path)
    return _verifier


def check(
    verifier: Verifier,
    subject: np.ndarray,
    pictures: dict[uuid.UUID, np.ndarray],
    stops: list[PossibleStop],
) -> None:
    """Fill `check_score` on each stop: the best cosine of its pictures to the subject's."""
    reference = verifier.embed(subject)
    for stop in stops:
        scores = [
            float(verifier.embed(pictures[s]) @ reference)
            for s in stop.sighting_ids
            if s in pictures
        ]
        stop.check_score = max(scores) if scores else None


__all__ = ["PossibleStop", "Verifier", "check", "get_verifier", "possible_elsewhere"]

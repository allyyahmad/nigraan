"""Turning detections into sightings — FR-M04-05, task 5.10.

This is the piece that runs on every frame: the tracker decides *whether* a
crop is worth embedding (FR-M04-02), the embedder turns it into a vector
(FR-M04-01), the index makes it searchable (FR-M04-03), and a
`person_sightings` row records that somebody was on that camera at that moment
(FR-M04-05).

**Identity is assigned here, and it is the most consequential line in the
module.** A new embedding either matches something in the index above the
cosine floor — in which case it joins that `person_id` — or it starts a new
identity. Both outcomes are wrong sometimes: one person in two jackets becomes
two identities, and two people in the same uniform become one. FR-M04-10's
manual unlink exists because the second happens, and the default threshold is
high (0.75) because **splitting an identity loses a trail segment while merging
two puts an innocent person at an incident.**

**Without an embedder this does nothing at all, quietly and on purpose.**
`build_embedder()` returns `None` when the OSNet weights are absent, which is
the normal state of this repository today — there is no export in `models/`.
The pipeline keeps detecting, incidents keep being raised, evidence keeps being
captured, and no trail is drawn. That degradation is the whole reason the
factory refuses to return a stub.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

import numpy as np

from app.core.config import settings
from app.models.person import Person, PersonSighting
from app.pipeline.background import run_in_background
from app.pipeline.reid.crops import CropStore
from app.pipeline.reid.embedder import Embedder
from app.pipeline.reid.index import EmbeddingIndex
from app.pipeline.reid.tracker import DEFAULT_INTERVAL_S, Assignment, Box, IoUTracker
from app.pipeline.stage_clock import StageClock, timed

log = logging.getLogger(__name__)

#: Below this standard deviation a crop has nobody in it to recognise.
MIN_CROP_CONTRAST = 8.0


def box_from(detection, frame: np.ndarray) -> Box:
    """A Bouncer-2 `BoundingBox` as this module's pixel `(x, y, w, h)`.

    **Two conversions, and missing either produced nonsense rather than an
    error.** `BoundingBox` is `(x1, y1, x2, y2)` — *corners*, not an origin and
    a size — and it is in **normalised** frame coordinates, so `x2` is 0.61 and
    not 390. Treating one as the other gave every person a box a few pixels
    across at the top-left corner, which the tracker would have associated
    happily and the embedder would have encoded as a smudge.

    Found by running the pipeline, not by reading it: the unit tests passed
    plain tuples because that is the shape this module documents, so the
    mismatch existed only where the two met.
    """
    height, width = frame.shape[:2]
    x1 = detection.x1 * width
    y1 = detection.y1 * height
    x2 = detection.x2 * width
    y2 = detection.y2 * height
    return (x1, y1, x2 - x1, y2 - y1)


def crop_of(frame: np.ndarray, box: Box) -> np.ndarray | None:
    """The pixels inside `box`, clipped to the frame.

    Returns `None` for a box that lands outside the frame or has no area.
    A detector can emit either after a resize, and an empty crop reaching
    `cv2.resize` is an exception on the pipeline's hot path.
    """
    height, width = frame.shape[:2]
    x, y, w, h = (int(round(v)) for v in box)
    left, top = max(0, x), max(0, y)
    right, bottom = min(width, x + w), min(height, y + h)
    if right - left < 2 or bottom - top < 2:
        return None
    return frame[top:bottom, left:right]


class SightingRecorder:
    """Per-camera. Holds the tracker's state, so one instance per worker."""

    def __init__(
        self,
        camera_id: uuid.UUID,
        *,
        embedder: Embedder | None,
        index: EmbeddingIndex | None,
        session_factory,
        interval_s: float | None = None,
        crops: CropStore | None = None,
        clock: StageClock | None = None,
    ) -> None:
        self.camera_id = camera_id
        #: The camera's `StageClock`, for each part of a sighting (NFR-PER-3/5).
        self.clock = clock
        #: FR-M04-04a's picture of each sighting, face-blurred; `None` stores none.
        self._crops = crops
        self._embedder = embedder
        self._index = index
        self._session_factory = session_factory
        # The interval lives in `ai_config` (FR-M13-05), not in `settings`, so
        # the caller passes it; `DEFAULT_INTERVAL_S` is the requirement's own
        # default for a recorder built without one. The first draft read a
        # `settings` field that does not exist and silently got 2.0 anyway.
        self._tracker = IoUTracker(
            interval_s=DEFAULT_INTERVAL_S if interval_s is None else interval_s
        )

    @property
    def enabled(self) -> bool:
        """False when there are no weights — see the module note."""
        return self._embedder is not None and self._index is not None

    def retune(self, *, interval_s: float) -> None:
        self._tracker.retune(interval_s=interval_s)

    async def observe(
        self, frame: np.ndarray, boxes: list[Box], *, at: datetime
    ) -> list[uuid.UUID]:
        """Record whatever this frame is worth recording. Returns sighting ids.

        `track` then `record`, which the runner calls separately so the
        tracker sees every frame and the recording runs beside the frame loop.

        **The tracker runs even when Re-ID is disabled.** It is pure arithmetic
        over boxes and costs nothing measurable, and running it always means the
        rate bound is exercised in every deployment rather than only where
        weights happen to be installed — so the first estate to install them is
        not also the first to find out the bound is broken.
        """
        return await self.record(frame, self.track(boxes, at=at), at=at)

    def track(self, boxes: list[Box], *, at: datetime) -> list[Assignment]:
        """The tracker's step for this frame: the assignments due an embedding.

        Cheap and synchronous, so it runs on every frame even while a previous
        frame's sightings are still being recorded.
        """
        try:
            assignments = self._tracker.update(boxes, now=at.timestamp())
        except Exception:
            # **The trail must never cost a detection.** This runs before the
            # zone gate so that sightings are recorded on cameras where nothing
            # fires — which also means an exception here aborts `_process` and
            # the incident is never raised. That happened: a `BoundingBox`
            # reaching a function expecting a tuple took every camera's
            # detection down while the logs filled with `TypeError`.
            log.exception("camera %s: tracker failed; detection continues", self.camera_id)
            return []
        if not self.enabled:
            return []
        return [a for a in assignments if a.should_embed]

    async def record(
        self, frame: np.ndarray, due: list[Assignment], *, at: datetime
    ) -> list[uuid.UUID]:
        """Embed, match and store the sightings `track` said were due."""
        recorded: list[uuid.UUID] = []
        for assignment in due:
            try:
                # **Cropping is inside the guard, not before it.** The first
                # version caught only `_record`, so a malformed box raised out
                # of `crop_of` and straight through `observe` — the exact
                # failure this guard exists to prevent, one line above it.
                crop = crop_of(frame, assignment.box)
                # Near-uniform: a detection on a letterbox bar or a blank patch.
                if crop is None or float(crop.std()) < MIN_CROP_CONTRAST:
                    continue
                sighting_id = await self._record(crop, assignment.box, at=at)
            except Exception:
                # A failed sighting must not cost the frame its detection. The
                # alert path is the product; the trail is an aid to it.
                log.exception("camera %s: could not record a sighting", self.camera_id)
                continue
            if sighting_id is not None:
                recorded.append(sighting_id)
        return recorded

    async def _record(self, crop: np.ndarray, box: Box, *, at: datetime) -> uuid.UUID | None:
        # **Off the event loop.** The embedding is a synchronous ONNX call; run
        # inline it froze every camera's loop, not only this one's.
        # Below Tier-2's priority (D72).
        with timed(self.clock, "reid_embed"):
            vector = await run_in_background(self._embedder.embed, crop)

        # Search *before* indexing this one, or it matches itself at 1.0.
        # The trail's own window, not the index's 6 h retention: searching 6 h on
        # every sighting kept Redis at 61 % CPU inside a 2-CPU VM, and the stalls
        # froze the pipeline for two minutes (D71).
        with timed(self.clock, "reid_search"):
            matches = await self._index.search(
                vector,
                within=timedelta(minutes=settings.REID_TRAIL_MINUTES),
                now=at,
            )
        best = matches[0] if matches else None

        # The id first, so the picture and the row are written under one name.
        sighting_id = uuid.uuid4()
        with timed(self.clock, "reid_picture"):
            snapshot = await self._save_crop(sighting_id, crop)

        async with self._session_factory() as session:
            person_id, score, is_new = await self._resolve(session, best, at=at)

            sighting = PersonSighting(
                sighting_id=sighting_id,
                snapshot_url=snapshot,
                person_id=person_id,
                camera_id=self.camera_id,
                ts=at,
                bbox=[int(round(v)) for v in box],
                cosine_score=score,
                is_new_identity=is_new,
            )
            session.add(sighting)
            with timed(self.clock, "reid_db"):
                await session.commit()
                await session.refresh(sighting)

        await self._index.add(
            sighting_id=sighting.sighting_id,
            camera_id=self.camera_id,
            ts=at,
            vector=vector,
        )
        return sighting.sighting_id

    async def _save_crop(self, sighting_id: uuid.UUID, crop: np.ndarray) -> str | None:
        """The stored picture's key, or `None`: a failed upload costs the
        picture, not the sighting."""
        if self._crops is None:
            return None
        try:
            return await run_in_background(self._crops.save, sighting_id, crop)
        except Exception:
            log.warning("camera %s: could not store a sighting's picture", self.camera_id)
            return None

    async def _resolve(self, session, best, *, at: datetime):
        """Which identity this sighting belongs to.

        Returns `(person_id, cosine_score, is_new_identity)` — and the three are
        constrained together by `ck_person_sightings_new_identity_has_no_score`:
        a new identity carries no score, a match must carry one. The database
        refuses to store the half-right combination.
        """
        if best is not None:
            owner = await session.get(PersonSighting, best.sighting_id)
            if owner is not None:
                person = await session.get(Person, owner.person_id)
                if person is not None:
                    person.last_seen = max(person.last_seen, at)
                    return person.person_id, best.score, False

        person = Person(first_seen=at, last_seen=at)
        session.add(person)
        await session.flush()
        return person.person_id, None, True


__all__ = ["SightingRecorder", "box_from", "crop_of"]

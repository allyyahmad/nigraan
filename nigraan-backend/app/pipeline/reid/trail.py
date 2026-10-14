"""Assembling a suspect trail — FR-M04-04, -04a and -06, task 5.10.

> On **CRITICAL or HIGH** alert, query the index for the **last 30 minutes
> across all cameras** with a configurable cosine-similarity threshold
> (default ≥ 0.75), producing a chronological backward and forward trail.

And the clause that stops this module from lying:

> **FR-M04-04a — The subject of a trail SHALL be chosen explicitly.** A
> detection frame typically contains several people — a fight has at least two
> — so "the suspect's embedding" is not well defined.

**That is why nothing here picks a subject.** `build_trail` takes a
`subject_sighting_id` and refuses to guess. The obvious implementation — embed
the largest box, or the most central, or the highest-confidence detection — is
wrong in exactly the case the system exists for: in a fight, the largest box is
as likely to be the victim as the attacker, and a trail is a document that
follows somebody around an estate for half an hour. Choosing wrongly and
silently is worse than not choosing.

**A trail is evidence about movement, and every claim in it is hedged by
construction.** Each point carries the cosine score that put it there, so an
operator reading a 0.76 link and a 0.98 link can tell them apart; and
FR-M04-06's blind-spot markers say where the estate simply was not watching
rather than implying the person stood still.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.config import settings
from app.pipeline.reid.index import Candidate


@dataclass(slots=True, frozen=True)
class TrailPoint:
    """One sighting on a trail, with its confidence attached."""

    sighting_id: uuid.UUID
    camera_id: uuid.UUID
    ts: datetime
    score: float
    #: True for the sighting the operator chose. Its score is 1.0 by definition
    #: — it is being compared with itself — and presenting that as a match would
    #: overstate the trail's strength, so surfaces are expected to render the
    #: subject differently rather than as the best link.
    is_subject: bool = False


@dataclass(slots=True, frozen=True)
class BlindSpot:
    """A gap the estate could not see across — FR-M04-06."""

    after: datetime
    before: datetime

    @property
    def duration(self) -> timedelta:
        return self.before - self.after


@dataclass(slots=True, frozen=True)
class Trail:
    """A chronological path, and the holes in it."""

    subject_sighting_id: uuid.UUID
    points: list[TrailPoint]
    blind_spots: list[BlindSpot]
    threshold: float
    window: timedelta

    @property
    def cameras(self) -> list[uuid.UUID]:
        """Distinct cameras in order of first appearance."""
        seen: list[uuid.UUID] = []
        for point in self.points:
            if point.camera_id not in seen:
                seen.append(point.camera_id)
        return seen

    def summary(self) -> str:
        """One plain sentence, for FR-M12-03's `trail_summary` (**O-12**).

        Deliberately dull, and hedged where the data is thin. The narrator is
        forbidden from querying anything, so whatever is said about movement has
        to be said here.
        """
        # **Matches, not points.** The subject is always on its own trail, so
        # counting `points` reported "1 matching sighting" for a trail that
        # matched nothing — a false statement to an operator, and one a test
        # caught before it reached a narrator.
        matches = [p for p in self.points if not p.is_subject]
        if not matches:
            return "No matching sightings on other cameras."

        count = len(matches)
        cameras = len(self.cameras)
        span = self.points[-1].ts - self.points[0].ts
        minutes = max(1, round(span.total_seconds() / 60))

        sentence = (
            f"{count} matching sighting{'s' if count != 1 else ''} "
            f"across {cameras} camera{'s' if cameras != 1 else ''} "
            f"over {minutes} minute{'s' if minutes != 1 else ''}"
        )
        if self.blind_spots:
            gaps = len(self.blind_spots)
            sentence += f", with {gaps} period{'s' if gaps != 1 else ''} of no coverage"
        return sentence + "."


def find_blind_spots(
    points: list[TrailPoint], *, threshold: timedelta | None = None
) -> list[BlindSpot]:
    """Gaps between consecutive sightings longer than FR-M04-06's two minutes.

    **This says "we were not watching", not "they were not moving."** The
    distinction is the whole value of the marker: without it a trail with a
    twelve-minute hole reads as a person standing still, which is a claim the
    system has no basis for.
    """
    limit = threshold or timedelta(minutes=settings.REID_BLIND_SPOT_MINUTES)
    gaps: list[BlindSpot] = []
    for earlier, later in zip(points, points[1:], strict=False):
        if later.ts - earlier.ts > limit:
            gaps.append(BlindSpot(after=earlier.ts, before=later.ts))
    return gaps


def build_trail(
    *,
    subject_sighting_id: uuid.UUID,
    subject_camera_id: uuid.UUID,
    subject_ts: datetime,
    candidates: list[Candidate],
    threshold: float | None = None,
    window: timedelta | None = None,
) -> Trail:
    """Order candidates into a chronological trail — **backward and forward**.

    The requirement asks for both directions, and the reason is operational: an
    operator wants to know where somebody came from *and* where they went, and
    an alert is raised in the middle of that, not at the end. Sorting the whole
    window chronologically gives both for free — the subject simply sits
    somewhere in the middle.

    Candidates matching the subject's own sighting are dropped rather than
    scored: a vector compared with itself returns 1.0, which would present as
    the strongest link on the trail and is not a link at all.
    """
    floor = settings.REID_SIMILARITY_THRESHOLD if threshold is None else threshold
    span = window or timedelta(minutes=settings.REID_TRAIL_MINUTES)

    points = [
        TrailPoint(
            sighting_id=c.sighting_id,
            camera_id=c.camera_id,
            ts=c.ts,
            score=c.score,
        )
        for c in candidates
        if c.sighting_id != subject_sighting_id and c.score >= floor
    ]
    points.append(
        TrailPoint(
            sighting_id=subject_sighting_id,
            camera_id=subject_camera_id,
            ts=subject_ts,
            score=1.0,
            is_subject=True,
        )
    )
    points.sort(key=lambda p: p.ts)

    return Trail(
        subject_sighting_id=subject_sighting_id,
        points=points,
        blind_spots=find_blind_spots(points),
        threshold=floor,
        window=span,
    )


__all__ = [
    "BlindSpot",
    "Trail",
    "TrailPoint",
    "build_trail",
    "find_blind_spots",
]

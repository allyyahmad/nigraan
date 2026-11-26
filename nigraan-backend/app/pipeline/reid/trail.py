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
class TrailStop:
    """Consecutive sightings on one camera: one stop on the route."""

    camera_id: uuid.UUID
    first_seen: datetime
    last_seen: datetime
    sightings: int
    #: The strongest link here, or `None` for a stop made only of the chosen sighting.
    best_score: float | None
    #: The sighting whose picture represents this stop.
    sighting_id: uuid.UUID
    has_subject: bool


@dataclass(slots=True, frozen=True)
class Trail:
    """A chronological path, and the holes in it."""

    subject_sighting_id: uuid.UUID
    points: list[TrailPoint]
    blind_spots: list[BlindSpot]
    threshold: float
    window: timedelta
    #: Sightings on other cameras too weak to claim a move (D68), counted so the
    #: surface can say they were left out.
    weak_links_hidden: int = 0

    @property
    def stops(self) -> list[TrailStop]:
        """The route: chronological, one entry per unbroken stay on a camera."""
        gap = timedelta(seconds=settings.REID_STOP_GAP_SECONDS)
        groups: list[list[TrailPoint]] = []
        for point in self.points:
            last = groups[-1][-1] if groups else None
            if last and last.camera_id == point.camera_id and point.ts - last.ts <= gap:
                groups[-1].append(point)
            else:
                groups.append([point])
        return [s for s in (_stop(group) for group in groups) if _worth_a_stop(s)]

    @property
    def links_left_out(self) -> int:
        """Matches too weak to place the person anywhere: elsewhere (D68) and
        scattered single sightings on this camera. Said out loud, not dropped."""
        shown = sum(s.sightings for s in self.stops)
        return self.weak_links_hidden + len(self.points) - shown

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


def _stop(group: list[TrailPoint]) -> TrailStop:
    links = [p for p in group if not p.is_subject]
    subject = next((p for p in group if p.is_subject), None)
    shown = subject or max(links, key=lambda p: p.score)
    return TrailStop(
        camera_id=group[0].camera_id,
        first_seen=group[0].ts,
        last_seen=group[-1].ts,
        sightings=len(group),
        best_score=max((p.score for p in links), default=None),
        sighting_id=shown.sighting_id,
        has_subject=subject is not None,
    )


def _worth_a_stop(stop: TrailStop) -> bool:
    """A stop on the route claims the person was there, so away from the chosen
    sighting it needs what a move needs (D68): one 0.80 match every few minutes
    is a look-alike, or a loop of the same footage, not a person coming back."""
    if stop.has_subject:
        return True
    return (
        stop.sightings >= settings.REID_CROSS_CAMERA_MIN_SIGHTINGS
        and (stop.best_score or 0.0) >= settings.REID_CROSS_CAMERA_THRESHOLD
    )


def _runs(points: list[TrailPoint], gap: timedelta) -> list[list[TrailPoint]]:
    """Chronological points split wherever consecutive ones are `gap` apart."""
    runs: list[list[TrailPoint]] = []
    for point in points:
        if runs and point.ts - runs[-1][-1].ts <= gap:
            runs[-1].append(point)
        else:
            runs.append([point])
    return runs


def _confirmed_elsewhere(
    points: list[TrailPoint], subject_camera_id: uuid.UUID, subject_ts: datetime
) -> tuple[list[TrailPoint], int]:
    """D68: keep a sighting on another camera only if it can carry the claim
    "they moved": a strong score, more than once in a run, and not while the
    subject's own camera has them. Returns what survives and how many did not."""
    gap = timedelta(seconds=settings.REID_STOP_GAP_SECONDS)
    here = sorted((p for p in points if p.camera_id == subject_camera_id), key=lambda p: p.ts)
    home = next(
        (r for r in _runs(here, gap) if r[0].ts <= subject_ts <= r[-1].ts),
        None,
    )
    home_from = home[0].ts if home else subject_ts
    home_to = home[-1].ts if home else subject_ts

    kept: list[TrailPoint] = [p for p in points if p.camera_id == subject_camera_id]
    elsewhere = [p for p in points if p.camera_id != subject_camera_id]
    for camera_id in {p.camera_id for p in elsewhere}:
        mine = sorted((p for p in elsewhere if p.camera_id == camera_id), key=lambda p: p.ts)
        strong = [p for p in mine if p.score >= settings.REID_CROSS_CAMERA_THRESHOLD]
        for run in _runs(strong, gap):
            overlaps = run[0].ts <= home_to and run[-1].ts >= home_from
            if len(run) >= settings.REID_CROSS_CAMERA_MIN_SIGHTINGS and not overlaps:
                kept.extend(run)
    return kept, len(points) - len(kept)


#: Sightings on one camera this close together are different people in the same view.
_SAME_MOMENT = timedelta(seconds=0.6)


def _distinct(candidates: list[Candidate], subject: uuid.UUID, margin: float) -> set[uuid.UUID]:
    """D69: the sightings that beat everyone else in view at their moment by `margin`.

    In a crowd some stranger always scores high, and a run of "matches" builds up
    by chance (one false move between scenes at 0.85-0.88, measured live). A link
    only counts if it is clearly this person rather than whoever else the camera
    saw at the same moment. Needs the candidates below the floor too, as rivals.
    """
    if margin <= 0:
        return {c.sighting_id for c in candidates}
    by_camera: dict[uuid.UUID, list[Candidate]] = {}
    for c in candidates:
        if c.sighting_id != subject:
            by_camera.setdefault(c.camera_id, []).append(c)
    keep: set[uuid.UUID] = set()
    for rows in by_camera.values():
        rows.sort(key=lambda c: c.ts)
        start = 0
        for c in rows:
            while rows[start].ts < c.ts - _SAME_MOMENT:
                start += 1
            rival = 0.0
            for other in rows[start:]:
                if other.ts > c.ts + _SAME_MOMENT:
                    break
                if other.sighting_id != c.sighting_id:
                    rival = max(rival, other.score)
            if c.score - rival >= margin:
                keep.add(c.sighting_id)
    return keep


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
    margin: float | None = None,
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
    lead = settings.REID_DISTINCT_MARGIN if margin is None else margin
    distinct = _distinct(candidates, subject_sighting_id, lead)

    points = [
        TrailPoint(
            sighting_id=c.sighting_id,
            camera_id=c.camera_id,
            ts=c.ts,
            score=c.score,
        )
        for c in candidates
        if c.sighting_id != subject_sighting_id and c.score >= floor and c.sighting_id in distinct
    ]
    points, hidden = _confirmed_elsewhere(points, subject_camera_id, subject_ts)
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
        weak_links_hidden=hidden,
    )


__all__ = [
    "BlindSpot",
    "Trail",
    "TrailPoint",
    "TrailStop",
    "build_trail",
    "find_blind_spots",
]

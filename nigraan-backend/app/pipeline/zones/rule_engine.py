"""`ZoneRuleEngine` — Intrusion, decided by geometry — FR-M03-08, task 3.1.

**This is the whole of BDR-003.** Intrusion is not a class the model can emit;
it is a predicate over a person, a place and a time: *was this person's ground
point inside an active polygon during that polygon's active hours?* No model
runs, nothing is inferred, and the answer is the same every time — which is why
Phase 3 is the phase that makes the system real without any trained weights.

**The ground point, not the box centre.** A person's bounding box is a standing
figure, so its centre is somewhere around their chest — a metre or so above the
floor and, on any camera that is not looking straight down, projected well
*inside* the boundary they are standing outside of. The bottom-centre of the box
is where they are touching the ground, and that is the point a zone is drawn
about. Using the centre makes a zone fire early on approach and keep firing
after someone steps out, and both look like a jittery rule rather than a wrong
reference point.

**Normalised coordinates throughout.** Polygons are stored in [0, 1] because
M02 may ingest a camera's sub-stream at a different resolution (FR-M02-01); a
pixel polygon would describe a different region the moment ingestion switched.
Detections are normalised by the caller against the frame they came from.

**Prepared geometry, because the budget is 1 ms.** Shapely's `prepare()` builds
an index once per zone; without it every test walks the ring. The engine is
built once per configuration and reused across frames, so preparation is paid
at load and not per person.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime

from shapely import prepare
from shapely.geometry import Point, Polygon

from app.models.incident import IncidentPriority
from app.pipeline.zones.schedule import ScheduleMatcher

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """A person detection from Bouncer-2, in **normalised** frame coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def ground_point(self) -> tuple[float, float]:
        """Bottom-centre: where the person meets the floor.

        `y2` is the bottom edge because image coordinates grow downward.
        """
        return ((self.x1 + self.x2) / 2.0, self.y2)

    @classmethod
    def from_pixels(cls, x1: float, y1: float, x2: float, y2: float, width: int, height: int):
        """Normalise a detection against the frame it came from."""
        if width <= 0 or height <= 0:
            raise ValueError(f"frame size must be positive, got {width}x{height}")
        return cls(x1 / width, y1 / height, x2 / width, y2 / height)


@dataclass(frozen=True, slots=True)
class ZoneMatch:
    """A person was inside an armed zone."""

    zone_id: uuid.UUID
    zone_name: str
    priority: IncidentPriority
    is_guard_zone: bool
    ground_point: tuple[float, float]


class _CompiledZone:
    """A zone with its geometry and schedule prepared for repeated evaluation."""

    __slots__ = ("zone_id", "name", "priority", "is_guard_zone", "polygon", "schedule")

    def __init__(self, row) -> None:
        self.zone_id = row.zone_id
        self.name = row.name
        self.priority = row.default_priority
        self.is_guard_zone = row.is_guard_zone
        self.polygon = Polygon([(float(x), float(y)) for x, y in row.polygon])
        # Builds the index once. Without it Shapely walks the ring per test,
        # and a busy frame is a dozen people against several zones.
        prepare(self.polygon)
        self.schedule = ScheduleMatcher(row.active_schedule)


class ZoneRuleEngine:
    """Evaluates person detections against the configured zones.

    Constructed from zone rows and then read-only. Hot-reload (task 3.7)
    replaces the whole engine rather than mutating one, so a frame is never
    evaluated against a half-applied configuration.
    """

    __slots__ = ("_zones",)

    def __init__(self, zones) -> None:
        compiled = []
        for row in zones:
            # A zone that cannot be compiled must not take the pipeline down
            # with it: the other zones still work, and a camera with one broken
            # polygon should keep detecting on the rest.
            try:
                compiled.append(_CompiledZone(row))
            except Exception:
                log.exception(
                    "zone %s has unusable geometry and was skipped", getattr(row, "zone_id", "?")
                )
        self._zones = tuple(compiled)

    def __len__(self) -> int:
        return len(self._zones)

    @property
    def zone_ids(self) -> tuple[uuid.UUID, ...]:
        return tuple(z.zone_id for z in self._zones)

    def evaluate(
        self,
        box: BoundingBox,
        *,
        now: datetime | None = None,
        zone_ids: set[uuid.UUID] | None = None,
        guard_zones: bool | None = None,
    ) -> ZoneMatch | None:
        """The armed zone this person is standing in, or `None`.

        `guard_zones` selects which kind of zone answers: `False` for the
        Intrusion rule, `True` for weapon suppression, `None` for either.

        **The Intrusion rule must pass `False`.** WORKFLOW B2 step 6: guard
        zones "exist to suppress weapon signals, and a guard standing in the
        guard post is not an intrusion". Until task 5.9a the runner evaluated
        every zone, so a guard zone — armed, by definition, during its shift —
        raised an Intrusion on the guard standing in it. And because the best
        match wins, a guard zone could also *hide* a restricted zone it
        overlapped. Filtering before ranking fixes both.

        `zone_ids` restricts evaluation to the zones covering this camera —
        a zone belongs to a camera's field of view, so testing a detection
        against another camera's polygons would fire on coordinates that mean
        nothing.

        **Returns the highest-priority match**, not the first. Overlapping
        zones are legitimate — a car park inside a perimeter — and the more
        serious one is the one worth raising.
        """
        point = Point(*box.ground_point)
        best: ZoneMatch | None = None
        best_rank = len(_PRIORITY_RANK)

        for zone in self._zones:
            if zone_ids is not None and zone.zone_id not in zone_ids:
                continue
            if guard_zones is not None and zone.is_guard_zone is not guard_zones:
                continue
            # Geometry first: it is the cheaper test, and most detections are
            # outside most zones.
            if not zone.polygon.contains(point):
                continue
            if not zone.schedule.is_active(now):
                continue

            rank = _PRIORITY_RANK[zone.priority]
            if rank < best_rank:
                best_rank = rank
                best = ZoneMatch(
                    zone_id=zone.zone_id,
                    zone_name=zone.name,
                    priority=zone.priority,
                    is_guard_zone=zone.is_guard_zone,
                    ground_point=box.ground_point,
                )
        return best

    def evaluate_all(
        self,
        boxes: list[BoundingBox],
        *,
        now: datetime | None = None,
        zone_ids: set[uuid.UUID] | None = None,
        guard_zones: bool | None = None,
    ) -> list[ZoneMatch]:
        """One match per person, for a whole frame's detections."""
        matches = []
        for box in boxes:
            match = self.evaluate(box, now=now, zone_ids=zone_ids, guard_zones=guard_zones)
            if match is not None:
                matches.append(match)
        return matches


_PRIORITY_RANK = {
    IncidentPriority.CRITICAL: 0,
    IncidentPriority.HIGH: 1,
    IncidentPriority.MEDIUM: 2,
    IncidentPriority.LOW: 3,
}

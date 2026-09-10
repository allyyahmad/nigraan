"""Zone request/response shapes — including `ZoneSchedule`.

`ZoneSchedule` is the second half of drift item **D10**. It is a payload shape
rather than a table (see the note on `Zone.active_schedule`), so this module is
where it becomes a real, validated thing instead of an untyped JSON blob.

The validation here is not decorative. A zone whose polygon or hours are wrong
produces a steady stream of false intrusion alerts — risk **M03-R6** — and
because Intrusion is a deterministic predicate rather than a model output
(BDR-003), there is no confidence score to filter them out afterwards. A bad
zone is bad alerts until somebody edits it. Rejecting malformed geometry at the
API boundary is the only place the problem is cheap.

Field names and types match `nigraan-frontend/src/types/index.ts` (`Zone`,
`ZoneSchedule`) exactly.
"""

import re
import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.incident import IncidentPriority

# 'HH:MM', 24-hour. Anchored, so '9:00' and '24:00' are both rejected.
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

Polygon = list[tuple[float, float]]


def _validate_polygon(v: Polygon) -> Polygon:
    """Reject geometry the rule engine cannot use.

    A module-level function because both `ZoneBase` and `ZoneUpdate` need it
    and the two disagree about whether the field may be absent. Three points
    is the minimum that encloses any area, which `Field(min_length=3)` covers;
    what it cannot catch is the two problems below.
    """
    # Coordinates outside the frame would place part of a zone where no pixel
    # exists — accepted silently, then never matched.
    for x, y in v:
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValueError("polygon coordinates must be normalised to 0.0-1.0")
    # Duplicate consecutive vertices give Shapely a degenerate ring.
    if any(v[i] == v[i - 1] for i in range(1, len(v))):
        raise ValueError("polygon must not repeat consecutive vertices")
    # The ring closes implicitly — last vertex joins first — so an explicit
    # closing vertex is itself a degenerate edge.
    if v[0] == v[-1]:
        raise ValueError("polygon must not repeat its first vertex at the end")
    return v


class ZoneSchedule(BaseModel):
    """One active window: a set of weekdays plus a start and end time.

    A zone's `active_schedule` is a list of these, and the zone is active when
    *any* window matches. That is what makes "weeknights and all weekend"
    expressible as two entries rather than one awkward one.
    """

    # 0 = Sunday … 6 = Saturday, matching the frontend type and JavaScript's
    # Date.getDay(), so the editor and the rule engine cannot disagree about
    # which day a number means.
    days: list[int] = Field(min_length=1)

    start_time: str
    end_time: str

    @field_validator("days")
    @classmethod
    def _days_in_range(cls, v: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in v):
            raise ValueError("days must be in 0-6, where 0 is Sunday")
        if len(set(v)) != len(v):
            raise ValueError("days must not repeat")
        return sorted(v)

    @field_validator("start_time", "end_time")
    @classmethod
    def _valid_clock_time(cls, v: str) -> str:
        if not _TIME_RE.match(v):
            raise ValueError("time must be 'HH:MM' in 24-hour form")
        return v

    @property
    def wraps_midnight(self) -> bool:
        """True for a window like 22:00-06:00.

        Deliberately allowed, and the reason `end_time < start_time` is not a
        validation error: the overnight shift is the single most likely thing
        anyone will configure, and forbidding it would force two windows and a
        day-offset that the editor would get wrong.

        The rule engine must therefore treat a wrapping window as spanning
        into the following day. `days` refers to the day the window *starts*.
        """
        return self.end_time < self.start_time


def _validate_schedule(v: list["ZoneSchedule"]) -> list["ZoneSchedule"]:
    """Reject windows that are armed for zero minutes. **Input only.**

    `08:00-08:00` used to be accepted, and `Window.covers` then evaluates
    `start <= minute < end` — false for every minute of the week, measured. The
    zone sat in the operator's list reading "Sun-Sat 08:00 to 08:00", looked
    armed, and raised nothing: risk **M03-R6** in its quietest form. The wrap
    check does not catch it either, because `end < start` is false when they
    are equal. "All day" is `00:00-23:59`.

    **Attached to `ZoneCreate` and `ZoneUpdate`, deliberately not to
    `ZoneSchedule` or `ZoneOut`.** Putting it on the shared model made
    `GET /zones?include_inactive=true` return **500** — Pydantic validates on
    the way out too, so one row stored before the rule existed took the whole
    list endpoint down. Validate what arrives; serialise what is already
    there. A read path must never fail on data the database already holds.
    """
    for window in v:
        if window.start_time == window.end_time:
            raise ValueError(
                "start_time and end_time are identical, so this window covers no time; "
                "use 00:00-23:59 for all day"
            )
    return v


class ZoneBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)

    # **The camera whose frame the polygon was drawn on.**
    #
    # Optional so a zone can be drafted before it is aimed, but a zone without
    # one is never evaluated: the polygon is in normalised *frame* coordinates,
    # which describe a region of one camera's view and mean nothing without it.
    # `PipelineRunner` logs a warning naming how many zones are in this state,
    # rather than silently testing them against every camera — which would fire
    # on coordinates that mean nothing there.
    camera_id: uuid.UUID | None = None

    # [[x, y], ...] in normalised frame coordinates, each in [0, 1].
    polygon: Polygon = Field(min_length=3)

    # An empty list means never active — see the note on the model column.
    active_schedule: list[ZoneSchedule] = Field(default_factory=list)

    default_priority: IncidentPriority = IncidentPriority.MEDIUM
    is_guard_zone: bool = False

    @field_validator("polygon")
    @classmethod
    def _check_polygon(cls, v: Polygon) -> Polygon:
        return _validate_polygon(v)


class ZoneCreate(ZoneBase):
    @field_validator("active_schedule")
    @classmethod
    def _check_schedule(cls, v: list[ZoneSchedule]) -> list[ZoneSchedule]:
        return _validate_schedule(v)


class ZoneUpdate(BaseModel):
    """Every field optional — the editor saves whatever the user touched.

    `is_active` is settable here but not on create: a zone is born active, and
    deactivating is a later decision.
    """

    name: str | None = Field(default=None, min_length=1, max_length=255)
    camera_id: uuid.UUID | None = None
    polygon: Polygon | None = Field(default=None, min_length=3)
    active_schedule: list[ZoneSchedule] | None = None
    default_priority: IncidentPriority | None = None
    is_guard_zone: bool | None = None
    is_active: bool | None = None

    @field_validator("polygon")
    @classmethod
    def _check_polygon(cls, v: Polygon | None) -> Polygon | None:
        return v if v is None else _validate_polygon(v)

    @field_validator("active_schedule")
    @classmethod
    def _check_schedule(cls, v: list[ZoneSchedule] | None) -> list[ZoneSchedule] | None:
        return v if v is None else _validate_schedule(v)


class ZoneOut(ZoneBase):
    zone_id: uuid.UUID
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}

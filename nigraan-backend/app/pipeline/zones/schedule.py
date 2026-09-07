"""`ScheduleMatcher` — is this zone armed right now? — FR-M03-08, task 3.2.

A zone is active when **any** of its windows matches. A window is a set of
weekdays plus a start and an end time, and the whole difficulty is in two
places:

**Midnight.** `22:00-06:00` is the most likely window anyone will ever
configure — it is the night shift — and it does not satisfy `start <= now <=
end`. `ZoneSchedule.wraps_midnight` names the case; this module has to get the
day right as well as the time. Per that schema, **`days` refers to the day the
window starts**, so a Monday 22:00-06:00 window is armed from Monday 22:00 to
Tuesday 06:00 — and at Tuesday 03:00 the matcher must look back at *Monday's*
entry, not Tuesday's.

**Timezone.** The window is wall-clock time at the site. Evaluating it against
UTC shifts a Karachi zone by five hours: it would arm at 03:00 and disarm at
11:00. Everything here converts to `settings.SITE_TIMEZONE` first, and every
function takes an explicit `now` so the behaviour is testable without waiting
for a Tuesday.

**No I/O, no clock of its own.** The engine calls this once per person
detection, inside a 1 ms budget, so it is arithmetic on integers and nothing
else.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from app.core.config import settings

# Minutes in a day, for the wrap arithmetic below.
DAY_MINUTES = 24 * 60


def _to_minutes(hhmm: str) -> int:
    """'22:00' -> 1320. Validated at the API boundary by `ZoneSchedule`."""
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def site_now(now: datetime | None = None, tz: str | None = None) -> datetime:
    """The current wall-clock time at the site.

    A naive `now` is treated as UTC rather than as local time. Every timestamp
    this system produces is timezone-aware UTC, so a naive one means somebody
    passed a bare `datetime.now()` — and silently reading that as site-local
    would be the five-hour bug this module exists to avoid.
    """
    zone = ZoneInfo(tz or settings.SITE_TIMEZONE)
    if now is None:
        return datetime.now(zone)
    if now.tzinfo is None:
        now = now.replace(tzinfo=ZoneInfo("UTC"))
    return now.astimezone(zone)


def weekday_index(moment: datetime) -> int:
    """0 = Sunday … 6 = Saturday.

    **Not** `datetime.weekday()`, which is 0 = Monday, and not `isoweekday()`,
    which is 1 = Monday. The schema pins 0 = Sunday to match JavaScript's
    `Date.getDay()` precisely so the zone editor and the rule engine cannot
    disagree about which day a stored number means — and that agreement is
    worth more than matching Python's own convention.
    """
    return (moment.weekday() + 1) % 7


@dataclass(frozen=True, slots=True)
class Window:
    """One active window, normalised to integers for the comparison."""

    days: frozenset[int]
    start: int  # minutes past midnight
    end: int

    @property
    def wraps_midnight(self) -> bool:
        return self.end < self.start

    @classmethod
    def from_schedule(cls, entry: dict) -> Window:
        return cls(
            days=frozenset(entry["days"]),
            start=_to_minutes(entry["start_time"]),
            end=_to_minutes(entry["end_time"]),
        )

    def covers(self, day: int, minute: int) -> bool:
        """Is `(day, minute)` inside this window?

        The wrapping case is two tests, not one, and they look at *different*
        days. A 22:00-06:00 window listed for Monday covers:

        - Monday from 22:00 to the end of the day, and
        - Tuesday from midnight to 06:00 — which is matched by asking whether
          **yesterday** was a listed day.
        """
        if not self.wraps_midnight:
            return day in self.days and self.start <= minute < self.end

        # Late-evening half: today must be a listed day.
        if day in self.days and minute >= self.start:
            return True
        # Early-morning half: *yesterday* must have been a listed day.
        yesterday = (day - 1) % 7
        return yesterday in self.days and minute < self.end


class ScheduleMatcher:
    """Evaluates a zone's `active_schedule`.

    Built once per zone when the engine loads its configuration, so parsing
    'HH:MM' happens at load time rather than per detection.
    """

    __slots__ = ("_windows",)

    def __init__(self, active_schedule: list[dict] | None) -> None:
        self._windows = tuple(Window.from_schedule(e) for e in (active_schedule or []))

    @property
    def is_always_inactive(self) -> bool:
        """An empty schedule means **never** active, not always.

        The model's own note says so, and the safer reading is the correct one:
        a zone somebody drew but never scheduled should raise nothing, rather
        than alarm around the clock until they notice.
        """
        return not self._windows

    def is_active(self, now: datetime | None = None, tz: str | None = None) -> bool:
        if not self._windows:
            return False
        moment = site_now(now, tz)
        day = weekday_index(moment)
        minute = moment.hour * 60 + moment.minute
        return any(w.covers(day, minute) for w in self._windows)

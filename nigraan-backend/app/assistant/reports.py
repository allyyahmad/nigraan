"""Fixed reports: a day, a camera, one incident (the assistant's Reports tab).

**Chosen, not asked for.** The question box matches words to a closed set of
templates, and a question it does not recognise gets "I can't answer that",
which in front of someone reads as broken. A report is picked from a list with
its filters, so it always answers. Same rules as the rest of the assistant: read
from the record with fixed, parameterised queries, written with fixed sentences,
no model anywhere (FR-M12-05), so it works with the internet down.

One query per report fetches the window's incidents with the first time each
entered every status (the same timeline `analytics/summary.py` builds), and the
figures, sentences and tables are worked out from those rows here. A day is a
few hundred rows at most, a camera's month a few thousand.
"""

from __future__ import annotations

import statistics
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.schemas.assistant import ReportFigure, ReportOut, ReportSection

SITE = ZoneInfo(settings.SITE_TIMEZONE)
#: The longest camera report: a month is a review, a year is an export.
MAX_CAMERA_DAYS = 31

_CLASS_WORDS = {
    "UNCLASSIFIED": "Unclassified anomaly",
    "CAMERA_OFFLINE": "Camera offline",
}
_STATUS_WORDS = {
    "DETECTED": "Detected",
    "PENDING_VERIFICATION": "Waiting for a decision",
    "VERIFIED": "Verified, waiting for a guard",
    "DISPATCHED": "Guard dispatched",
    "ACKNOWLEDGED": "Guard on the way",
    "ON_SCENE": "Guard on scene",
    "RESOLVED": "Resolved",
    "DISMISSED": "Dismissed",
}
_REASON_WORDS = {
    "FRIENDS_PLAYFUL": "Friends or play, not a fight",
    "CAMERA_ARTEFACT": "Camera artefact (glare, rain, insects)",
    "ANIMAL_VEHICLE": "An animal or a vehicle",
    "LOW_VIDEO_QUALITY": "Too poor to tell",
    "OTHER": "Something else",
}
_PRIORITIES = ("CRITICAL", "HIGH", "MEDIUM", "LOW")
_CLOSED = {"RESOLVED", "DISMISSED"}

_TIMELINE = text(
    """
with firsts as (
    select e.incident_id, e.new_status, min(e.ts) as ts
    from incident_events e
    join incidents i on i.incident_id = e.incident_id
    where i.detection_time >= :since and i.detection_time < :until
      and (cast(:camera as uuid) is null or i.camera_id = cast(:camera as uuid))
    group by e.incident_id, e.new_status
)
select i.incident_id, i.detection_time, i.status::text as status,
    i.crime_class::text as crime_class, i.source::text as source,
    i.priority::text as priority, i.dismissal_reason::text as dismissal_reason,
    c.name as camera, u.full_name as guard, i.guard_id,
    min(f.ts) filter (where f.new_status = 'VERIFIED') as verified,
    min(f.ts) filter (where f.new_status = 'DISMISSED') as dismissed,
    min(f.ts) filter (where f.new_status = 'ON_SCENE') as on_scene
from incidents i
join cameras c on c.camera_id = i.camera_id
left join users u on u.user_id = i.guard_id
left join firsts f on f.incident_id = i.incident_id
where i.detection_time >= :since and i.detection_time < :until
  and (cast(:camera as uuid) is null or i.camera_id = cast(:camera as uuid))
group by i.incident_id, c.name, u.full_name
order by i.detection_time
"""
)


# ── words ─────────────────────────────────────────────────────────────────────


def incident_name(crime_class: str, source: str) -> str:
    """The console's name for it: a guard's panic is a panic button, not "Unclassified"."""
    if source == "PANIC" and crime_class == "UNCLASSIFIED":
        return "Panic button"
    return _CLASS_WORDS.get(crime_class, crime_class)


def duration(seconds: float | None) -> str:
    if seconds is None:
        return "None yet"
    s = max(0, round(seconds))
    if s < 60:
        return f"{s} s"
    if s < 3600:
        return f"{s // 60} min {s % 60:02d} s"
    return f"{s // 3600} h {(s % 3600) // 60:02d} min"


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def _was(n: int) -> str:
    return "was" if n == 1 else "were"


def _day_words(day: date) -> str:
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B %Y')}"


def _clock(moment: datetime) -> str:
    return moment.astimezone(SITE).strftime("%H:%M")


def day_window(day: date) -> tuple[datetime, datetime]:
    """Midnight to midnight on the estate's clock, in UTC."""
    start = datetime.combine(day, time(0), tzinfo=SITE)
    return start.astimezone(timezone.utc), (start + timedelta(days=1)).astimezone(timezone.utc)


# ── the figures every report shares ──────────────────────────────────────────


@dataclass
class _Tally:
    rows: list

    @property
    def total(self) -> int:
        return len(self.rows)

    @property
    def urgent(self) -> int:
        return sum(1 for r in self.rows if r.priority in ("CRITICAL", "HIGH"))

    @property
    def verified(self) -> int:
        return sum(1 for r in self.rows if r.verified is not None)

    @property
    def dismissed(self) -> int:
        return sum(1 for r in self.rows if r.status == "DISMISSED")

    @property
    def still_open(self) -> list:
        return [r for r in self.rows if r.status not in _CLOSED]

    @property
    def losses(self) -> list:
        return [r for r in self.rows if r.crime_class == "CAMERA_OFFLINE"]

    def dismissal_rate(self) -> float | None:
        decided = self.verified + self.dismissed
        return self.dismissed / decided if decided else None

    def median_decision(self) -> float | None:
        times = [
            (min(t for t in (r.verified, r.dismissed) if t) - r.detection_time).total_seconds()
            for r in self.rows
            if r.verified or r.dismissed
        ]
        return statistics.median(times) if times else None

    def median_response(self) -> float | None:
        times = [(r.on_scene - r.detection_time).total_seconds() for r in self.rows if r.on_scene]
        return statistics.median(times) if times else None

    def by_type(self) -> ReportSection:
        counts: dict[str, Counter] = {}
        for r in self.rows:
            counts.setdefault(incident_name(r.crime_class, r.source), Counter())[r.priority] += 1
        rows = sorted(counts.items(), key=lambda kv: -sum(kv[1].values()))
        return ReportSection(
            title="By type and priority",
            columns=["Type", "Total", *[p.title() for p in _PRIORITIES]],
            rows=[
                [name, str(sum(c.values())), *[str(c[p]) for p in _PRIORITIES]] for name, c in rows
            ],
            empty="No incidents.",
        )

    def dismissals(self) -> ReportSection:
        reasons = Counter(
            _REASON_WORDS.get(r.dismissal_reason or "OTHER", "Something else")
            for r in self.rows
            if r.status == "DISMISSED"
        )
        return ReportSection(
            title="Dismissed, and why",
            columns=["Reason", "Dismissed"],
            rows=[[reason, str(n)] for reason, n in reasons.most_common()],
            empty="Nothing was dismissed.",
        )

    def figures(self) -> list[ReportFigure]:
        rate = self.dismissal_rate()
        return [
            ReportFigure(label="Incidents raised", value=str(self.total)),
            ReportFigure(label="HIGH or CRITICAL", value=str(self.urgent)),
            ReportFigure(label="Verified as real", value=str(self.verified)),
            ReportFigure(
                label="Dismissed",
                value=str(self.dismissed),
                note=f"{rate:.0%} of those decided" if rate is not None else None,
            ),
            ReportFigure(label="Median time to a decision", value=duration(self.median_decision())),
            ReportFigure(
                label="Median time to a guard on scene",
                value=duration(self.median_response()),
                note="from detection",
            ),
        ]

    def outcome_sentences(self) -> list[str]:
        out = []
        decided = self.verified + self.dismissed
        if decided:
            rate = self.dismissal_rate() or 0.0
            out.append(
                f"{self.verified} {_was(self.verified)} verified as real and "
                f"{self.dismissed} dismissed as false alarms ({rate:.0%} of those decided)."
            )
        decision, response = self.median_decision(), self.median_response()
        if decision is not None:
            line = f"The median time to a decision was {duration(decision)}"
            if response is not None:
                line += f", and guards reached the scene a median of {duration(response)} after detection"
            out.append(line + ".")
        still = len(self.still_open)
        out.append(
            f"{_plural(still, 'incident')} {'is' if still == 1 else 'are'} still open."
            if still
            else "Nothing from this period is still open."
        )
        if self.losses:
            out.append(f"Cameras lost their picture {_plural(len(self.losses), 'time')}.")
        return out


async def _rows(db: AsyncSession, since: datetime, until: datetime, camera: uuid.UUID | None):
    params = {"since": since, "until": until, "camera": str(camera) if camera else None}
    return (await db.execute(_TIMELINE, params)).all()


def _incident_table(rows, title: str, empty: str) -> ReportSection:
    return ReportSection(
        title=title,
        columns=["Time", "Type", "Priority", "Camera", "Status"],
        rows=[
            [
                _clock(r.detection_time),
                incident_name(r.crime_class, r.source),
                r.priority.title(),
                r.camera,
                _STATUS_WORDS.get(r.status, r.status),
            ]
            for r in rows
        ],
        empty=empty,
    )


# ── the reports ───────────────────────────────────────────────────────────────


async def day_report(db: AsyncSession, day: date) -> ReportOut:
    since, until = day_window(day)
    tally = _Tally(list(await _rows(db, since, until, None)))
    words = _day_words(day)

    if not tally.total:
        summary = f"No incidents were raised on {words}."
    else:
        cameras = Counter(r.camera for r in tally.rows)
        hours = Counter(r.detection_time.astimezone(SITE).hour for r in tally.rows)
        hour, in_hour = hours.most_common(1)[0]
        camera, on_camera = cameras.most_common(1)[0]
        first = (
            f"{_plural(tally.total, 'incident')} {_was(tally.total)} raised on {words} "
            f"across {_plural(len(cameras), 'camera')}"
        )
        first += f", {tally.urgent} of them HIGH or CRITICAL." if tally.urgent else "."
        busiest = (
            f"The busiest hour was {hour:02d}:00 to {(hour + 1) % 24:02d}:00, with "
            f"{_plural(in_hour, 'incident')}, and {camera} raised the most, {on_camera}."
        )
        summary = " ".join([first, busiest, *tally.outcome_sentences()])

    hours = Counter(r.detection_time.astimezone(SITE).hour for r in tally.rows)
    per_camera: dict[str, Counter] = {}
    for r in tally.rows:
        c = per_camera.setdefault(r.camera, Counter())
        c["raised"] += 1
        c["verified"] += r.verified is not None
        c["dismissed"] += r.status == "DISMISSED"
        c["lost"] += r.crime_class == "CAMERA_OFFLINE"
    guards: dict[str, Counter] = {}
    for r in tally.rows:
        if r.guard_id is None:
            continue
        g = guards.setdefault(r.guard or "A guard", Counter())
        g["sent"] += 1
        g["on scene"] += r.on_scene is not None
        g["resolved"] += r.status == "RESOLVED"

    return ReportOut(
        kind="day",
        title=f"Day report: {words}",
        period="Midnight to midnight, Pakistan time",
        summary=summary,
        figures=tally.figures(),
        sections=[
            tally.by_type(),
            ReportSection(
                title="Hour by hour",
                columns=["Hour", "Incidents"],
                rows=[
                    [f"{h:02d}:00 to {(h + 1) % 24:02d}:00", str(n)]
                    for h, n in sorted(hours.items())
                ],
                empty="No incidents.",
            ),
            ReportSection(
                title="By camera",
                columns=["Camera", "Raised", "Verified", "Dismissed", "Picture lost"],
                rows=[
                    [
                        name,
                        str(c["raised"]),
                        str(c["verified"]),
                        str(c["dismissed"]),
                        str(c["lost"]),
                    ]
                    for name, c in sorted(per_camera.items(), key=lambda kv: -kv[1]["raised"])
                ],
                empty="No incidents.",
            ),
            tally.dismissals(),
            ReportSection(
                title="Guards",
                columns=["Guard", "Sent", "Reached the scene", "Resolved"],
                rows=[
                    [name, str(g["sent"]), str(g["on scene"]), str(g["resolved"])]
                    for name, g in sorted(guards.items(), key=lambda kv: -kv[1]["sent"])
                ],
                empty="No guard was sent.",
            ),
            _incident_table(
                tally.still_open[-15:], "Still open", "Nothing from this day is still open."
            ),
        ],
        generated_at=datetime.now(timezone.utc),
    )


async def camera_report(
    db: AsyncSession, camera_id: uuid.UUID, camera_name: str, start: date, end: date
) -> ReportOut:
    since, _ = day_window(start)
    _, until = day_window(end)
    tally = _Tally(list(await _rows(db, since, until, camera_id)))
    period = _day_words(start) if start == end else f"{_day_words(start)} to {_day_words(end)}"

    if not tally.total:
        summary = f"{camera_name} raised no incidents from {period}."
    else:
        first = f"{camera_name} raised {_plural(tally.total, 'incident')} from {period}"
        first += f", {tally.urgent} of them HIGH or CRITICAL." if tally.urgent else "."
        kinds = Counter(incident_name(r.crime_class, r.source) for r in tally.rows)
        kind, n = kinds.most_common(1)[0]
        common = f"The most common was {kind}, {_plural(n, 'time')}."
        summary = " ".join([first, common, *tally.outcome_sentences()])

    hours = Counter(r.detection_time.astimezone(SITE).hour for r in tally.rows)
    return ReportOut(
        kind="camera",
        title=f"Camera report: {camera_name}",
        period=f"{period}, Pakistan time",
        summary=summary,
        figures=[
            *tally.figures()[:4],
            ReportFigure(label="Picture lost", value=str(len(tally.losses))),
            tally.figures()[4],
        ],
        sections=[
            tally.by_type(),
            ReportSection(
                title="Busiest hours of the day",
                columns=["Hour", "Incidents"],
                rows=[
                    [f"{h:02d}:00 to {(h + 1) % 24:02d}:00", str(n)]
                    for h, n in hours.most_common(5)
                ],
                empty="No incidents.",
            ),
            tally.dismissals(),
            _incident_table(
                list(reversed(tally.rows))[:10], "The last ten incidents", "No incidents."
            ),
        ],
        generated_at=datetime.now(timezone.utc),
    )


_EVENTS = text(
    """
select e.ts, e.new_status, e.actor_role, u.full_name as actor, e.notes
from incident_events e
left join users u on u.user_id = e.actor_id
where e.incident_id = :incident
order by e.ts
"""
)
_ONE = text(
    """
select i.incident_id, i.detection_time, i.status::text as status,
    i.crime_class::text as crime_class, i.source::text as source,
    i.priority::text as priority, i.dismissal_reason::text as dismissal_reason,
    c.name as camera, c.area, u.full_name as guard
from incidents i
join cameras c on c.camera_id = i.camera_id
left join users u on u.user_id = i.guard_id
where i.incident_id = :incident
"""
)


async def incident_report(
    db: AsyncSession, incident_id: uuid.UUID, narrative: str
) -> ReportOut | None:
    one = (await db.execute(_ONE, {"incident": incident_id})).first()
    if one is None:
        return None
    events = (await db.execute(_EVENTS, {"incident": incident_id})).all()
    first = {}
    for e in events:
        first.setdefault(e.new_status, e.ts)
    decided = min((first[s] for s in ("VERIFIED", "DISMISSED") if s in first), default=None)
    on_scene = first.get("ON_SCENE")
    name = incident_name(one.crime_class, one.source)
    where = one.camera + (f" ({one.area})" if one.area else "")
    local = one.detection_time.astimezone(SITE)

    return ReportOut(
        kind="incident",
        title=f"Incident report: {name} at {one.camera}",
        period=f"Detected {_day_words(local.date())} at {local.strftime('%H:%M:%S')}, Pakistan time",
        summary=narrative,
        figures=[
            ReportFigure(label="Type", value=name),
            ReportFigure(label="Priority", value=one.priority.title()),
            ReportFigure(label="Status", value=_STATUS_WORDS.get(one.status, one.status)),
            ReportFigure(label="Where", value=where),
            ReportFigure(
                label="Time to a decision",
                value=duration((decided - one.detection_time).total_seconds() if decided else None),
            ),
            ReportFigure(
                label="Guard on scene after",
                value=duration(
                    (on_scene - one.detection_time).total_seconds() if on_scene else None
                ),
                note=one.guard,
            ),
        ],
        sections=[
            ReportSection(
                title="What happened, step by step",
                columns=["Time", "Step", "By"],
                rows=[
                    [
                        e.ts.astimezone(SITE).strftime("%H:%M:%S"),
                        _STATUS_WORDS.get(
                            e.new_status, e.new_status.replace("_", " ").capitalize()
                        ),
                        e.actor or e.actor_role.replace("_", " ").capitalize(),
                    ]
                    for e in events
                ],
                empty="No steps recorded.",
            ),
        ],
        generated_at=datetime.now(timezone.utc),
        incident_id=incident_id,
    )


__all__ = ["MAX_CAMERA_DAYS", "camera_report", "day_report", "duration", "incident_report"]

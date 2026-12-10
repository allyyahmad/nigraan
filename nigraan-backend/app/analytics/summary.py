"""The review's headline figures: how much happened and how fast the estate answered.

**From the record, not estimated.** Counts come from `incidents`; every
duration from the first time the incident's log entered each status
(`incident_events`), the same reading the incident's own response log uses
(first entry, not last, so a reopened incident does not look faster than it
was). A median over no incidents is `None`, never zero: "no response" and "an
instant response" are different answers.

Each figure is given for the window and for the window before it, so the page
can say whether things are getting better without inventing a target.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import Depends
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics.review import TZ, Days, Reviewer
from app.analytics.router import router
from app.db.session import get_db


class Period(BaseModel):
    raised: int
    #: Reached `VERIFIED` at some point, whatever happened after.
    verified: int
    dismissed: int
    resolved: int
    #: Dismissed over decided (verified or dismissed); `None` with no decisions.
    dismissal_rate: float | None
    #: Of the incidents a guard closed, the share where the guard found a real incident.
    real_share: float | None
    #: Medians in seconds; `None` when no incident in the window went through that phase.
    decision_seconds: float | None
    dispatch_seconds: float | None
    arrival_seconds: float | None
    response_seconds: float | None


class Week(BaseModel):
    #: The Monday the week starts on, in the estate's time.
    week: str
    raised: int
    response_seconds: float | None


class ClassCount(BaseModel):
    crime_class: str
    raised: int
    verified: int


class Summary(BaseModel):
    days: int
    current: Period
    previous: Period
    weekly: list[Week]
    by_class: list[ClassCount]


# One row per incident in the window, with the first time it entered each status.
_FIRSTS = """
with firsts as (
    select e.incident_id, e.new_status, min(e.ts) as ts
    from incident_events e
    join incidents i on i.incident_id = e.incident_id
    where i.detection_time >= :since and i.detection_time < :until
    group by e.incident_id, e.new_status
), timeline as (
    select i.incident_id, i.detection_time, i.status, i.crime_class, i.guard_outcome,
        min(f.ts) filter (where f.new_status = 'VERIFIED') as verified,
        min(f.ts) filter (where f.new_status = 'DISMISSED') as dismissed,
        min(f.ts) filter (where f.new_status = 'DISPATCHED') as dispatched,
        min(f.ts) filter (where f.new_status = 'ON_SCENE') as on_scene
    from incidents i
    left join firsts f on f.incident_id = i.incident_id
    where i.detection_time >= :since and i.detection_time < :until
    group by i.incident_id
)
"""

_PERIOD = text(
    _FIRSTS
    + """
select
    count(*) as raised,
    count(verified) as verified,
    count(*) filter (where status = 'DISMISSED') as dismissed,
    count(*) filter (where status = 'RESOLVED') as resolved,
    count(*) filter (where guard_outcome is not null) as outcomes,
    count(*) filter (where guard_outcome = 'REAL_INCIDENT') as real,
    percentile_cont(0.5) within group (
        order by extract(epoch from least(verified, dismissed) - detection_time)
    ) filter (where coalesce(verified, dismissed) is not null) as decision,
    percentile_cont(0.5) within group (order by extract(epoch from dispatched - verified))
        filter (where dispatched is not null and verified is not null and dispatched >= verified)
        as dispatch,
    percentile_cont(0.5) within group (order by extract(epoch from on_scene - dispatched))
        filter (where on_scene is not null and dispatched is not null) as arrival,
    percentile_cont(0.5) within group (order by extract(epoch from on_scene - detection_time))
        filter (where on_scene is not null) as response
from timeline
"""
)

_WEEKLY = text(
    _FIRSTS
    + """
select to_char(date_trunc('week', timezone(:tz, detection_time)), 'YYYY-MM-DD') as week,
    count(*) as raised,
    percentile_cont(0.5) within group (order by extract(epoch from on_scene - detection_time))
        filter (where on_scene is not null) as response
from timeline
group by 1
order by 1
"""
)

_BY_CLASS = text(
    _FIRSTS
    + """
select crime_class::text, count(*) as raised, count(verified) as verified
from timeline
group by 1
order by 2 desc
"""
)


def _seconds(value: float | None) -> float | None:
    return round(float(value), 1) if value is not None else None


async def _period(db: AsyncSession, since: datetime, until: datetime) -> Period:
    row = (await db.execute(_PERIOD, {"since": since, "until": until})).mappings().one()
    decided = row["verified"] + row["dismissed"]
    return Period(
        raised=row["raised"],
        verified=row["verified"],
        dismissed=row["dismissed"],
        resolved=row["resolved"],
        dismissal_rate=round(row["dismissed"] / decided, 3) if decided else None,
        real_share=round(row["real"] / row["outcomes"], 3) if row["outcomes"] else None,
        decision_seconds=_seconds(row["decision"]),
        dispatch_seconds=_seconds(row["dispatch"]),
        arrival_seconds=_seconds(row["arrival"]),
        response_seconds=_seconds(row["response"]),
    )


@router.get("/summary", response_model=Summary)
async def summary(
    _: Reviewer, db: Annotated[AsyncSession, Depends(get_db)], days: Days = 30
) -> Summary:
    """The window's headline figures beside the window before it, response times by
    week, and incidents by class (FR-M09-01, FR-M09-02, FR-M08-05)."""
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    window = {"since": since, "until": now}
    weekly = (await db.execute(_WEEKLY, {**window, "tz": TZ})).mappings().all()
    classes = (await db.execute(_BY_CLASS, window)).mappings().all()
    return Summary(
        days=days,
        current=await _period(db, since, now),
        previous=await _period(db, since - timedelta(days=days), since),
        weekly=[
            Week(week=w["week"], raised=w["raised"], response_seconds=_seconds(w["response"]))
            for w in weekly
        ],
        by_class=[
            ClassCount(crime_class=c["crime_class"], raised=c["raised"], verified=c["verified"])
            for c in classes
        ],
    )

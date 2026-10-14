"""Shadow mode and the SC-9 rate — FR-M10-06/07, task 5.8.

**The rate is what is tested, not the table.** Storing a row is trivial;
computing *"≤ 2 unverified alerts per camera per 8-hour shift"* correctly is
where this is won or lost, and two of these tests cover arithmetic that is easy
to get plausibly wrong — subtracting blind time from the denominator, and not
letting an estate mean hide one screaming camera.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, or_, select

from app.models.camera import Camera
from app.models.coverage import CoverageGap, GapCause
from app.models.shadow import ShadowAlert
from app.pipeline.shadow import (
    SC9_ALERTS_PER_SHIFT,
    SHIFT_HOURS,
    CameraRate,
    ShadowReport,
    measure,
    observed_hours,
    record_alert,
)

NOW = datetime(2026, 9, 18, 20, 0, tzinfo=timezone.utc)
SHIFT_START = NOW - timedelta(hours=SHIFT_HOURS)


@pytest.fixture
def session_factory(requires_stack):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
def label() -> str:
    """A `config_label` unique to this test.

    **`measure` is estate-wide by design**, so a test that filters on a shared
    label counts everybody's rows. A real shadow run on this stack used
    `"baseline"`, the tests used `"baseline"`, and two of them started counting
    149 live alerts. Scoping by label is also exactly what the column is for.
    """
    return f"test-{uuid.uuid4().hex[:8]}"


@pytest.fixture
async def camera_id(session_factory):
    """A real camera with **no coverage gap overlapping the test window**.

    Two versions of this fixture have now been wrong in the same way, and the
    second is the more instructive.

    `select(Camera).limit(1)` first picked the one camera with an open gap
    since 2026-09-11, so `observed_hours` correctly returned 0. Excluding
    currently-blind cameras fixed that case and left the real one: a **closed**
    gap can still overlap the window, and the cleanup below deleted only gaps
    whose `gap_start` was inside it.

    Found on 2026-09-21. Three cameras carried a DEGRADED gap running
    2026-09-17 22:08 → 2026-09-18 12:06, which **starts before `SHIFT_START`
    and ends six minutes inside the window**, so the cleanup missed it and
    `observed_hours` returned 7.889 against an expected 8. Which camera got
    picked was row-order dependent, so the suite passed until it did not.

    Both halves are now stated in terms of **overlap** rather than start time,
    which is the same arithmetic `observed_hours` itself uses — a gap that
    begins before a window and ends inside it is time the camera did not see.
    """
    async with session_factory() as session:
        blind = select(CoverageGap.camera_id).where(CoverageGap.gap_end.is_(None))
        found = (
            await session.execute(select(Camera).where(Camera.camera_id.not_in(blind)).limit(1))
        ).scalar_one_or_none()
        if found is None:
            pytest.skip("every camera is currently recorded as blind")
        cid = found.camera_id

    async def clean():
        async with session_factory() as session:
            await session.execute(delete(ShadowAlert).where(ShadowAlert.camera_id == cid))
            # **Overlap, not containment.** `gap_start >= SHIFT_START` leaves a
            # gap that began before the window and ended inside it, which is
            # exactly the row that broke this.
            await session.execute(
                delete(CoverageGap).where(
                    CoverageGap.camera_id == cid,
                    CoverageGap.gap_start < NOW,
                    or_(
                        CoverageGap.gap_end.is_(None),
                        CoverageGap.gap_end > SHIFT_START,
                    ),
                )
            )
            await session.commit()

    await clean()
    yield cid
    await clean()


# ── the arithmetic, which is where this is won or lost ────────────────────────


def rate(alerts: int, hours: float) -> CameraRate:
    return CameraRate(camera_id=uuid.uuid4(), alerts=alerts, observed_hours=hours)


def test_two_alerts_in_a_full_shift_meets_sc9():
    """The promise, stated exactly: ≤ 2 per camera per 8-hour shift."""
    assert rate(2, SHIFT_HOURS).passes_sc9


def test_three_alerts_in_a_full_shift_does_not():
    assert not rate(3, SHIFT_HOURS).passes_sc9


def test_the_rate_scales_to_a_shift_rather_than_counting_raw_alerts():
    """**One alert in one observed hour is eight per shift, not one.** A check
    that compared the raw count against 2 would pass a camera that is alerting
    every hour of the night."""
    hourly = rate(1, 1.0)
    assert hourly.per_shift == pytest.approx(8.0)
    assert not hourly.passes_sc9


def test_a_camera_that_observed_nothing_reports_zero_rather_than_dividing():
    """A camera dark for the whole window has no rate. `alerts / 0` is the bug
    that would report it as perfect."""
    assert rate(0, 0.0).per_hour == 0.0


def test_the_estate_mean_does_not_hide_one_screaming_camera():
    """**Why `worst_camera` is the verdict and the mean is context.** Nine quiet
    cameras and one alerting constantly averages to something acceptable while
    an operator is being interrupted every few minutes by the tenth.
    """
    quiet = [rate(0, SHIFT_HOURS) for _ in range(9)]
    loud = rate(40, SHIFT_HOURS)
    report = ShadowReport(since=SHIFT_START, until=NOW, cameras=[*quiet, loud])

    assert report.estate_per_shift <= SC9_ALERTS_PER_SHIFT + 2, "the mean looks tolerable"
    assert not report.passes_sc9, "and SC-9 must still fail"
    assert report.worst_camera.alerts == 40


def test_the_summary_says_whether_sc9_was_met():
    report = ShadowReport(since=SHIFT_START, until=NOW, cameras=[rate(1, SHIFT_HOURS)])
    assert "SC-9" in report.summary()
    assert "met" in report.summary()


# ── the denominator: observed hours, not wall clock ───────────────────────────


async def test_a_camera_with_no_gaps_observed_the_whole_window(session_factory, camera_id):
    async with session_factory() as session:
        hours = await observed_hours(session, camera_id, since=SHIFT_START, until=NOW)
    assert hours == pytest.approx(SHIFT_HOURS, abs=0.01)


async def test_blind_time_is_subtracted_from_the_denominator(session_factory, camera_id):
    """**The measurement is won or lost here.** Using wall clock would mean an
    estate with failing cameras reports a steadily *improving* false-alarm
    rate: a camera that raises nothing because it is dark would count as a
    camera behaving well.
    """
    async with session_factory() as session:
        session.add(
            CoverageGap(
                camera_id=camera_id,
                gap_start=SHIFT_START + timedelta(hours=1),
                gap_end=SHIFT_START + timedelta(hours=4),
                cause=GapCause.OFFLINE,
            )
        )
        await session.commit()
        hours = await observed_hours(session, camera_id, since=SHIFT_START, until=NOW)

    assert hours == pytest.approx(SHIFT_HOURS - 3, abs=0.01)


async def test_an_open_gap_runs_to_the_end_of_the_window(session_factory, camera_id):
    """`gap_end IS NULL` means the camera is still dark — it did not quietly
    come back when nobody was looking."""
    async with session_factory() as session:
        session.add(
            CoverageGap(
                camera_id=camera_id,
                gap_start=NOW - timedelta(hours=2),
                gap_end=None,
                cause=GapCause.OFFLINE,
            )
        )
        await session.commit()
        hours = await observed_hours(session, camera_id, since=SHIFT_START, until=NOW)

    assert hours == pytest.approx(SHIFT_HOURS - 2, abs=0.01)


async def test_a_gap_outside_the_window_does_not_count(session_factory, camera_id):
    async with session_factory() as session:
        session.add(
            CoverageGap(
                camera_id=camera_id,
                gap_start=SHIFT_START - timedelta(hours=10),
                gap_end=SHIFT_START - timedelta(hours=9),
                cause=GapCause.OFFLINE,
            )
        )
        await session.commit()
        hours = await observed_hours(session, camera_id, since=SHIFT_START, until=NOW)

    assert hours == pytest.approx(SHIFT_HOURS, abs=0.01)


# ── FR-M10-07: recorded, and nothing else happens ─────────────────────────────


async def test_a_shadow_alert_is_recorded(session_factory, camera_id):
    async with session_factory() as session:
        shadow_id = await record_alert(
            session,
            camera_id=camera_id,
            crime_class="Intrusion",
            source="ZONE_RULE",
            detected_at=NOW - timedelta(minutes=5),
            config_label="baseline",
        )
        row = await session.get(ShadowAlert, shadow_id)

    assert row is not None
    assert row.crime_class == "Intrusion"
    assert row.config_label == "baseline"


async def test_recording_a_shadow_alert_creates_no_incident(session_factory, camera_id):
    """**FR-M10-07's whole point**: *"without creating incidents or notifying
    anyone"*. A shadow run that raised incidents would notify a control room
    about footage nobody is watching."""
    from app.models.incident import Incident

    async with session_factory() as session:
        before = len((await session.execute(select(Incident.incident_id))).all())
        await record_alert(
            session,
            camera_id=camera_id,
            crime_class="Intrusion",
            source="ZONE_RULE",
            detected_at=NOW - timedelta(minutes=4),
        )
        after = len((await session.execute(select(Incident.incident_id))).all())

    assert after == before


async def test_a_measured_run_reports_the_rate(session_factory, camera_id, label):
    async with session_factory() as session:
        for minute in range(3):
            await record_alert(
                session,
                camera_id=camera_id,
                crime_class="Intrusion",
                source="ZONE_RULE",
                detected_at=NOW - timedelta(minutes=minute + 1),
                config_label=label,
            )
        report = await measure(session, since=SHIFT_START, until=NOW, config_label=label)

    assert report.total_alerts == 3
    assert not report.passes_sc9, "3 in one shift exceeds SC-9's 2"
    assert report.worst_camera.camera_id == camera_id


async def test_two_configurations_are_measured_separately(session_factory, camera_id, label):
    """**The reason `config_label` exists.** Two candidate configs over the same
    footage are only comparable if each alert says which one raised it."""
    async with session_factory() as session:
        for name, count in ((f"{label}-a", 3), (f"{label}-b", 1)):
            for minute in range(count):
                await record_alert(
                    session,
                    camera_id=camera_id,
                    crime_class="Intrusion",
                    source="ZONE_RULE",
                    detected_at=NOW - timedelta(minutes=minute + 10),
                    config_label=name,
                )
        baseline = await measure(session, since=SHIFT_START, until=NOW, config_label=f"{label}-a")
        candidate = await measure(session, since=SHIFT_START, until=NOW, config_label=f"{label}-b")

    assert baseline.total_alerts == 3
    assert candidate.total_alerts == 1
    assert candidate.passes_sc9 and not baseline.passes_sc9


def test_a_blind_camera_does_not_pass_by_having_no_rate():
    """**The hazard the fixture accidentally exposed.**

    A camera with no observed hours has no false-alarm rate, and `alerts / 0`
    guarded to `0.0` would make it the best-behaved on the estate. Unmeasurable
    must not read as compliant — it is a contradiction in the data (either the
    coverage gap is stale or the alert is) and the run cannot speak for that
    camera either way.
    """
    blind = CameraRate(camera_id=uuid.uuid4(), alerts=12, observed_hours=0.0)

    assert blind.per_shift == 0.0, "the guarded division still yields zero"
    assert not blind.measurable
    assert not blind.passes_sc9, "a blind camera must not pass a false-alarm test"

    report = ShadowReport(since=SHIFT_START, until=NOW, cameras=[blind])
    assert not report.passes_sc9
    assert report.unmeasurable == [blind]
    assert "cannot be measured" in report.summary()


def test_a_report_with_no_cameras_does_not_pass_vacuously():
    """Nothing measured is not evidence of a good rate. An empty dry-run week
    that reported SC-9 as met would be the worst possible outcome."""
    assert not ShadowReport(since=SHIFT_START, until=NOW, cameras=[]).passes_sc9


async def test_a_confidence_outside_zero_to_one_is_refused(session_factory, camera_id):
    """`ck_shadow_alerts_confidence`. A malformed score reaching the table would
    skew a measurement nobody would think to re-check."""
    from sqlalchemy.exc import IntegrityError

    async with session_factory() as session:
        with pytest.raises(IntegrityError):
            await record_alert(
                session,
                camera_id=camera_id,
                crime_class="Intrusion",
                source="ZONE_RULE",
                detected_at=NOW,
                confidence=1.7,
            )

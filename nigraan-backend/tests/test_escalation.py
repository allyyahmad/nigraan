"""Escalation timers — FR-M06-04, FR-M06-04a, FR-M06-04b, task 2.9.

*"A system whose premise is that humans miss things SHALL NOT rely solely on a
human noticing."*

The properties worth defending, in order:

1. **A sweep does not re-escalate.** It runs every 15 seconds against a
   60-second deadline, so an escalation with no marker fires four times a
   minute — four sirens, four notifications, for one incident nobody has looked
   at. `test_a_second_sweep_escalates_nothing` is the one that catches it.
2. **The 90-second clock starts at verification, not at creation.** FR-M06-04a
   applies again after a guard declines and hands the incident back, which
   `created_at` cannot express.
3. **Nobody available is a visible outcome, not an error.** FR-M06-04b exists
   precisely because "no guard could be assigned" must not be silent.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy import text as sqltext
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.incidents.escalation import (
    DISPATCH_TIMEOUT_ESCALATED,
    TIMEOUT_ESCALATED,
    find_unattended,
    find_undispatched,
    sweep_unattended,
    sweep_undispatched,
)
from app.models.incident import (
    CrimeClass,
    Incident,
    IncidentEvent,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
)
from app.models.user import DutyStatus, User, UserRole

# ── Unit: the thresholds are what the requirements say ────────────────────────


def test_the_deadlines_match_the_requirements():
    """60 s and 90 s are the documented defaults, not arbitrary numbers."""
    assert settings.ESCALATION_PENDING_SECONDS == 60
    assert settings.ESCALATION_VERIFIED_SECONDS == 90


def test_the_sweep_runs_finer_than_the_deadlines():
    """A sweep period at or above the deadline makes an incident up to a whole
    period late — a 60-second promise delivered in 120."""
    assert settings.ESCALATION_SWEEP_SECONDS < settings.ESCALATION_PENDING_SECONDS
    assert settings.ESCALATION_SWEEP_SECONDS < settings.ESCALATION_VERIFIED_SECONDS


def test_the_beat_schedule_registers_both_sweeps():
    """A timer nothing schedules is a requirement nothing implements.

    **Deliberately exhaustive.** Asserting the whole set means a task quietly
    dropped from `beat_schedule` fails here rather than being discovered when
    nobody is escalated for a week — and it costs one line whenever a new timer
    is genuinely added, which is a fair trade for a schedule this small.
    """
    from app.tasks.celery_app import celery_app

    tasks = {e["task"] for e in celery_app.conf.beat_schedule.values()}
    assert tasks == {
        "nigraan.escalate_unattended",
        "nigraan.escalate_undispatched",
        # FR-M05-04b, task 4.4b — deletes unblurred originals past 30 days.
        "nigraan.purge_expired_originals",
        # FR-M06-10, task 4.10 — sends what is owed and replays what a
        # partition left behind, within the 60 s the requirement allows.
        "nigraan.drain_notifications",
        # FR-M12-04, task 6.2 — the overnight briefing, generated once at the
        # shift boundary so every operator reads the same handover.
        "nigraan.generate_shift_briefing",
        # FR-M13-08, task 6.7 — the nightly dump, config export and evidence
        # mirror, scheduled after the retention purge so a backup never carries
        # off originals the purge has just destroyed.
        "nigraan.nightly_backup",
        # FR-M07-11 and NFR-PART-3, B12 — whether the internet link is up, for
        # the partition banner.
        "nigraan.check_uplink",
        # FR-M10-09, task 5.11 — the active-learning export, scheduled before
        # the backup so a training set is never a day behind the estate.
        "nigraan.build_active_learning_export",
    }


def test_the_duty_roster_has_landed():
    """**This test used to assert the opposite, and that was the point.**

    It read "the duty roster is still a stub", and said: *when this fails, the
    roster landed and `escalate_undispatched` should start assigning instead of
    flagging.* Task 4.8a landed it, this failed, and the sweep now assigns.

    A tripwire is only useful if somebody reverses it when it trips, so the
    assertion is inverted rather than deleted: a regression that put the stub
    back would otherwise pass silently, and every CRITICAL would quietly stop at
    `VERIFIED` again.
    """
    from app.incidents.duty import DUTY_ROSTER_AVAILABLE

    assert DUTY_ROSTER_AVAILABLE is True


# ── Live ──────────────────────────────────────────────────────────────────────

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {E2E_URL}")


class _RecordingEmitter:
    def __init__(self) -> None:
        self.escalated: list[uuid.UUID] = []
        self.changed: list[uuid.UUID] = []

    async def incident_escalated(self, incident):
        self.escalated.append(incident.incident_id)
        return ("role:OPERATOR", "role:SECURITY_COMMAND")

    async def incident_status_changed(self, incident):
        self.changed.append(incident.incident_id)
        return ()


@pytest.fixture
async def db():
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def camera_id(db):
    row = (await db.execute(sqltext("select camera_id from cameras limit 1"))).first()
    return row[0]


async def _make(
    db: AsyncSession,
    camera_id,
    status: IncidentStatus,
    *,
    age_seconds: int,
    priority: IncidentPriority = IncidentPriority.MEDIUM,
) -> Incident:
    """An incident planted at a chosen age, so no test has to wait out a clock.

    `created_at` and `updated_at` are written directly rather than slept for:
    a test that actually waited 90 seconds would be skipped by whoever ran the
    suite next, and a skipped timer test is no test.
    """
    now = datetime.now(timezone.utc)
    when = now - timedelta(seconds=age_seconds)
    incident = Incident(
        incident_id=uuid.uuid4(),
        camera_id=camera_id,
        source=IncidentSource.MODEL,
        crime_class=CrimeClass.FIGHTING,
        confidence=0.8,
        detection_time=when,
        priority=priority,
        status=status,
        created_at=when,
        updated_at=when,
    )
    db.add(incident)
    await db.commit()
    return incident


async def _sweep_that_acts(db: AsyncSession, camera_id, sweep, event_type: str, **kwargs):
    """Run `sweep` on an incident **this** sweep is the one to escalate.

    **The deployed worker is sweeping the same database every 15 seconds.** If
    it reaches a planted incident first it escalates it, and this process's
    sweep then correctly does nothing — the sweeps are idempotent, guarded by
    the event log. So an assertion that *our* emitter saw the escalation is a
    race, and it lost once in a 17-minute suite run: `unassignable` was true and
    the event existed, both written by the worker, while our emitter was empty.

    Retrying with a fresh incident is enough. Losing the race twice inside a few
    milliseconds does not happen, and if it did the test would fail honestly
    rather than flake. Planting an incident the deployed sweep cannot see is not
    possible — it selects on exactly the status and age that make one eligible.
    """
    for _ in range(3):
        incident = await _make(db, camera_id, **kwargs)
        if await _events(db, incident.incident_id, event_type):
            continue  # the worker got there first; try another
        emitter = _RecordingEmitter()
        await sweep(db, emitter=emitter)
        await db.refresh(incident)
        if incident.incident_id in emitter.escalated:
            return incident, emitter
    raise AssertionError(
        "the deployed worker escalated every planted incident before this sweep could; "
        "stop the `worker` service to run this test deterministically"
    )


async def _events(db: AsyncSession, incident_id, event_type: str) -> list[IncidentEvent]:
    result = await db.execute(
        select(IncidentEvent).where(
            IncidentEvent.incident_id == incident_id,
            IncidentEvent.event_type == event_type,
        )
    )
    return list(result.scalars().all())


@pytest.fixture
async def empty_roster(db):
    """Put every field guard off duty for the duration of one test.

    **Written because closing D33 turned a permanent fact into a state.** These
    tests are about what happens when nobody can be assigned; before task 4.8a
    that was always true, because `USER` had no duty column at all. Now it
    depends on who is on shift — so a test asserting it has to arrange it, or it
    is reading the estate rather than testing the code.

    Restores what it found, including positions, so a suite run does not send
    somebody home.
    """
    guards = (
        (await db.execute(select(User).where(User.role == UserRole.FIELD_GUARD))).scalars().all()
    )
    before = {
        g.user_id: (g.duty_status, g.last_lat, g.last_lng, g.last_position_at) for g in guards
    }
    for guard in guards:
        guard.duty_status = DutyStatus.OFF_DUTY
    await db.commit()
    try:
        yield
    finally:
        for guard in guards:
            (
                guard.duty_status,
                guard.last_lat,
                guard.last_lng,
                guard.last_position_at,
            ) = before[guard.user_id]
        await db.commit()


# ── FR-M06-04 — the 60-second deadline ────────────────────────────────────────


@live
async def test_an_unattended_incident_is_escalated(db, camera_id):
    incident = await _make(db, camera_id, IncidentStatus.PENDING_VERIFICATION, age_seconds=120)
    emitter = _RecordingEmitter()

    await sweep_unattended(db, emitter=emitter)

    assert await _events(db, incident.incident_id, TIMEOUT_ESCALATED)
    assert incident.incident_id in emitter.escalated


@live
async def test_a_fresh_incident_is_left_alone(db, camera_id):
    """Escalating at 5 seconds would train operators to ignore the siren."""
    incident = await _make(db, camera_id, IncidentStatus.PENDING_VERIFICATION, age_seconds=5)
    await sweep_unattended(db, emitter=_RecordingEmitter())
    assert not await _events(db, incident.incident_id, TIMEOUT_ESCALATED)


@live
async def test_a_second_sweep_escalates_nothing(db, camera_id):
    """**The idempotency test.** The sweep runs every 15 s against a 60 s
    deadline; without the event-log marker this fires four times a minute."""
    incident = await _make(db, camera_id, IncidentStatus.PENDING_VERIFICATION, age_seconds=120)

    await sweep_unattended(db, emitter=_RecordingEmitter())
    second = _RecordingEmitter()
    await sweep_unattended(db, emitter=second)

    assert len(await _events(db, incident.incident_id, TIMEOUT_ESCALATED)) == 1
    assert incident.incident_id not in second.escalated


@live
async def test_escalation_does_not_change_the_status(db, camera_id):
    """It still needs a human verdict. Moving it would report one was given."""
    incident = await _make(db, camera_id, IncidentStatus.PENDING_VERIFICATION, age_seconds=120)
    await sweep_unattended(db, emitter=_RecordingEmitter())
    await db.refresh(incident)
    assert incident.status is IncidentStatus.PENDING_VERIFICATION


@live
async def test_an_escalation_names_no_human_actor(db, camera_id):
    """Nobody did this. Attributing it to whoever is on shift is a lie in an
    append-only record."""
    incident = await _make(db, camera_id, IncidentStatus.PENDING_VERIFICATION, age_seconds=120)
    await sweep_unattended(db, emitter=_RecordingEmitter())

    event = (await _events(db, incident.incident_id, TIMEOUT_ESCALATED))[0]
    assert event.actor_id is None
    assert event.actor_role == "SYSTEM"


@live
async def test_a_verified_incident_is_not_caught_by_the_unattended_sweep(db, camera_id):
    """The two deadlines are for two different holes, and must not overlap."""
    incident = await _make(db, camera_id, IncidentStatus.VERIFIED, age_seconds=600)
    due = await find_unattended(db)
    assert incident.incident_id not in {i.incident_id for i in due}


# ── FR-M06-04a / FR-M06-04b — the 90-second deadline ──────────────────────────


@live
async def test_an_undispatched_incident_is_flagged_unassignable(db, camera_id, empty_roster):
    """Nobody on shift, so auto-assignment finds nobody — FR-M06-04b, not an
    error. It must be visible rather than silent.

    **The `empty_roster` fixture is what makes this a test rather than a
    reading.** It was written when D33 meant *no roster could exist*, so
    "nobody is assignable" was a permanent fact; since task 4.8a it is a state
    the estate moves in and out of, and left to chance this passed or failed
    depending on who happened to be on shift when the suite ran.
    """
    incident, emitter = await _sweep_that_acts(
        db,
        camera_id,
        sweep_undispatched,
        DISPATCH_TIMEOUT_ESCALATED,
        status=IncidentStatus.VERIFIED,
        age_seconds=300,
    )

    assert incident.unassignable is True
    assert await _events(db, incident.incident_id, DISPATCH_TIMEOUT_ESCALATED)
    assert incident.incident_id in emitter.escalated


@live
async def test_an_unassignable_incident_keeps_its_status(db, camera_id, empty_roster):
    """`UNASSIGNABLE` is a flag, not a lifecycle state — SRS §6 has eight
    statuses and this is not one of them. It stays VERIFIED, waiting."""
    incident = await _make(db, camera_id, IncidentStatus.VERIFIED, age_seconds=300)
    await sweep_undispatched(db, emitter=_RecordingEmitter())
    await db.refresh(incident)
    assert incident.status is IncidentStatus.VERIFIED


@live
async def test_the_dispatch_sweep_is_also_idempotent(db, camera_id):
    incident = await _make(db, camera_id, IncidentStatus.VERIFIED, age_seconds=300)
    await sweep_undispatched(db, emitter=_RecordingEmitter())
    await sweep_undispatched(db, emitter=_RecordingEmitter())
    assert len(await _events(db, incident.incident_id, DISPATCH_TIMEOUT_ESCALATED)) == 1


@live
async def test_a_recently_verified_incident_is_left_alone(db, camera_id):
    incident = await _make(db, camera_id, IncidentStatus.VERIFIED, age_seconds=10)
    due = await find_undispatched(db)
    assert incident.incident_id not in {i.incident_id for i in due}


@live
async def test_the_dispatch_clock_starts_at_verification_not_creation(db, camera_id):
    """FR-M06-04a's re-entrancy, and why the query keys on `updated_at`.

    An incident created two hours ago and verified five seconds ago has **not**
    been sitting undispatched. Keying on `created_at` would escalate it
    instantly — and would do so again every time a guard declined and handed it
    back, which is the case the requirement calls out by name.
    """
    incident = await _make(db, camera_id, IncidentStatus.VERIFIED, age_seconds=7200)
    incident.updated_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    await db.commit()

    due = await find_undispatched(db)
    assert incident.incident_id not in {i.incident_id for i in due}


@live
async def test_an_escalated_incident_notifies_admin_when_unassignable(db, camera_id, empty_roster):
    """FR-M06-04b: nobody is coming, and that has to be somebody's problem."""
    from app.incidents.socketio_emitter import ADMIN_ROOM, RealtimeEmitter

    incident = await _make(db, camera_id, IncidentStatus.VERIFIED, age_seconds=300)
    await sweep_undispatched(db, emitter=None)
    await db.refresh(incident)

    class _Capture:
        def __init__(self):
            self.rooms = []

        async def emit(self, event, body, room, namespace):
            self.rooms.append(room)

    capture = _Capture()
    rooms = await RealtimeEmitter(manager=capture).incident_escalated(incident)
    assert ADMIN_ROOM in rooms


@live
async def test_a_routine_escalation_does_not_notify_admin(db, camera_id):
    """ADMIN is for "nobody is coming", not for every missed deadline."""
    from app.incidents.socketio_emitter import ADMIN_ROOM, RealtimeEmitter

    incident = await _make(db, camera_id, IncidentStatus.PENDING_VERIFICATION, age_seconds=120)
    await sweep_unattended(db, emitter=None)
    await db.refresh(incident)

    class _Capture:
        async def emit(self, event, body, room, namespace):
            pass

    rooms = await RealtimeEmitter(manager=_Capture()).incident_escalated(incident)
    assert ADMIN_ROOM not in rooms
    assert set(rooms) == {"role:OPERATOR", "role:SECURITY_COMMAND"}


@live
async def test_an_auto_assigned_guard_is_told(db, camera_id):
    """FR-M06-04a's assignment reaches the guard: a dispatch notification is
    queued for them and their room hears the status change. For three phases
    the sweep told only the control room (found in F4)."""
    import redis.asyncio as aioredis

    from app.models.notification import Notification

    incident = await _make(db, camera_id, IncidentStatus.VERIFIED, age_seconds=300)
    emitter = _RecordingEmitter()
    redis = aioredis.from_url(settings.REDIS_URL)
    try:
        await sweep_undispatched(db, emitter=emitter, redis=redis)
    finally:
        await redis.aclose()
    await db.refresh(incident)
    if incident.status is not IncidentStatus.DISPATCHED:
        pytest.skip("no guard on duty to assign")
    assert incident.incident_id in emitter.changed
    rows = (
        (
            await db.execute(
                select(Notification).where(
                    Notification.incident_id == incident.incident_id,
                    Notification.recipient == str(incident.guard_id),
                )
            )
        )
        .scalars()
        .all()
    )
    assert any((r.payload or {}).get("trigger") == "DISPATCHED" for r in rows)

"""The Triage Agent — FR-M06-01, FR-M06-02, FR-M06-02a, BDR-004, NFR-REL-7.

Three properties, in descending order of how expensive they are to get wrong:

1. **One detection produces one incident**, even when the consumer is handed the
   same entry twice. A consumer group is at-least-once; the duplicate has to be
   stopped by the database, and `test_a_redelivered_entry_creates_no_second_incident`
   is what proves it is.
2. **Priority decides routing, not just sort order** (BDR-008). LOW in
   particular must reach nobody — "silent log, no surface" — while still being
   written down.
3. **A malformed entry cannot wedge the queue.** Every path acknowledges, or one
   bad message stops every later detection.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
import redis.asyncio as aioredis
import socketio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.incidents.priority import (
    assign_priority,
    base_priority,
    raise_one_level,
    rooms_for,
)
from app.incidents.triage_consumer import GROUP, STREAM, TriageConsumer, incident_id_for
from app.models.incident import CrimeClass, IncidentPriority, IncidentSource
from app.pipeline.events import SCHEMA_VERSION, DetectionEvent, publish
from tests import signin

NOW = datetime(2026, 9, 5, 12, 0, tzinfo=timezone.utc)


def _fake_message_id() -> str:
    """A stream id that is well-formed but was never added to the stream.

    `XACK` validates the shape of the id, so `f"test-{uuid4()}"` is rejected
    outright — and since the incident id is derived from this, it must also be
    unique across runs, or the second run of a test hits its own idempotency
    path and asserts against a row the first run wrote.
    """
    return f"{random.randint(10**12, 10**13)}-{next(_SEQ)}"  # noqa: S311 — a test id, not key material


_SEQ = itertools.count(1)


def _event(**kw) -> DetectionEvent:
    base = {
        "camera_id": uuid.uuid4(),
        "source": IncidentSource.MODEL,
        "crime_class": CrimeClass.FIGHTING,
        "confidence": 0.95,
        "detection_time": NOW,
    }
    return DetectionEvent(**{**base, **kw})


# ── Unit: the priority table (FR-M06-02) ──────────────────────────────────────


@pytest.mark.parametrize(
    "confidence,expected",
    [
        (1.00, IncidentPriority.HIGH),
        (0.85, IncidentPriority.HIGH),  # boundary: >= 85 is HIGH (D66)
        (0.8499, IncidentPriority.MEDIUM),
        (0.65, IncidentPriority.MEDIUM),  # boundary: >= 65 is MEDIUM (D66)
        (0.6499, IncidentPriority.LOW),
        (0.00, IncidentPriority.LOW),
    ],
)
def test_confidence_thresholds(confidence, expected):
    """The exact boundaries, because "65-84%" is where off-by-one lives."""
    assert base_priority(_event(confidence=confidence)) is expected


@pytest.mark.parametrize(
    "start,expected",
    [
        (IncidentPriority.LOW, IncidentPriority.MEDIUM),
        (IncidentPriority.MEDIUM, IncidentPriority.HIGH),
        (IncidentPriority.HIGH, IncidentPriority.CRITICAL),
        (IncidentPriority.CRITICAL, IncidentPriority.CRITICAL),
    ],
)
def test_a_weapon_signal_raises_one_level_and_saturates(start, expected):
    """BDR-007. It bumps by one; it never wraps around from CRITICAL."""
    assert raise_one_level(start) is expected


def test_a_weapon_on_a_high_detection_yields_critical():
    """FR-M06-02's worked case, and BDR-008's definition of unambiguous."""
    assert assign_priority(_event(confidence=0.95, weapon_signal=True)) is IncidentPriority.CRITICAL


def test_a_weapon_alone_does_not_manufacture_a_critical():
    """BDR-007: a weapon signal never raises an alert *alone*.

    On a low-confidence detection it produces MEDIUM — worth a look — not a
    guard dispatched to a CRITICAL that nothing corroborates.
    """
    assert assign_priority(_event(confidence=0.10, weapon_signal=True)) is IncidentPriority.MEDIUM


def test_a_panic_press_is_critical_regardless_of_confidence():
    """A person asking for help has no confidence score to threshold."""
    event = _event(source=IncidentSource.PANIC, confidence=0.0)
    assert assign_priority(event) is IncidentPriority.CRITICAL


def test_a_zone_event_defaults_to_high():
    """FR-M06-02. Intrusion is a deterministic rule, not a scored guess."""
    event = _event(
        source=IncidentSource.ZONE_RULE, crime_class=CrimeClass.INTRUSION, confidence=0.0
    )
    assert assign_priority(event) is IncidentPriority.HIGH


def test_an_unclassified_anomaly_is_routed_at_medium():
    """FR-M03-17, with no reason recorded: MEDIUM, as the SRS says. High
    confidence must not promote it — the confidence is the *anomaly* score,
    and there is no class behind it."""
    event = _event(crime_class=CrimeClass.UNCLASSIFIED, confidence=0.99)
    assert assign_priority(event) is IncidentPriority.MEDIUM


def test_an_unsure_model_is_logged_not_shown():
    """D66: Tier-2 looked and named nothing; on the test clips that was mostly
    normal footage. Logged at LOW — no room, no alert."""
    event = _event(
        crime_class=CrimeClass.UNCLASSIFIED,
        confidence=1.0,
        modality="tier1:onnx+tier2:videomae:label=Robbery:unavailable=uncertain",
    )
    assert assign_priority(event) is IncidentPriority.LOW
    assert rooms_for(assign_priority(event)) == ()


@pytest.mark.parametrize("reason", ["timeout", "busy", "clip-not-full", "error", "no-model"])
def test_a_classifier_that_could_not_look_is_shown(reason):
    """FR-M03-17: Tier-1 saw something and nothing has said it was harmless.
    Logged at LOW (D66), every one of these vanished whenever the CPU was
    loaded, which on this laptop was every check."""
    event = _event(
        crime_class=CrimeClass.UNCLASSIFIED,
        confidence=1.0,
        modality=f"tier1:onnx+tier2:videomae:unavailable={reason}",
    )
    assert assign_priority(event) is IncidentPriority.MEDIUM
    assert rooms_for(assign_priority(event)) == ("role:OPERATOR",)


def test_what_surfaces_is_one_rule_for_both_modules():
    from app.incidents.priority import surfaces

    assert surfaces(CrimeClass.FIGHTING, 0.65, None)
    assert not surfaces(CrimeClass.ROBBERY, 0.64, None)
    assert surfaces(CrimeClass.UNCLASSIFIED, 1.0, "timeout")
    assert not surfaces(CrimeClass.UNCLASSIFIED, 1.0, "uncertain")
    assert not surfaces(CrimeClass.UNCLASSIFIED, 1.0, "normal")


# ── Unit: routing (FR-M06-02a) ────────────────────────────────────────────────


def test_critical_and_high_reach_both_queues():
    for p in (IncidentPriority.CRITICAL, IncidentPriority.HIGH):
        assert set(rooms_for(p)) == {"role:OPERATOR", "role:SECURITY_COMMAND"}


def test_medium_is_operator_only():
    assert rooms_for(IncidentPriority.MEDIUM) == ("role:OPERATOR",)


def test_low_surfaces_to_nobody():
    """FR-M06-02a: "silent log, no surface". The empty tuple is the requirement."""
    assert rooms_for(IncidentPriority.LOW) == ()


def test_no_priority_reaches_a_guard_room():
    """Guards are addressed individually, never by broadcast (FR-M01-08)."""
    for p in IncidentPriority:
        assert not any(r.startswith("guard:") for r in rooms_for(p))


# ── Unit: idempotency key ─────────────────────────────────────────────────────


def test_the_incident_id_is_a_function_of_the_message_id():
    """The whole exactly-once design rests on this being stable."""
    assert incident_id_for("1725540000000-0") == incident_id_for("1725540000000-0")


def test_different_entries_get_different_incidents():
    ids = {incident_id_for(f"1725540000000-{n}") for n in range(500)}
    assert len(ids) == 500


# ── Unit: the wire format ─────────────────────────────────────────────────────


def test_an_event_survives_the_round_trip():
    original = _event(
        event_onset_time=NOW - timedelta(seconds=6),
        weapon_signal=True,
        zone_id=uuid.uuid4(),
        bbox=(10, 20, 30, 40),
        modality="rgb",
        correlation_id="corr-1",
        contributing_sources=["MODEL", "ZONE_RULE"],
    )
    assert DetectionEvent.from_fields(original.to_fields()) == original


def test_a_minimal_event_survives_the_round_trip():
    original = _event()
    assert DetectionEvent.from_fields(original.to_fields()) == original


def test_an_unknown_schema_version_is_refused():
    """A half-understood detection is worse than a missing one."""
    fields = _event().to_fields()
    fields["v"] = str(SCHEMA_VERSION + 1)
    with pytest.raises(ValueError):
        DetectionEvent.from_fields(fields)


def test_a_naive_timestamp_is_read_as_utc():
    """Reading it as local time shifts every evidence window by five hours."""
    fields = _event().to_fields()
    body = json.loads(fields["payload"])
    body["detection_time"] = "2026-09-05T12:00:00"  # no offset
    fields["payload"] = json.dumps(body)
    assert DetectionEvent.from_fields(fields).detection_time == NOW


# ── Live ──────────────────────────────────────────────────────────────────────

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
SOCKET_URL = E2E_URL.replace("/api/v1", "")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(f"{SOCKET_URL}/health", timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {SOCKET_URL}")


def _token(who: str = "operator") -> str:
    return signin.token(who)


def _a_camera_id() -> uuid.UUID:
    token = _token("admin")
    r = httpx.get(f"{E2E_URL}/cameras", headers={"Authorization": f"Bearer {token}"}, timeout=10.0)
    r.raise_for_status()
    body = r.json()
    rows = body["items"] if isinstance(body, dict) else body
    return uuid.UUID(rows[0]["camera_id"])


def _incident(incident_id: uuid.UUID) -> dict | None:
    r = httpx.get(
        f"{E2E_URL}/incidents/{incident_id}",
        headers={"Authorization": f"Bearer {_token()}"},
        timeout=10.0,
    )
    return r.json() if r.status_code == 200 else None


class _RecordingEmitter:
    """Captures routing without touching Redis, so assertions are exact."""

    def __init__(self) -> None:
        self.calls: list[tuple[uuid.UUID, tuple[str, ...]]] = []

    async def incident_created(self, incident):
        rooms = rooms_for(incident.priority)
        self.calls.append((incident.incident_id, rooms))
        return rooms


@pytest.fixture
async def redis():
    client = aioredis.from_url(settings.REDIS_URL)
    yield client
    await client.aclose()


@pytest.fixture
async def session_factory():
    """A sessionmaker bound to an engine created on *this* test's event loop.

    asyncpg connections belong to the loop that opened them, and pytest-asyncio
    gives each test a fresh loop. Sharing `app.db.session.SessionLocal` across
    tests hands the second one a connection whose loop has closed, which
    surfaces as `InterfaceError: another operation is in progress` — a message
    that describes the symptom and hides the cause. `NullPool` so nothing is
    retained past the test that made it.
    """
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool, echo=False)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def consumer(redis, session_factory):
    """A consumer driven directly, so tests never race the running container.

    `handle()` is called with a fabricated message id that was never added to
    the stream, so the deployed consumer has nothing to compete for.
    """
    c = TriageConsumer(
        redis,
        emitter=_RecordingEmitter(),
        consumer_name="pytest",
        session_factory=session_factory,
    )
    await c.ensure_group()
    return c


def _fields(**kw) -> dict:
    return _event(camera_id=_a_camera_id(), **kw).to_fields()


@live
async def test_a_detection_becomes_an_incident(consumer):
    """FR-M06-02, the happy path."""
    mid = _fake_message_id()
    await consumer.handle(mid, _fields(confidence=0.95))

    row = _incident(incident_id_for(mid))
    assert row is not None, "no incident was created"
    assert row["priority"] == "HIGH"
    assert row["status"] == "PENDING_VERIFICATION"
    assert row["source"] == "MODEL"


@live
async def test_a_redelivered_entry_creates_no_second_incident(consumer):
    """NFR-REL-7 and the exactly-once claim.

    This is the crash-after-commit-before-ack path: the group redelivers, and
    the primary key derived from the message id is what refuses the duplicate.
    Without it the operator sees the same event twice on every consumer restart.
    """
    mid = _fake_message_id()
    fields = _fields(confidence=0.95)

    await consumer.handle(mid, fields)
    await consumer.handle(mid, fields)  # the redelivery
    await consumer.handle(mid, fields)  # and again, for good measure

    assert _incident(incident_id_for(mid)) is not None

    # **Announced exactly once.** This is the assertion with teeth: asserting
    # only that one row exists is near-vacuous against a primary key. A
    # redelivery that re-emitted would put the same alert on the operator's
    # screen twice, which is the failure an operator would actually notice.
    assert len(consumer._emitter.calls) == 1, (
        f"a redelivery announced the incident again ({len(consumer._emitter.calls)} emits)"
    )
    assert consumer._emitter.calls[0][0] == incident_id_for(mid)


@live
async def test_two_different_detections_create_two_incidents(consumer):
    """The counterpart to the redelivery test: dedup must not be over-broad.

    Without this, an implementation that simply never created a second incident
    would pass the idempotency test perfectly.
    """
    a, b = _fake_message_id(), _fake_message_id()
    fields = _fields(confidence=0.95)
    await consumer.handle(a, fields)
    await consumer.handle(b, fields)

    assert _incident(incident_id_for(a)) is not None
    assert _incident(incident_id_for(b)) is not None
    assert incident_id_for(a) != incident_id_for(b)
    assert len(consumer._emitter.calls) == 2


@live
async def test_a_critical_detection_is_created_already_verified(consumer):
    """BDR-008 / FR-M06-02a. Human review moves after dispatch, not before."""
    mid = _fake_message_id()
    await consumer.handle(mid, _fields(confidence=0.97, weapon_signal=True))

    row = _incident(incident_id_for(mid))
    assert row["priority"] == "CRITICAL"
    # `VERIFIED` or `DISPATCHED` — see `test_a_critical_incident_enters_at_verified`.
    # Task 4.8a made FR-M06-02a's immediate dispatch real, so the terminal status
    # depends on the roster; what does not depend on it is that nobody was asked.
    assert row["status"] in ("VERIFIED", "DISPATCHED")
    assert row["auto_verified"] is True


@live
async def test_a_critical_detection_tells_the_guard_and_the_alerting_roles(consumer):
    """3.92: a CRITICAL is verified and dispatched inside `create_incident`,
    with no human transition to notify anyone, and 116 camera incidents on the
    running stack had been auto-dispatched with not one notification queued:
    no push to the guard, no delivery record, no alert email. Now the rooms and
    the alert email are told it was verified, and the assigned guard that it
    is theirs, on every dispatch channel."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    mid = _fake_message_id()
    await consumer.handle(mid, _fields(confidence=0.97, weapon_signal=True))
    incident_id = incident_id_for(mid)
    row = _incident(incident_id)
    assert row["auto_verified"] is True

    engine = create_async_engine(
        settings.OWNER_DATABASE_URL or settings.DATABASE_URL, poolclass=NullPool
    )
    try:
        async with engine.begin() as conn:
            queued = (
                await conn.execute(
                    text(
                        "SELECT channel, recipient, idempotency_key FROM notifications "
                        "WHERE incident_id = :i"
                    ),
                    {"i": incident_id},
                )
            ).all()
            await conn.execute(
                text("DELETE FROM notifications WHERE incident_id = :i"), {"i": incident_id}
            )
    finally:
        await engine.dispose()

    verified = {(c, r) for c, r, key in queued if key.endswith(":VERIFIED")}
    assert ("LAN_SOCKET", "role:OPERATOR") in verified or any(
        c == "LAN_SOCKET" for c, _ in verified
    ), queued
    if settings.SMTP_HOST:
        assert any(c == "EMAIL" for c, _ in verified), "the alert email was not queued"
    if row["status"] == "DISPATCHED":
        dispatched = {(c, r) for c, r, key in queued if key.endswith(":DISPATCHED")}
        assert ("LAN_SOCKET", row["guard_id"]) in dispatched, queued
        assert ("FCM", row["guard_id"]) in dispatched, "no push to the assigned guard"


@live
async def test_a_low_incident_is_written_but_announced_to_nobody(consumer):
    """FR-M06-02a: "silent log, no surface".

    Both halves matter. It must exist — analytics and the active-learning
    export read it — and it must interrupt no one.
    """
    mid = _fake_message_id()
    await consumer.handle(mid, _fields(confidence=0.20))

    row = _incident(incident_id_for(mid))
    assert row is not None, "a LOW incident must still be recorded"
    assert row["priority"] == "LOW"
    assert consumer._emitter.calls[-1][1] == (), "a LOW incident was surfaced"


@live
async def test_a_high_incident_reaches_both_queues(consumer):
    mid = _fake_message_id()
    await consumer.handle(mid, _fields(confidence=0.95))
    assert set(consumer._emitter.calls[-1][1]) == {"role:OPERATOR", "role:SECURITY_COMMAND"}


@live
async def test_a_malformed_entry_is_acknowledged_and_does_not_wedge_the_queue(consumer, redis):
    """One bad message must not stop every later detection.

    Published for real so the acknowledgement is observable in the group's
    pending count, which is the thing that would grow without end.
    """
    bad = await redis.xadd(STREAM, {"v": "1", "payload": "{not json"})
    bad_id = bad.decode() if isinstance(bad, bytes) else bad

    try:
        # Claim it into this consumer's name, then handle it.
        await redis.xreadgroup(GROUP, "pytest", {STREAM: ">"}, count=100, block=10)
        await consumer.handle(bad_id, {"v": "1", "payload": "{not json"})

        pending = await redis.xpending(STREAM, GROUP)
        ids = [p["message_id"] for p in await redis.xpending_range(STREAM, GROUP, "-", "+", 100)]
        ids = [i.decode() if isinstance(i, bytes) else i for i in ids]
        assert bad_id not in ids, f"the malformed entry stayed pending ({pending})"
    finally:
        # **Off the shared stream afterwards.** Left there, it failed every
        # later reader that decodes recent entries (`test_learned_path.py`).
        await redis.xdel(STREAM, bad_id)


@live
async def test_an_event_for_an_unknown_camera_is_acknowledged(consumer):
    """A foreign key that can never resolve must not be retried forever."""
    mid = _fake_message_id()
    fields = _event(camera_id=uuid.uuid4(), confidence=0.95).to_fields()
    await consumer.handle(mid, fields)  # must not raise
    assert _incident(incident_id_for(mid)) is None


# ── End to end, through the deployed consumer ─────────────────────────────────


@live
async def test_a_published_detection_reaches_an_operator_socket(redis):
    """The Phase 2 exit criterion, end to end.

    Publish to the stream and touch nothing else: the *deployed* triage
    container must pick it up, create the incident, and the operator's socket
    must light up. This is the one test that exercises the whole spine —
    stream, consumer group, separate process, Redis-backed emit, role-gated
    room — and it is the one that would catch any of them being wrong.
    """
    client = socketio.AsyncClient(reconnection=False)
    received: list[dict] = []
    client.on("incident:created", lambda data: received.append(data))
    await client.connect(
        SOCKET_URL, auth={"token": _token()}, socketio_path="/socket.io", wait_timeout=10
    )

    try:
        correlation = f"e2e-{uuid.uuid4()}"
        await publish(
            redis,
            _event(camera_id=_a_camera_id(), confidence=0.95, correlation_id=correlation),
        )

        mine = None
        for _ in range(100):  # up to 10 s
            mine = next((r for r in received if r.get("correlation_id") == correlation), None)
            if mine:
                break
            await asyncio.sleep(0.1)

        assert mine, "the deployed consumer never announced the detection"
        assert mine["priority"] == "HIGH"
        assert mine["status"] == "PENDING_VERIFICATION"
        assert _incident(uuid.UUID(mine["incident_id"])) is not None
    finally:
        await client.disconnect()


class _RedisThatLostItsGroup:
    """Redis flushed while the consumer runs: its first read finds no group."""

    def __init__(self):
        self.groups_created = 0
        self.reads = 0
        self.consumer = None

    async def xgroup_create(self, *args, **kwargs):
        self.groups_created += 1

    async def xautoclaim(self, *args, **kwargs):
        self.reads += 1
        if self.reads == 1:
            raise aioredis.ResponseError(
                "NOGROUP No such key 'detection' or consumer group 'triage'"
            )
        return ["0-0", []]

    async def xreadgroup(self, *args, **kwargs):
        self.consumer.stop()  # one clean read is the proof; end the loop
        return []


async def test_a_lost_consumer_group_is_recreated_not_retried_forever():
    """With the group gone, every read fails the same way. The demo logged it
    510 times while the pipeline published and no incident was created."""
    redis = _RedisThatLostItsGroup()
    consumer = TriageConsumer(redis, emitter=_RecordingEmitter(), consumer_name="pytest")
    redis.consumer = consumer

    await asyncio.wait_for(consumer.run(), timeout=5)

    assert redis.groups_created == 2  # at start-up, and again when it was lost
    assert redis.reads == 2

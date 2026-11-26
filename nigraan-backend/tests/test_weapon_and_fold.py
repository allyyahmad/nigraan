"""The weapon branch and the fold — FR-M03-09/10/11/18, tasks 5.9a and D60.

Three layers, each tested where its properties live:

- **The decode, the carrier, the guard-zone filter** — pure, no stack.
- **The branch and the publishers** — against the real Redis, because their
  behaviour *is* Redis's: claims that expire, holds that are refreshed.
- **The fold** — against the real Postgres and Redis, driving the real
  `TriageConsumer`, because "one occurrence, one row" is a fact about rows.

Each stack test gets its own camera, so seeded incidents and other tests'
incidents can never fall inside its correlation window.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from test_zone_rules import SQUARE, box_at, zone
from test_zone_rules import at as zone_time

from app.core.config import settings
from app.models.incident import CrimeClass, IncidentPriority, IncidentSource, IncidentStatus
from app.pipeline import correlation
from app.pipeline.events import DetectionEvent, WeaponSignal, entry_kind
from app.pipeline.gatekeeper.bouncer2_person import PersonDetection
from app.pipeline.gatekeeper.cascade import CascadeResult
from app.pipeline.weapon.branch import WeaponBranch, carrier_of
from app.pipeline.weapon.detector import COCO_KNIFE, WeaponDetection, decode_weapons
from app.pipeline.zones.rule_engine import BoundingBox, ZoneRuleEngine

NOW = datetime.now(timezone.utc)


def person(x1=0.1, y1=0.1, x2=0.4, y2=0.9, conf=0.8):
    return PersonDetection(box=BoundingBox(x1, y1, x2, y2), confidence=conf)


def knife(x1=0.2, y1=0.4, x2=0.25, y2=0.5, conf=0.7):
    return WeaponDetection(box=BoundingBox(x1, y1, x2, y2), confidence=conf, label="knife")


# ── the decode ────────────────────────────────────────────────────────────────


def _yolo(anchors: list[tuple[float, float, float, float, dict[int, float]]]) -> np.ndarray:
    """A raw `(1, 84, N)` YOLOv8 output from (cx, cy, w, h, {class: score})."""
    out = np.zeros((84, len(anchors)), np.float32)
    for i, (cx, cy, w, h, scores) in enumerate(anchors):
        out[:4, i] = (cx, cy, w, h)
        for c, s in scores.items():
            out[4 + c, i] = s
    return out[None]


def test_without_a_weapon_model_the_coco_fallback_stays_off(monkeypatch, tmp_path):
    """No fine-tuned weapon model means no weapon signal, unless an operator of
    the system opts in: COCO's `knife` raises false weapons, and a false weapon
    can turn a HIGH into an auto-dispatched CRITICAL."""
    from app.pipeline.weapon.detector import build_weapon_detector

    monkeypatch.setattr(settings, "WEAPON_MODEL_PATH", str(tmp_path / "absent.onnx"))
    monkeypatch.setattr(settings, "WEAPON_COCO_FALLBACK", False)
    assert build_weapon_detector().impl_name == "none"


def test_a_knife_is_decoded_in_normalised_coordinates():
    raw = _yolo([(160, 160, 32, 64, {COCO_KNIFE: 0.8, 0: 0.1})] + [(0, 0, 1, 1, {})] * 299)
    found = decode_weapons(raw, (320, 320), {COCO_KNIFE: "knife"}, 0.35)
    assert len(found) == 1
    assert found[0].label == "knife"
    assert found[0].box.x1 == pytest.approx(0.45) and found[0].box.y2 == pytest.approx(0.6)


def test_a_knife_score_behind_person_is_not_a_knife():
    """The weapon class must be the anchor's strongest — or every hand holding
    anything is a weapon on every frame."""
    raw = _yolo([(160, 160, 32, 64, {COCO_KNIFE: 0.6, 0: 0.9})] + [(0, 0, 1, 1, {})] * 299)
    assert decode_weapons(raw, (320, 320), {COCO_KNIFE: "knife"}, 0.35) == []


def test_overlapping_anchors_are_one_knife():
    near = [(160 + d, 160, 32, 64, {COCO_KNIFE: 0.8 - d / 100}) for d in range(5)]
    raw = _yolo(near + [(0, 0, 1, 1, {})] * 295)
    assert len(decode_weapons(raw, (320, 320), {COCO_KNIFE: "knife"}, 0.35)) == 1


# ── the carrier ───────────────────────────────────────────────────────────────


def test_the_carrier_is_the_person_holding_it():
    near, far = person(0.1, 0.1, 0.4, 0.9), person(0.6, 0.1, 0.9, 0.9)
    assert carrier_of(knife(), [far, near]) is near


def test_the_tightest_containing_box_wins():
    """A knife in front of a distant person is inside both boxes."""
    big, small = person(0.0, 0.0, 1.0, 1.0), person(0.15, 0.3, 0.3, 0.6)
    assert carrier_of(knife(), [big, small]) is small


def test_with_no_containing_box_the_nearest_is_the_carrier():
    a, b = person(0.5, 0.1, 0.6, 0.9), person(0.9, 0.1, 1.0, 0.9)
    assert carrier_of(knife(0.4, 0.4, 0.45, 0.5), [b, a]) is a


# ── guard zones: exempt from Intrusion, the basis of suppression ─────────────


def test_a_guard_zone_never_raises_an_intrusion():
    """WORKFLOW B2 step 6: a guard standing in the guard post is not an intruder."""
    engine = ZoneRuleEngine([zone(SQUARE, guard=True)])
    assert engine.evaluate(box_at(0.5, 0.5), guard_zones=False) is None
    assert engine.evaluate(box_at(0.5, 0.5), guard_zones=True) is not None


def test_a_guard_zone_cannot_hide_a_restricted_one():
    """The best match wins, so a guard zone overlapping a restricted zone used
    to be able to mask it. Filtering before ranking prevents that."""
    guard = zone(SQUARE, guard=True, priority=IncidentPriority.CRITICAL, name="booth")
    restricted = zone(SQUARE, priority=IncidentPriority.MEDIUM, name="yard")
    match = ZoneRuleEngine([guard, restricted]).evaluate(box_at(0.5, 0.5), guard_zones=False)
    assert match is not None and match.zone_name == "yard"


# ── the wire ──────────────────────────────────────────────────────────────────


def test_a_weapon_signal_round_trips_and_is_not_a_detection():
    signal = WeaponSignal(uuid.uuid4(), "knife", 0.77, NOW, bbox=(0.1, 0.2, 0.3, 0.4))
    fields = signal.to_fields()
    assert entry_kind(fields) == WeaponSignal.KIND
    assert WeaponSignal.from_fields(fields) == signal
    with pytest.raises(ValueError):
        DetectionEvent.from_fields(fields)


def test_corroborates_round_trips_and_defaults_off():
    event = DetectionEvent(
        camera_id=uuid.uuid4(),
        source=IncidentSource.MODEL,
        crime_class=CrimeClass.FIGHTING,
        confidence=0.9,
        detection_time=NOW,
        corroborates=True,
    )
    assert DetectionEvent.from_fields(event.to_fields()).corroborates
    body = json.loads(event.to_fields()["payload"])
    del body["corroborates"]  # an entry written before 5.9a
    old = {"v": "1", "payload": json.dumps(body)}
    assert DetectionEvent.from_fields(old).corroborates is False


@pytest.mark.parametrize(
    "a, b, expected",
    [
        ((0, 0, 0.5, 0.5), (0.4, 0.4, 1, 1), True),
        ((0, 0, 0.3, 0.3), (0.6, 0.6, 1, 1), False),
        (None, (0, 0, 1, 1), True),  # unknown counts as the same occurrence
    ],
)
def test_overlap(a, b, expected):
    assert correlation.overlaps(a, b) is expected


# ── against Redis ─────────────────────────────────────────────────────────────


@pytest.fixture
async def redis(requires_stack):
    import redis.asyncio as aioredis

    client = aioredis.from_url(settings.REDIS_URL)
    try:
        yield client
    finally:
        await client.aclose()


class ScriptedWeapons:
    """Returns the next scripted list of weapons on each call."""

    impl_name = "test"

    def __init__(self, script):
        self.script = list(script)
        self.calls = 0

    def detect(self, image):
        self.calls += 1
        return self.script.pop(0) if self.script else []


def _with_people(n=1):
    return CascadeResult(stopped_at=None, people=[person()] * n)


async def _signals_for(redis, camera_id):
    out = []
    for _, fields in await redis.xrevrange("detection", count=300):
        if entry_kind(fields) == WeaponSignal.KIND:
            signal = WeaponSignal.from_fields(fields)
            if signal.camera_id == camera_id:
                out.append(signal)
    return out


async def test_the_detector_runs_on_one_bouncer2_pass_in_n(redis):
    detector = ScriptedWeapons([])
    branch = WeaponBranch(uuid.uuid4(), redis=redis, detector=detector, stride=3)
    for _ in range(9):
        await branch.observe(None, _with_people(), at=NOW)
    await branch.observe(None, CascadeResult(stopped_at=None, people=[]), at=NOW)  # not a pass
    assert detector.calls == 3


async def test_a_weapon_must_persist_three_samples(redis):
    """WORKFLOW B3 step 2 — two hits then a miss is an artefact, not a weapon."""
    camera = uuid.uuid4()
    detector = ScriptedWeapons([[knife()], [knife()], [], [knife()], [knife()], [knife()]])
    branch = WeaponBranch(camera, redis=redis, detector=detector, stride=1, persistence=3)
    results = [await branch.observe(None, _with_people(), at=NOW) for _ in range(6)]
    assert results[:5] == [None] * 5
    assert results[5] is not None
    assert await correlation.held_weapon(redis, camera) is not None
    assert len(await _signals_for(redis, camera)) == 1


async def test_one_stream_signal_per_window(redis):
    """A weapon in view for a minute is one weapon, not one signal per frame."""
    camera = uuid.uuid4()
    branch = WeaponBranch(
        camera, redis=redis, detector=ScriptedWeapons([[knife()]] * 10), stride=1, persistence=1
    )
    for _ in range(10):
        await branch.observe(None, _with_people(), at=NOW)
    assert len(await _signals_for(redis, camera)) == 1


async def test_a_guard_in_their_zone_on_shift_is_suppressed(redis):
    """FR-M03-10: inside a guard zone, during its schedule — no hold, no signal."""
    from app.pipeline.runner import ZoneBinding

    camera = uuid.uuid4()
    booth = zone([[0.0, 0.0], [0.5, 0.0], [0.5, 1.0], [0.0, 1.0]], guard=True, name="booth")
    binding = ZoneBinding(engine=ZoneRuleEngine([booth]), by_camera={camera: {booth.zone_id}})
    branch = WeaponBranch(
        camera, redis=redis, detector=ScriptedWeapons([[knife()]] * 3), stride=1, persistence=1
    )
    assert await branch.observe(None, _with_people(), at=NOW, binding=binding) is None
    assert await correlation.held_weapon(redis, camera) is None
    assert await _signals_for(redis, camera) == []


async def test_off_shift_carrying_in_the_booth_still_signals(redis):
    """WORKFLOW B3 step 4: the zone's schedule is the shift; outside it, signal."""
    from app.pipeline.runner import ZoneBinding

    camera = uuid.uuid4()
    shift = [{"days": list(range(7)), "start_time": "12:00", "end_time": "12:30"}]
    booth = zone([[0.0, 0.0], [0.5, 0.0], [0.5, 1.0], [0.0, 1.0]], guard=True, schedule=shift)
    binding = ZoneBinding(engine=ZoneRuleEngine([booth]), by_camera={camera: {booth.zone_id}})
    branch = WeaponBranch(
        camera, redis=redis, detector=ScriptedWeapons([[knife()]] * 2), stride=1, persistence=1
    )
    off_shift, on_shift = zone_time(1, 3), zone_time(1, 12, 10)
    assert await branch.observe(None, _with_people(), at=off_shift, binding=binding) is not None
    assert await branch.observe(None, _with_people(), at=on_shift, binding=binding) is None


async def test_a_held_weapon_attaches_to_the_next_intrusion(redis):
    """WORKFLOW B3's 18:05 example: weapon first, intrusion seconds later —
    the intrusion is raised already weapon-flagged."""
    from app.pipeline.zones.publisher import publish_zone_event
    from app.pipeline.zones.rule_engine import ZoneMatch

    camera = uuid.uuid4()
    await correlation.hold_weapon(redis, camera, label="knife", confidence=0.8, bbox=None)
    match = ZoneMatch(uuid.uuid4(), "gate", IncidentPriority.HIGH, False, (0.5, 0.9))
    mid = await publish_zone_event(redis, camera_id=camera, match=match, detected_at=NOW)
    event = DetectionEvent.from_fields((await redis.xrange("detection", mid, mid))[0][1])
    assert event.weapon_signal is True
    assert "weapon=knife" in event.modality


async def test_corroboration_needs_overlap(redis):
    """FR-M03-18 folds only "where the detections overlap spatially"."""
    from app.pipeline.model_publisher import publish_model_event
    from app.pipeline.zones.publisher import publish_zone_event
    from app.pipeline.zones.rule_engine import ZoneMatch

    near, far = uuid.uuid4(), uuid.uuid4()
    for camera in (near, far):
        match = ZoneMatch(uuid.uuid4(), "gate", IncidentPriority.HIGH, False, (0.2, 0.9))
        await publish_zone_event(
            redis,
            camera_id=camera,
            match=match,
            detected_at=NOW,
            bbox=BoundingBox(0.1, 0.1, 0.3, 0.9),
        )
    m_near = await publish_model_event(
        redis,
        camera_id=near,
        crime_class=CrimeClass.FIGHTING,
        confidence=0.9,
        detected_at=NOW,
        onset=NOW,
        bbox=(0.05, 0.1, 0.35, 0.9),
    )
    m_far = await publish_model_event(
        redis,
        camera_id=far,
        crime_class=CrimeClass.FIGHTING,
        confidence=0.9,
        detected_at=NOW,
        onset=NOW,
        bbox=(0.7, 0.1, 0.95, 0.9),
    )
    e_near = DetectionEvent.from_fields((await redis.xrange("detection", m_near, m_near))[0][1])
    e_far = DetectionEvent.from_fields((await redis.xrange("detection", m_far, m_far))[0][1])
    assert e_near.corroborates is True
    assert e_far.corroborates is False


# ── the fold, against Postgres ───────────────────────────────────────────────


@pytest.fixture
async def session_factory(requires_stack):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def camera_id(session_factory):
    """A camera of this test's own, so no other incident shares its window."""
    from app.core.crypto import encrypt_url
    from app.models.camera import Camera

    cid = uuid.uuid4()
    async with session_factory() as db:
        db.add(
            Camera(
                camera_id=cid,
                name=f"pytest-{cid.hex[:6]}",
                rtsp_url_encrypted=encrypt_url("rtsp://localhost:8554/none"),
                gps_lat=33.6,
                gps_lng=73.1,
                is_active=False,
            )
        )
        await db.commit()
    return cid


class _Emitter:
    def __init__(self):
        self.created, self.changed = [], []

    async def incident_created(self, incident):
        self.created.append(incident.incident_id)
        return ("role:OPERATOR",)

    async def incident_status_changed(self, incident):
        self.changed.append(incident.incident_id)
        return ("role:OPERATOR",)


@pytest.fixture
async def consumer(redis, session_factory):
    from app.incidents.triage_consumer import TriageConsumer

    c = TriageConsumer(
        redis, emitter=_Emitter(), consumer_name="pytest-fold", session_factory=session_factory
    )
    await c.ensure_group()
    return c


def _mid() -> str:
    return f"{int(datetime.now().timestamp() * 1000)}-{uuid.uuid4().int % 10**9}"


async def _incidents(session_factory, camera_id):
    from sqlalchemy import select

    from app.models.incident import Incident

    async with session_factory() as db:
        rows = await db.execute(select(Incident).where(Incident.camera_id == camera_id))
        return list(rows.scalars().all())


async def _timeline(session_factory, incident_id):
    from sqlalchemy import select

    from app.models.incident import IncidentEvent

    async with session_factory() as db:
        rows = await db.execute(
            select(IncidentEvent.event_type).where(IncidentEvent.incident_id == incident_id)
        )
        return [r for (r,) in rows.all()]


def _zone_event(camera_id, **kw):
    return DetectionEvent(
        camera_id=camera_id,
        source=IncidentSource.ZONE_RULE,
        crime_class=CrimeClass.INTRUSION,
        confidence=0.0,
        detection_time=kw.pop("at", NOW),
        contributing_sources=kw.pop("sources", ["ZONE_RULE"]),
        **kw,
    )


def _model_event(camera_id, **kw):
    return DetectionEvent(
        camera_id=camera_id,
        source=IncidentSource.MODEL,
        crime_class=kw.pop("crime_class", CrimeClass.FIGHTING),
        confidence=kw.pop("confidence", 0.92),
        detection_time=kw.pop("at", NOW),
        contributing_sources=kw.pop("sources", ["MODEL"]),
        **kw,
    )


async def test_a_model_event_after_a_zone_event_is_one_incident(
    consumer, session_factory, camera_id
):
    """D60's own case — previously two rows for one fight in a restricted zone."""
    await consumer.handle(_mid(), _zone_event(camera_id).to_fields())
    await consumer.handle(
        _mid(),
        _model_event(
            camera_id,
            corroborates=True,
            sources=["MODEL", "ZONE_RULE"],
            at=NOW + timedelta(seconds=3),
        ).to_fields(),
    )
    rows = await _incidents(session_factory, camera_id)
    assert len(rows) == 1
    assert set(rows[0].contributing_sources) == {"ZONE_RULE", "MODEL"}
    assert rows[0].priority is IncidentPriority.HIGH
    assert "CORROBORATED" in await _timeline(session_factory, rows[0].incident_id)


async def test_a_zone_event_after_a_model_event_is_one_incident(
    consumer, session_factory, camera_id
):
    """The reverse order, which was also two rows — keeping the higher priority."""
    await consumer.handle(_mid(), _model_event(camera_id, confidence=0.65).to_fields())  # MEDIUM
    await consumer.handle(
        _mid(),
        _zone_event(
            camera_id,
            corroborates=True,
            sources=["ZONE_RULE", "MODEL"],
            zone_id=None,
            at=NOW + timedelta(seconds=2),
        ).to_fields(),
    )
    rows = await _incidents(session_factory, camera_id)
    assert len(rows) == 1
    assert rows[0].priority is IncidentPriority.HIGH  # the zone's, which is higher
    assert rows[0].crime_class is CrimeClass.FIGHTING  # the first incident's own class


async def test_uncorroborated_events_stay_separate(consumer, session_factory, camera_id):
    """Non-overlapping detections are two occurrences: no fold."""
    await consumer.handle(_mid(), _zone_event(camera_id).to_fields())
    await consumer.handle(_mid(), _model_event(camera_id, corroborates=False).to_fields())
    assert len(await _incidents(session_factory, camera_id)) == 2


async def test_a_weapon_raises_an_open_alert_one_level_once(consumer, session_factory, camera_id):
    """FR-M03-11: HIGH → CRITICAL, which takes the CRITICAL path (verified,
    dispatch attempted); a second signal annotates and raises nothing."""
    await consumer.handle(_mid(), _zone_event(camera_id).to_fields())  # HIGH, pending
    signal = WeaponSignal(
        camera_id, "knife", 0.81, NOW + timedelta(seconds=4), (0.2, 0.4, 0.3, 0.5)
    )
    await consumer.handle(_mid(), signal.to_fields())
    await consumer.handle(_mid(), signal.to_fields())

    [row] = await _incidents(session_factory, camera_id)
    assert row.weapon_signal is True
    assert row.priority is IncidentPriority.CRITICAL
    assert row.auto_verified is True
    assert row.status in (IncidentStatus.VERIFIED, IncidentStatus.DISPATCHED)
    timeline = await _timeline(session_factory, row.incident_id)
    assert timeline.count("WEAPON_SIGNAL") == 2
    assert "AUTO_VERIFIED" in timeline


async def test_a_redelivered_entry_changes_the_incident_once(consumer, session_factory, camera_id):
    """The consumer commits, then acknowledges. An entry handed over again (a
    crash between the two, or a reclaim) must not write its line twice."""
    await consumer.handle(_mid(), _zone_event(camera_id).to_fields())
    fold_id = _mid()
    corroborating = _model_event(
        camera_id, corroborates=True, sources=["MODEL", "ZONE_RULE"], at=NOW + timedelta(seconds=3)
    ).to_fields()
    await consumer.handle(fold_id, corroborating)
    await consumer.handle(fold_id, corroborating)

    weapon_id = _mid()
    signal = WeaponSignal(camera_id, "knife", 0.81, NOW + timedelta(seconds=4)).to_fields()
    await consumer.handle(weapon_id, signal)
    await consumer.handle(weapon_id, signal)

    [row] = await _incidents(session_factory, camera_id)
    timeline = await _timeline(session_factory, row.incident_id)
    assert timeline.count("CORROBORATED") == 1
    assert timeline.count("WEAPON_SIGNAL") == 1


async def test_a_weapon_alone_creates_nothing(consumer, session_factory, camera_id):
    """BDR-007 and WORKFLOW B3's 19:20 umbrella: no alert, nobody interrupted."""
    await consumer.handle(_mid(), WeaponSignal(camera_id, "knife", 0.9, NOW).to_fields())
    assert await _incidents(session_factory, camera_id) == []


async def test_a_weapon_on_an_unclassified_anomaly_does_not_reach_critical(
    consumer, session_factory, camera_id
):
    """An unclassified anomaly is MEDIUM (FR-M03-17); a weapon raises it one
    level, to HIGH. CRITICAL needs a detection that names something."""
    await consumer.handle(
        _mid(),
        _model_event(
            camera_id,
            crime_class=CrimeClass.UNCLASSIFIED,
            confidence=0.6,
            modality="tier1:onnx+tier2:videomae:unavailable=timeout",
        ).to_fields(),
    )
    await consumer.handle(_mid(), WeaponSignal(camera_id, "knife", 0.9, NOW).to_fields())
    # And one bump per incident: a second would show as CRITICAL.
    await consumer.handle(_mid(), WeaponSignal(camera_id, "knife", 0.9, NOW).to_fields())
    [row] = await _incidents(session_factory, camera_id)
    assert row.priority is IncidentPriority.HIGH


async def test_a_named_answer_raises_the_unclassified_alert(consumer, session_factory, camera_id):
    """One occurrence, one row: Tier-2 timed out on the first look and named
    the crime on the next, so the anomaly becomes the Fighting alert."""
    await consumer.handle(
        _mid(),
        _model_event(
            camera_id,
            crime_class=CrimeClass.UNCLASSIFIED,
            confidence=0.8,
            modality="tier1:onnx+tier2:videomae:unavailable=timeout",
        ).to_fields(),
    )
    await consumer.handle(
        _mid(),
        _model_event(
            camera_id, confidence=0.72, upgrades=True, at=NOW + timedelta(seconds=6)
        ).to_fields(),
    )
    [row] = await _incidents(session_factory, camera_id)
    assert row.crime_class is CrimeClass.FIGHTING
    assert row.priority is IncidentPriority.MEDIUM

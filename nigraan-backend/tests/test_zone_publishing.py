"""Publishing an Intrusion — task 3.3, FR-M03-18, BDR-003.

The two properties that matter, and both are about *not* publishing:

- **A person standing still is one incident, not six hundred.** A zone match
  fires at frame rate for as long as somebody stands there. Ten frames a second
  for a minute is six hundred incidents, and the operator's queue is destroyed
  by the feature working exactly as written.
- **A zone rule and the classifier firing together is one occurrence seen
  twice.** FR-M03-18 is explicit: one event in the world is one row on the
  operator's screen, keeping the higher priority and recording both origins.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone

import httpx
import pytest
import redis.asyncio as aioredis

from app.core.config import settings
from app.models.incident import CrimeClass, IncidentPriority, IncidentSource
from app.pipeline.events import DetectionEvent
from app.pipeline.zones.publisher import (
    note_model_detection,
    publish_zone_event,
)
from app.pipeline.zones.rule_engine import ZoneMatch

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {E2E_URL}")


def a_match(priority=IncidentPriority.HIGH, guard=False) -> ZoneMatch:
    return ZoneMatch(
        zone_id=uuid.uuid4(),
        zone_name="North wall",
        priority=priority,
        is_guard_zone=guard,
        ground_point=(0.5, 0.6),
    )


@pytest.fixture
async def redis():
    client = aioredis.from_url(settings.REDIS_URL)
    yield client
    await client.aclose()


# ── The window ────────────────────────────────────────────────────────────────


def test_the_correlation_window_matches_the_requirement():
    """FR-M03-18's default is 30 seconds."""
    assert settings.ZONE_CORRELATION_WINDOW_SECONDS == 30


@live
async def test_a_zone_match_is_published(redis):
    camera = uuid.uuid4()
    match = a_match()
    message_id = await publish_zone_event(redis, camera_id=camera, match=match)
    assert message_id is not None
    await redis.delete(f"zoneseen:{camera}:{match.zone_id}")


@live
async def test_a_person_standing_still_raises_one_incident(redis):
    """**The suppression that keeps the queue usable.**

    Ten frames a second against a stationary person is six hundred incidents a
    minute without this.
    """
    camera = uuid.uuid4()
    match = a_match()
    try:
        published = [
            await publish_zone_event(redis, camera_id=camera, match=match) for _ in range(20)
        ]
        raised = [m for m in published if m is not None]
        assert len(raised) == 1, f"{len(raised)} incidents from one person standing still"
    finally:
        await redis.delete(f"zoneseen:{camera}:{match.zone_id}")


@live
async def test_suppression_is_per_zone_not_per_camera(redis):
    """Two zones on one camera are two places. Somebody crossing from one into
    the other has entered two restricted areas."""
    camera = uuid.uuid4()
    a, b = a_match(), a_match()
    try:
        assert await publish_zone_event(redis, camera_id=camera, match=a) is not None
        assert await publish_zone_event(redis, camera_id=camera, match=b) is not None
    finally:
        await redis.delete(f"zoneseen:{camera}:{a.zone_id}")
        await redis.delete(f"zoneseen:{camera}:{b.zone_id}")


@live
async def test_suppression_is_per_camera_not_global(redis):
    """The same zone id cannot appear on two cameras, but the key must be
    scoped anyway — a global key would let one camera silence another."""
    cam_a, cam_b = uuid.uuid4(), uuid.uuid4()
    match = a_match()
    try:
        assert await publish_zone_event(redis, camera_id=cam_a, match=match) is not None
        assert await publish_zone_event(redis, camera_id=cam_b, match=match) is not None
    finally:
        await redis.delete(f"zoneseen:{cam_a}:{match.zone_id}")
        await redis.delete(f"zoneseen:{cam_b}:{match.zone_id}")


@live
async def test_the_window_expires_on_its_own(redis):
    """The TTL *is* the window. No sweeper, and no cleanup path to forget."""
    camera = uuid.uuid4()
    match = a_match()
    try:
        await publish_zone_event(redis, camera_id=camera, match=match)
        ttl = await redis.ttl(f"zoneseen:{camera}:{match.zone_id}")
        assert 0 < ttl <= settings.ZONE_CORRELATION_WINDOW_SECONDS
    finally:
        await redis.delete(f"zoneseen:{camera}:{match.zone_id}")


# ── Cross-source corroboration ────────────────────────────────────────────────


@live
async def test_a_zone_event_alone_records_one_source(redis):
    camera = uuid.uuid4()
    match = a_match()
    try:
        message_id = await publish_zone_event(redis, camera_id=camera, match=match)
        entries = await redis.xrange("detection", min=message_id, max=message_id)
        event = DetectionEvent.from_fields(entries[0][1])
        assert event.contributing_sources == [IncidentSource.ZONE_RULE.value]
    finally:
        await redis.delete(f"zoneseen:{camera}:{match.zone_id}")


@live
async def test_a_classifier_firing_in_the_window_marks_it_corroborated(redis):
    """FR-M03-18. A fight inside a restricted area is one occurrence that two
    independent mechanisms noticed — and the operator surface renders that as
    *Corroborated*, which is stronger evidence than either alone.
    """
    camera = uuid.uuid4()
    match = a_match()
    try:
        await note_model_detection(redis, camera)
        message_id = await publish_zone_event(redis, camera_id=camera, match=match)

        entries = await redis.xrange("detection", min=message_id, max=message_id)
        event = DetectionEvent.from_fields(entries[0][1])
        assert set(event.contributing_sources) == {
            IncidentSource.ZONE_RULE.value,
            IncidentSource.MODEL.value,
        }
    finally:
        await redis.delete(f"zoneseen:{camera}:{match.zone_id}")
        await redis.delete(f"modelseen:{camera}")


# ── What the event says ───────────────────────────────────────────────────────


@live
async def test_the_event_is_a_rule_finding_not_a_model_output(redis):
    """BDR-003, on the wire.

    `source = ZONE_RULE` is the only reliable way downstream to tell a
    deterministic Intrusion from a model detection, and `confidence = 0.0` is
    honest rather than a failure: there is no model, so there is no score. The
    operator surface reads `source` and renders "Deterministic".
    """
    camera = uuid.uuid4()
    match = a_match()
    try:
        message_id = await publish_zone_event(redis, camera_id=camera, match=match)
        entries = await redis.xrange("detection", min=message_id, max=message_id)
        event = DetectionEvent.from_fields(entries[0][1])

        assert event.source is IncidentSource.ZONE_RULE
        assert event.crime_class is CrimeClass.INTRUSION
        assert event.confidence == 0.0
        assert event.weapon_signal is False
        assert event.zone_id == match.zone_id
        assert event.camera_id == camera
    finally:
        await redis.delete(f"zoneseen:{camera}:{match.zone_id}")


@live
async def test_intrusion_is_not_something_the_model_can_emit():
    """The other half of BDR-003, asserted from the publishing side: the class
    this module writes is deliberately absent from the classifier's output."""
    from app.pipeline.tier2.base import ModelCrimeClass

    assert CrimeClass.INTRUSION.value not in {m.value for m in ModelCrimeClass}


# ── The per-zone priority override (FR-M06-02) ────────────────────────────────


def test_a_zone_event_takes_the_zone_s_priority():
    from app.incidents.priority import assign_priority

    event = DetectionEvent(
        camera_id=uuid.uuid4(),
        source=IncidentSource.ZONE_RULE,
        crime_class=CrimeClass.INTRUSION,
        confidence=0.0,
        detection_time=datetime.now(timezone.utc),
    )
    assert assign_priority(event, IncidentPriority.CRITICAL) is IncidentPriority.CRITICAL
    assert assign_priority(event, IncidentPriority.LOW) is IncidentPriority.LOW


def test_a_zone_event_falls_back_to_high_when_the_zone_is_gone():
    """Zones are soft-deleted and an incident may outlive an edit. An intrusion
    whose zone has been removed is still an intrusion; dropping it to LOW
    because the configuration moved is the wrong direction to fail in."""
    from app.incidents.priority import assign_priority

    event = DetectionEvent(
        camera_id=uuid.uuid4(),
        source=IncidentSource.ZONE_RULE,
        crime_class=CrimeClass.INTRUSION,
        confidence=0.0,
        detection_time=datetime.now(timezone.utc),
    )
    assert assign_priority(event, None) is IncidentPriority.HIGH


def test_confidence_does_not_influence_a_zone_event_s_priority():
    """A rule has no confidence. Letting the field leak into the decision would
    make a deterministic finding look like a weak model detection."""
    from app.incidents.priority import assign_priority

    for confidence in (0.0, 0.5, 0.99):
        event = DetectionEvent(
            camera_id=uuid.uuid4(),
            source=IncidentSource.ZONE_RULE,
            crime_class=CrimeClass.INTRUSION,
            confidence=confidence,
            detection_time=datetime.now(timezone.utc),
        )
        assert assign_priority(event, IncidentPriority.MEDIUM) is IncidentPriority.MEDIUM

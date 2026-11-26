"""Which incidents earn a clip, and when — FR-M05-01/01a/01b, task 4.4.

The decision M06 makes, tested apart from the extraction it asks for. Three
things here would each be wrong in a way nothing downstream could notice.

**LOW must not ask.** FR-M05-01 names CRITICAL, HIGH and MEDIUM. LOW routes to
no rooms at all (FR-M06-02a's "silent log, no surface"), so a clip for it is a
minute of x264 spent on footage nobody will ever open — on a host with no spare
cores.

**A dark camera must not ask.** `CAMERA_OFFLINE` is MEDIUM or HIGH by
FR-M02-04a, so it passes the priority test — and the one thing certainly true
about it is that there are no frames. Asking spends the post-roll to produce an
empty clip and a row saying so.

**The anchor must be onset.** FR-M05-01a: detection lags onset by 5–7 s, so a
window anchored on the incident lands almost entirely before the event began.
When there is no onset — a zone rule and a panic press have no escalating run —
the detection stands in for it and the request says so, because a reviewer
looking at a clip that starts late deserves to know why.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import settings
from app.evidence.requests import STREAM, ExtractionRequest
from app.incidents.triage_consumer import TriageConsumer
from app.models.incident import CrimeClass, IncidentPriority, IncidentSource
from app.pipeline.events import DetectionEvent

NOW = datetime(2026, 9, 11, 3, 0, tzinfo=timezone.utc)
ONSET = NOW - timedelta(seconds=6)


class FakeRedis:
    """Records `xadd` calls. Nothing else on the consumer's path is touched."""

    def __init__(self, fail: bool = False) -> None:
        self.entries: list[tuple[str, dict]] = []
        self.fail = fail

    async def xadd(self, stream, fields, **_kw):
        if self.fail:
            raise ConnectionError("redis is gone")
        self.entries.append((stream, fields))
        return f"{len(self.entries)}-0"


class FakeIncident:
    def __init__(self, incident_id: uuid.UUID | None = None) -> None:
        self.incident_id = incident_id or uuid.uuid4()


def an_event(**over) -> DetectionEvent:
    base = {
        "camera_id": uuid.uuid4(),
        "source": IncidentSource.ZONE_RULE,
        "crime_class": CrimeClass.INTRUSION,
        "confidence": 0.0,
        "detection_time": NOW,
    }
    return DetectionEvent(**(base | over))


def a_consumer(redis: FakeRedis) -> TriageConsumer:
    # `emitter` and `session_factory` are never reached by `_request_evidence`;
    # passing stubs keeps the test about the decision and not about the stack.
    return TriageConsumer(redis, emitter=object(), session_factory=object)


async def ask(consumer: TriageConsumer, event: DetectionEvent, priority) -> None:
    await consumer._request_evidence(event, FakeIncident(), priority)


def requests_of(redis: FakeRedis) -> list[ExtractionRequest]:
    assert all(stream == STREAM for stream, _ in redis.entries)
    return [ExtractionRequest.from_fields(fields) for _, fields in redis.entries]


def only_request(redis: FakeRedis) -> ExtractionRequest:
    """The clip request. Each incident also queues a quick stills request; see
    `test_an_incident_also_asks_for_a_quick_look_at_once`."""
    clips = [r for r in requests_of(redis) if not r.stills_only]
    assert len(clips) == 1, f"expected one clip request, got {len(clips)}"
    return clips[0]


# -- who gets a clip ---------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "priority", [IncidentPriority.CRITICAL, IncidentPriority.HIGH, IncidentPriority.MEDIUM]
)
async def test_the_three_priorities_named_by_the_requirement_ask_for_one(priority):
    redis = FakeRedis()
    await ask(a_consumer(redis), an_event(), priority)
    assert only_request(redis).priority == priority.value


@pytest.mark.asyncio
async def test_an_incident_also_asks_for_a_quick_look_at_once():
    """The clip needs the post-roll and an encode (30-60 s); the operator decides in
    ten. So a second request asks for three stills straight away."""
    redis = FakeRedis()
    await ask(a_consumer(redis), an_event(event_onset_time=ONSET), IncidentPriority.HIGH)

    quick = [r for r in requests_of(redis) if r.stills_only]
    clip = only_request(redis)
    assert len(quick) == 1
    assert quick[0].onset == clip.onset and quick[0].incident_id == clip.incident_id
    # Due now, not after the post-roll: that is the whole point of it.
    assert quick[0].not_before < clip.not_before
    assert (clip.not_before - quick[0].not_before).total_seconds() > 5


@pytest.mark.asyncio
async def test_low_does_not():
    """It reaches no operator, so there is nobody to watch the clip."""
    redis = FakeRedis()
    await ask(a_consumer(redis), an_event(), IncidentPriority.LOW)
    assert redis.entries == []


@pytest.mark.asyncio
async def test_a_camera_that_has_gone_dark_does_not():
    """**It passes the priority test and has no frames.** FR-M02-04a puts a
    camera loss at MEDIUM or HIGH, which is exactly the range that earns
    evidence — and the buffer for that camera stopped filling when it went
    down."""
    redis = FakeRedis()
    await ask(
        a_consumer(redis),
        an_event(source=IncidentSource.SYSTEM, crime_class=CrimeClass.CAMERA_OFFLINE),
        IncidentPriority.HIGH,
    )
    assert redis.entries == []


# -- what the request says ---------------------------------------------------


@pytest.mark.asyncio
async def test_the_window_is_anchored_to_onset_when_there_is_one():
    """FR-M05-01a. The aggregator sets `event_onset_time` on escalation, and it
    is 5–7 s before the detection that carried it."""
    redis = FakeRedis()
    await ask(a_consumer(redis), an_event(event_onset_time=ONSET), IncidentPriority.HIGH)

    request = only_request(redis)
    assert request.onset == ONSET
    assert request.onset_is_estimated is False


@pytest.mark.asyncio
async def test_detection_time_stands_in_when_there_is_no_onset_and_says_so():
    """A zone rule has no escalating run, so it has no onset. Using the
    detection is right; *not recording that it is an estimate* is what would
    leave a reviewer wondering why the clip starts late."""
    redis = FakeRedis()
    await ask(a_consumer(redis), an_event(), IncidentPriority.HIGH)

    request = only_request(redis)
    assert request.onset == NOW
    assert request.onset_is_estimated is True


@pytest.mark.asyncio
async def test_the_request_is_deferred_by_the_post_roll():
    """FR-M05-01b: the buffer has to contain the event, not only its approach."""
    redis = FakeRedis()
    await ask(a_consumer(redis), an_event(), IncidentPriority.HIGH)

    request = only_request(redis)
    delay = (request.not_before - datetime.now(timezone.utc)).total_seconds()
    assert delay == pytest.approx(settings.EVIDENCE_EXTRACT_DELAY_SECONDS, abs=2)


@pytest.mark.asyncio
async def test_the_detection_box_travels_with_the_request():
    """FR-M05-02's overlay is drawn from this. An event without it yields three
    stills with nothing marked on them."""
    redis = FakeRedis()
    await ask(a_consumer(redis), an_event(bbox=(0.1, 0.2, 0.3, 0.45)), IncidentPriority.HIGH)
    assert only_request(redis).bbox == (0.1, 0.2, 0.3, 0.45)


@pytest.mark.asyncio
async def test_the_request_names_the_incident_and_its_camera():
    redis = FakeRedis()
    event = an_event()
    incident = FakeIncident()
    await a_consumer(redis)._request_evidence(event, incident, IncidentPriority.HIGH)

    request = only_request(redis)
    assert request.incident_id == incident.incident_id
    assert request.camera_id == event.camera_id


# -- and when Redis is having a bad day --------------------------------------


@pytest.mark.asyncio
async def test_a_failed_request_does_not_propagate():
    """**The incident is already committed and announced.** An exception here
    would reach the consumer loop, skip the acknowledgement, and have the whole
    detection redelivered — creating the incident a second time to fix a missing
    clip."""
    redis = FakeRedis(fail=True)
    await ask(a_consumer(redis), an_event(), IncidentPriority.HIGH)  # must not raise

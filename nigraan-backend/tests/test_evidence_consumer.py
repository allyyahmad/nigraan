"""The extractor's stream mechanics — task 4.4.

Not what a clip contains; what happens to the *request* for one. Four of these
are about a single decision — **when to acknowledge** — and getting it wrong in
either direction is silent.

Acknowledge too eagerly and a transient failure (MinIO restarting, Postgres
briefly unreachable) turns into an incident that permanently has no evidence,
with nothing anywhere recording that a clip was ever attempted. Acknowledge too
reluctantly and one poisoned entry is retried forever, blocking every later
incident behind it. The policy is triage's: ack what a retry could never fix,
leave everything else pending.

The fifth is the reclaim window, which has a trap of its own. FR-M05-01b makes a
request sit pending for a whole post-roll by design, so a reclaim window shorter
than the deferral would declare healthy work abandoned and cut every clip twice.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import settings
from app.evidence.consumer import EvidenceConsumer
from app.evidence.requests import GROUP, STREAM, ExtractionRequest
from app.pipeline.evidence_buffer import EvidenceBuffer

NOW = datetime(2026, 9, 11, 3, 0, tzinfo=timezone.utc)


class FakeRedis:
    def __init__(self) -> None:
        self.acked: list[str] = []

    async def xack(self, stream, group, message_id):
        assert (stream, group) == (STREAM, GROUP)
        self.acked.append(message_id)
        return 1


class FakeStore:
    def __init__(self, explode: bool = False) -> None:
        self.explode = explode
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, data: bytes, content_type: str) -> str:
        if self.explode:
            raise ConnectionError("minio is having a moment")
        self.objects[key] = data
        return key


class FakeDb:
    def __init__(self, explode: bool = False) -> None:
        self.explode = explode
        self.committed = False
        self.added: list = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def add(self, obj) -> None:
        self.added.append(obj)

    async def commit(self) -> None:
        if self.explode:
            raise ConnectionError("postgres is having a moment")
        self.committed = True

    async def rollback(self) -> None:
        pass

    async def execute(self, _statement):
        """The case check reads the incident's status; here it is not a case."""

        class _Nothing:
            def scalar_one_or_none(self):
                return None

        return _Nothing()


def a_consumer(redis, *, buffer=None, store=None, db=None) -> EvidenceConsumer:
    session = db or FakeDb()
    return EvidenceConsumer(
        redis,
        lambda _camera_id: buffer,
        store=store or FakeStore(),
        consumer_name="test",
        session_factory=lambda: session,
    )


def a_request(**over) -> ExtractionRequest:
    # **Onset is 25 s ago, which is where it really is by the time a cut runs.**
    # The first version of this used `now`, so the window reached 20 s into the
    # future, the buffer could not cover it and every extraction came back
    # partial — a fixture that was wrong about the timeline rather than code
    # that was wrong about coverage.
    base = {
        "incident_id": uuid.uuid4(),
        "camera_id": uuid.uuid4(),
        "onset": datetime.now(timezone.utc) - timedelta(seconds=25),
        # Already elapsed, so `handle` does not actually wait in these tests.
        "not_before": datetime.now(timezone.utc) - timedelta(seconds=1),
    }
    return ExtractionRequest(**(base | over))


def a_full_buffer() -> EvidenceBuffer:
    import cv2
    import numpy as np

    ok, encoded = cv2.imencode(".jpg", np.full((180, 320, 3), 120, dtype=np.uint8))
    assert ok
    payload = encoded.tobytes()

    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    start = datetime.now(timezone.utc) - timedelta(seconds=60)
    for index in range(301):
        buffer.add(start + timedelta(seconds=index / 5), payload)
    return buffer


# -- what acknowledges --------------------------------------------------------


@pytest.mark.asyncio
async def test_an_undecodable_request_is_acknowledged():
    """A retry cannot make a malformed payload parse, and an entry that is never
    acked blocks every later incident's evidence behind it."""
    redis = FakeRedis()
    await a_consumer(redis).handle("1-0", {"v": "1", "payload": "not json"})
    assert redis.acked == ["1-0"]


@pytest.mark.asyncio
async def test_a_request_for_a_camera_we_do_not_run_is_acknowledged():
    """The camera was deactivated between the incident and the post-roll. There
    is nothing to cut and there never will be."""
    redis = FakeRedis()
    await a_consumer(redis, buffer=None).handle("2-0", a_request().to_fields())
    assert redis.acked == ["2-0"]


@pytest.mark.asyncio
async def test_a_successful_extraction_is_acknowledged():
    pytest.importorskip("av")
    redis, db = FakeRedis(), FakeDb()
    consumer = a_consumer(redis, buffer=a_full_buffer(), db=db)

    await consumer.handle("3-0", a_request().to_fields())

    assert redis.acked == ["3-0"]
    assert db.committed, "and the row was written"


@pytest.mark.asyncio
async def test_a_failed_write_leaves_the_entry_pending():
    """**The one that matters.** Postgres being briefly unreachable must be a
    delay, not an incident that permanently has no evidence. The entry stays
    pending, the reclaim pass takes it up, the uploads overwrite the same keys
    and the row id is derived from this message — so the retry is idempotent."""
    pytest.importorskip("av")
    redis = FakeRedis()
    consumer = a_consumer(redis, buffer=a_full_buffer(), db=FakeDb(explode=True))

    await consumer.handle("4-0", a_request().to_fields())

    assert redis.acked == [], "a transient failure must not consume the request"


@pytest.mark.asyncio
async def test_a_failed_upload_still_writes_a_row_and_acknowledges():
    """An upload failure is caught per-object inside extraction, so the incident
    gets a row saying there is no footage rather than no row at all — which is
    indistinguishable from extraction never having run."""
    pytest.importorskip("av")
    redis, db = FakeRedis(), FakeDb()
    consumer = a_consumer(redis, buffer=a_full_buffer(), store=FakeStore(explode=True), db=db)

    await consumer.handle("5-0", a_request().to_fields())

    assert redis.acked == ["5-0"]
    record = db.added[0]
    assert record.original_clip_url is None
    assert record.keyframe_urls is None
    assert record.is_partial is False, "the buffer had the window; the store did not take it"


@pytest.mark.asyncio
async def test_a_retry_is_dropped_while_the_first_attempt_is_still_running():
    """`XAUTOCLAIM` can hand back an entry this process is mid-deferral on.
    Extracting it twice would double the CPU cost on a host that has none."""
    redis = FakeRedis()
    consumer = a_consumer(redis, buffer=None)
    consumer._in_flight.add("6-0")

    consumer._spawn("6-0", a_request().to_fields())

    assert consumer._tasks == set(), "no second task for an entry already in flight"


# -- the timers ---------------------------------------------------------------


def test_the_reclaim_window_outlasts_the_deferral():
    """**A request is *supposed* to sit pending for the whole post-roll.** A
    reclaim window shorter than that would call healthy work abandoned and cut
    every clip twice — the failure looks like a duplicate row, not a timer."""
    consumer = a_consumer(FakeRedis())
    assert consumer.reclaim_after_ms > settings.EVIDENCE_EXTRACT_DELAY_SECONDS * 1000


@pytest.mark.asyncio
async def test_a_far_future_not_before_is_capped():
    """`not_before` is written by another process. A clock that disagrees would
    otherwise wedge this task for the whole skew, holding the stream entry and
    an extraction slot with it."""
    import time

    consumer = a_consumer(FakeRedis())
    request = a_request(not_before=datetime.now(timezone.utc) + timedelta(days=1))

    started = time.monotonic()
    with pytest.MonkeyPatch.context() as patch:
        slept: list[float] = []

        async def record(seconds):
            slept.append(seconds)

        patch.setattr("app.evidence.consumer.asyncio.sleep", record)
        await consumer._wait_for(request)

    assert time.monotonic() - started < 1.0, "it did not actually wait a day"
    assert slept == [settings.EVIDENCE_EXTRACT_DELAY_SECONDS * 2]


@pytest.mark.asyncio
async def test_an_elapsed_not_before_does_not_wait_at_all():
    """The reclaim path meets requests whose post-roll passed long ago."""
    consumer = a_consumer(FakeRedis())
    with pytest.MonkeyPatch.context() as patch:
        slept: list[float] = []
        patch.setattr("app.evidence.consumer.asyncio.sleep", lambda s: slept.append(s))
        await consumer._wait_for(a_request(not_before=NOW))
    assert slept == []


class _PassThroughBlurrer:
    def apply(self, image):
        return image, 0


@pytest.mark.asyncio
async def test_a_stills_only_request_records_the_stills_first_then_the_instant_preview():
    """**The stills must not wait for the preview.** Two rows, in that order: the stills
    (no clip), then the same stills plus a blurred preview clip and no original."""
    pytest.importorskip("av")
    redis, db = FakeRedis(), FakeDb()
    consumer = EvidenceConsumer(
        redis,
        lambda _camera_id: a_full_buffer(),
        store=FakeStore(),
        blurrer=_PassThroughBlurrer(),
        consumer_name="test",
        session_factory=lambda: db,
    )

    await consumer.handle("5-0", a_request(stills_only=True).to_fields())

    assert redis.acked == ["5-0"]
    first, second = db.added
    assert first.clip_url is None and len(first.keyframe_urls) == 3
    assert second.clip_url is not None and second.original_clip_url is None
    assert second.keyframe_urls == first.keyframe_urls, "the preview row still shows the stills"
    assert second.is_partial and second.is_blurred
    assert first.evidence_id != second.evidence_id


@pytest.mark.asyncio
async def test_without_a_blurrer_a_stills_only_request_writes_no_preview():
    pytest.importorskip("av")
    redis, db = FakeRedis(), FakeDb()
    consumer = EvidenceConsumer(
        redis,
        lambda _camera_id: a_full_buffer(),
        store=FakeStore(),
        blurrer=None,
        consumer_name="test",
        session_factory=lambda: db,
    )

    await consumer.handle("6-0", a_request(stills_only=True).to_fields())

    assert len(db.added) == 1 and db.added[0].clip_url is None

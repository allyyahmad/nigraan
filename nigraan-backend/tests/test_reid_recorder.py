"""Detections becoming sightings — FR-M04-05, task 5.10.

There are no OSNet weights in this repository, so the recorder's real path is
exercised with a **deterministic fake embedder**: one that returns a chosen
vector per crop. That is not a stub standing in for a missing feature — it is a
way to control similarity exactly, so "these two crops are the same person" and
"these two are not" are facts of the test rather than of a model's judgement.

The most important test here is `test_without_an_embedder_nothing_is_recorded`,
because that is the state every deployment is in today.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from sqlalchemy import func, select

from app.models.person import Person, PersonSighting
from app.pipeline.reid.embedder import EMBEDDING_DIM
from app.pipeline.reid.index import INDEX_KEY, EmbeddingIndex
from app.pipeline.reid.recorder import SightingRecorder, crop_of

NOW = datetime(2026, 9, 16, 14, 0, tzinfo=timezone.utc)


class FakeEmbedder:
    """Returns a preset vector per call, so similarity is controlled exactly."""

    def __init__(self, vectors: list[np.ndarray]):
        self.vectors = list(vectors)
        self.calls = 0

    def embed(self, crop: np.ndarray) -> np.ndarray:  # noqa: ARG002
        vector = self.vectors[min(self.calls, len(self.vectors) - 1)]
        self.calls += 1
        return vector / np.linalg.norm(vector)


def vector(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.normal(size=EMBEDDING_DIM)


def frame(height: int = 480, width: int = 640) -> np.ndarray:
    """A frame with texture, so a crop of it passes the recorder's contrast
    check (`MIN_CROP_CONTRAST`). An all-black frame is what that check exists
    to skip, and every sighting test here recorded nothing once it landed."""
    rng = np.random.default_rng(7)
    return rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)


def blank_frame(height: int = 480, width: int = 640) -> np.ndarray:
    return np.zeros((height, width, 3), dtype=np.uint8)


@pytest.fixture
async def redis_client(requires_stack):
    import redis.asyncio as aioredis

    from app.core.config import settings

    # **Decoding, as the pipeline and the API open it** (runner.py,
    # redis_client.py). A raw client here hid that a stored float32 vector
    # cannot be read back through a decoding one: every search after the first
    # sighting raised `UnicodeDecodeError` in the running pipeline.
    client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    try:
        yield client
    finally:
        await client.aclose()


@pytest.fixture
def session_factory(requires_stack):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture
async def camera_id(session_factory, redis_client):
    """A real camera, with its Re-ID index emptied around the test.

    **The index outlives the test, and that is not hypothetical.** These tests
    reuse one seeded camera, and the embedding TTL is minutes; without this the
    second run of `test_a_sighting_is_written_for_a_new_person` matched the
    vector the *first* run left behind and reported `is_new_identity=False`.
    Two tests passed once and failed forever after — which is drift item
    **D42** exactly ("the suite shares mutable state with live processes"),
    reproduced here in a fixture I wrote.

    **And the Postgres half was missed, for three days.** Only Redis was
    cleared, so every run left its `persons` and `person_sightings` rows
    behind: found on 2026-09-20 with **303 sightings and 80 persons** in the
    estate, in clusters of exactly 25 at the times of past test runs, every one
    carrying this module's hardcoded `NOW`. Nothing had written a real
    sighting — `build_embedder()` has returned `None` in every deployment
    there has ever been — so the table said the trail feature had been running
    for days when it had never run at all.

    That is the mirror of the near-miss recorded against O-24, where an empty
    `audit_logs` read as "logout is not audited" and meant "nobody has logged
    out". Absence in data is not absence of a feature; **presence in data is
    not presence of one either.**
    """
    from sqlalchemy import delete, text

    from app.models.camera import Camera
    from app.pipeline.reid.index import INDEX_KEY, VECTOR_KEY

    async with session_factory() as session:
        found = (await session.execute(select(Camera).limit(1))).scalar_one_or_none()
        if found is None:
            pytest.skip("no seeded camera to attach sightings to")
        found_id = found.camera_id

    async def clear() -> None:
        key = INDEX_KEY.format(camera_id=found_id)
        members = await redis_client.zrange(key, 0, -1)
        if members:
            await redis_client.delete(
                *[
                    VECTOR_KEY.format(sighting_id=m.decode() if isinstance(m, bytes) else m)
                    for m in members
                ]
            )
        await redis_client.delete(key)

    async def clear_rows(since: datetime) -> None:
        """Remove the rows this module wrote, and only those.

        Bounded by `created_at` and by camera, rather than truncating the
        tables: these run against the estate database, and a fixture that
        empties a production table is a worse bug than the one it fixes.

        Persons are then removed only when **no sighting anywhere** still
        refers to them. Production never writes a person without a sighting in
        the same transaction, so an orphan is this suite's by construction.
        """
        async with session_factory() as session:
            await session.execute(
                delete(PersonSighting).where(
                    PersonSighting.camera_id == found_id,
                    PersonSighting.created_at >= since,
                )
            )
            await session.execute(
                text(
                    "DELETE FROM persons p WHERE NOT EXISTS "
                    "(SELECT 1 FROM person_sightings s WHERE s.person_id = p.person_id)"
                )
            )
            await session.commit()

    started = datetime.now(timezone.utc)
    await clear()
    yield found_id
    await clear()
    await clear_rows(started)


# ── a deployment with no weights ──────────────────────────────────────────────


async def test_without_an_embedder_nothing_is_recorded(redis_client, session_factory, camera_id):
    """**`build_embedder()` returns `None` when the weights are absent.**

    This was "the normal state of this repository" until O-25 exported OSNet;
    it is now the state of a fresh checkout, which has no `models/*.onnx` at
    all. Either way the recorder is constructed with `embedder=None` here, so
    the test asserts the code path rather than the estate. Detection, incidents
    and evidence must be completely unaffected; only the trail is missing."""
    recorder = SightingRecorder(
        camera_id,
        embedder=None,
        index=EmbeddingIndex(redis_client),
        session_factory=session_factory,
    )
    assert not recorder.enabled
    assert await recorder.observe(frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW) == []


async def test_the_rate_bound_runs_even_when_reid_is_disabled(
    redis_client, session_factory, camera_id
):
    """**So the first estate to install weights is not also the first to find
    out the bound is broken.** The tracker is pure arithmetic over boxes and
    costs nothing measurable."""
    recorder = SightingRecorder(
        camera_id, embedder=None, index=None, session_factory=session_factory
    )
    for n in range(20):
        await recorder.observe(
            frame(), [(10.0 + n, 10.0, 40.0, 100.0)], at=NOW + timedelta(seconds=n / 10)
        )
    assert recorder._tracker.live == 1, "the tracker should have followed one person"


# ── FR-M04-05: sightings ──────────────────────────────────────────────────────


async def test_a_sighting_is_written_for_a_new_person(redis_client, session_factory, camera_id):
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([vector(1)]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=5)),
        session_factory=session_factory,
    )
    ids = await recorder.observe(frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW)
    assert len(ids) == 1

    async with session_factory() as session:
        row = await session.get(PersonSighting, ids[0])
        assert row is not None
        assert row.is_new_identity is True
        assert row.cosine_score is None, "a new identity matched nothing to score"
        assert row.bbox == [10, 10, 40, 100]


async def test_a_blank_patch_is_not_recorded(redis_client, session_factory, camera_id):
    """A detection on a letterbox bar or a uniform wall has nobody in it to
    recognise; embedding it would add a sighting that matches every other
    blank patch on every camera."""
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([vector(3)]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=5)),
        session_factory=session_factory,
    )
    assert await recorder.observe(blank_frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW) == []


async def test_a_sighting_carries_its_blurred_picture(redis_client, session_factory, camera_id):
    """FR-M04-04a: the operator chooses a subject by looking at them, so the
    row names the stored, face-blurred crop it was recorded from."""
    from app.pipeline.reid.crops import CropStore, crop_key
    from tests.test_reid_crops import FakeBlurrer, FakeStore

    store = FakeStore()
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([vector(2)]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=5)),
        session_factory=session_factory,
        crops=CropStore(store, FakeBlurrer()),
    )
    ids = await recorder.observe(frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW)

    async with session_factory() as session:
        row = await session.get(PersonSighting, ids[0])
    assert row.snapshot_url == crop_key(ids[0])
    assert [key for key, _, _ in store.put_calls] == [crop_key(ids[0])]


async def test_the_same_person_again_joins_the_existing_identity(
    redis_client, session_factory, camera_id
):
    """The point of Re-ID: the second sighting must not create a second person."""
    same = vector(7)
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([same, same]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=5)),
        session_factory=session_factory,
    )
    first = await recorder.observe(frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW)
    second = await recorder.observe(
        frame(), [(300.0, 10.0, 40.0, 100.0)], at=NOW + timedelta(seconds=5)
    )
    assert first and second

    async with session_factory() as session:
        a = await session.get(PersonSighting, first[0])
        b = await session.get(PersonSighting, second[0])
        assert a.person_id == b.person_id, "the same appearance should be one identity"
        assert b.is_new_identity is False
        assert b.cosine_score is not None and b.cosine_score > 0.9


async def test_a_different_person_starts_a_new_identity(redis_client, session_factory, camera_id):
    """**Splitting loses a trail segment; merging puts an innocent person at an
    incident.** The threshold leans towards splitting."""
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([vector(11), vector(12)]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=5)),
        session_factory=session_factory,
    )
    first = await recorder.observe(frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW)
    second = await recorder.observe(
        frame(), [(300.0, 10.0, 40.0, 100.0)], at=NOW + timedelta(seconds=5)
    )

    async with session_factory() as session:
        a = await session.get(PersonSighting, first[0])
        b = await session.get(PersonSighting, second[0])
        assert a.person_id != b.person_id
        assert b.is_new_identity is True


async def test_the_identity_window_is_extended_on_a_match(redis_client, session_factory, camera_id):
    """`persons.last_seen` is what FR-M04-09's purge reads; if it never moved,
    an active person would be purged on the anniversary of their first
    sighting."""
    same = vector(21)
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([same, same]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=5)),
        session_factory=session_factory,
    )
    first = await recorder.observe(frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW)
    later = NOW + timedelta(minutes=3)
    await recorder.observe(frame(), [(300.0, 10.0, 40.0, 100.0)], at=later)

    async with session_factory() as session:
        sighting = await session.get(PersonSighting, first[0])
        person = await session.get(Person, sighting.person_id)
        assert person.last_seen >= later


async def test_the_rate_bound_limits_how_many_sightings_are_written(
    redis_client, session_factory, camera_id
):
    """FR-M04-02 measured end to end: 30 s of one person at 10 fps must write
    about fifteen rows, not three hundred."""
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([vector(31)]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=5)),
        session_factory=session_factory,
    )

    # **Only this test's rows.** The running pipeline records real people on
    # the same cameras while this runs (Re-ID is on by default), so a count of
    # the whole table measured the estate. NOW is a fixed date nothing live uses.
    def mine():
        return select(func.count(PersonSighting.sighting_id)).where(
            PersonSighting.camera_id == camera_id,
            PersonSighting.ts >= NOW,
            PersonSighting.ts <= NOW + timedelta(seconds=31),
        )

    async with session_factory() as session:
        before = (await session.execute(mine())).scalar()

    for n in range(300):
        await recorder.observe(
            frame(), [(10.0 + n * 0.5, 10.0, 40.0, 100.0)], at=NOW + timedelta(seconds=n / 10)
        )

    async with session_factory() as session:
        after = (await session.execute(mine())).scalar()

    written = after - before
    assert 14 <= written <= 17, f"expected ~15 sightings over 30 s, wrote {written}"


async def test_a_failed_sighting_does_not_stop_the_frame(redis_client, session_factory, camera_id):
    """**The alert path is the product; the trail is an aid to it.** An
    embedder that raises must cost a sighting, not a detection."""

    class Broken:
        def embed(self, crop):  # noqa: ARG002
            raise RuntimeError("model exploded")

    recorder = SightingRecorder(
        camera_id,
        embedder=Broken(),
        index=EmbeddingIndex(redis_client),
        session_factory=session_factory,
    )
    assert await recorder.observe(frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW) == []


# ── cropping ──────────────────────────────────────────────────────────────────


def test_a_box_outside_the_frame_yields_no_crop():
    assert crop_of(frame(), (10_000.0, 10_000.0, 50.0, 50.0)) is None


def test_a_zero_area_box_yields_no_crop():
    """An empty array reaching `cv2.resize` is an exception on the hot path."""
    assert crop_of(frame(), (10.0, 10.0, 0.0, 0.0)) is None


def test_a_box_hanging_off_the_edge_is_clipped():
    cropped = crop_of(frame(480, 640), (600.0, 400.0, 200.0, 200.0))
    assert cropped is not None
    assert cropped.shape[0] == 80 and cropped.shape[1] == 40


# ── the seam the unit tests could not see ─────────────────────────────────────


def test_a_real_bouncer_box_becomes_pixel_coordinates():
    """**The defect that only running found.**

    `BoundingBox` is `(x1, y1, x2, y2)` — corners, not an origin and a size —
    and it is **normalised**, so `x2` is 0.61 rather than 390. Every test above
    passes plain tuples because that is the shape this module documents, so the
    mismatch lived exactly where the two met and nowhere a unit test looked.
    It took every camera's detection down with a `TypeError` per frame.
    """
    from app.pipeline.reid.recorder import box_from
    from app.pipeline.zones.rule_engine import BoundingBox

    detection = BoundingBox(x1=0.25, y1=0.10, x2=0.50, y2=0.60)
    x, y, w, h = box_from(detection, frame(480, 640))

    assert (x, y) == (160.0, 48.0), "corners should map to a pixel origin"
    assert (w, h) == (160.0, 240.0), "corners should become a width and height"


def test_a_converted_box_crops_something_real():
    from app.pipeline.reid.recorder import box_from
    from app.pipeline.zones.rule_engine import BoundingBox

    image = frame(480, 640)
    box = box_from(BoundingBox(x1=0.25, y1=0.10, x2=0.50, y2=0.60), image)
    cropped = crop_of(image, box)

    assert cropped is not None
    assert cropped.shape[:2] == (240, 160)


async def test_a_broken_box_costs_a_sighting_and_not_the_detection(
    redis_client, session_factory, camera_id
):
    """**`observe` runs before the zone gate**, so anything it raises aborts
    `_process` and the incident is never published. The trail is an aid to the
    alert path, never a risk to it."""
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([vector(41)]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=5)),
        session_factory=session_factory,
    )
    assert await recorder.observe(frame(), ["not a box"], at=NOW) == []


# ── O-12: the narrator's trail summary ────────────────────────────────────────


async def test_an_unlinked_incident_has_no_trail_summary(session_factory):
    """**The refusal that matters, and it is FR-M04-04a in a new place.**

    A narrator has no operator to choose a subject, and a briefing generated at
    06:00 has nobody at all. Running a Re-ID search here and summarising the
    result would put a *guessed* subject into prose — in the one place where no
    one would ever see the guess being made. So the summary is drawn only from
    an incident somebody has already linked to a person.
    """
    from sqlalchemy import select

    from app.assistant.payloads import trail_summary_for
    from app.models.incident import Incident

    async with session_factory() as session:
        incident = (
            await session.execute(select(Incident).where(Incident.person_id.is_(None)).limit(1))
        ).scalar_one_or_none()
        if incident is None:
            pytest.skip("no unlinked incident to check")
        assert await trail_summary_for(session, incident) is None


async def test_a_linked_incident_is_summarised(session_factory, redis_client, camera_id):
    """Once a person *is* linked, the narrator gets one plain sentence — and it
    comes from `person_sightings`, not from the Redis index, because a briefing
    may describe a night that ended after the vectors expired."""
    from sqlalchemy import select

    from app.assistant.payloads import trail_summary_for
    from app.models.incident import Incident

    same = vector(91)
    recorder = SightingRecorder(
        camera_id,
        embedder=FakeEmbedder([same, same]),
        index=EmbeddingIndex(redis_client, ttl=timedelta(minutes=30)),
        session_factory=session_factory,
    )
    first = await recorder.observe(frame(), [(10.0, 10.0, 40.0, 100.0)], at=NOW)
    await recorder.observe(frame(), [(300.0, 10.0, 40.0, 100.0)], at=NOW + timedelta(minutes=4))

    async with session_factory() as session:
        sighting = await session.get(PersonSighting, first[0])
        incident = (await session.execute(select(Incident).limit(1))).scalar_one()
        incident.person_id = sighting.person_id
        await session.commit()

        summary = await trail_summary_for(session, incident)

        # Leave the estate as it was found; nothing else links incidents yet.
        incident.person_id = None
        await session.commit()

    assert summary is not None
    assert "sighting" in summary
    assert "no coverage" in summary, "a four-minute gap is a blind spot (FR-M04-06)"


# ── the index's cost does not grow with what it holds ────────────────────────


async def test_a_search_fetches_only_vectors_it_has_not_seen(redis_client, camera_id):
    """Every search used to pull and decode every vector in the window; in the
    demo that reached 26 s per sighting after five minutes and stalled the
    camera's frame loop. A vector never changes, so it is read once.

    **On a camera id of its own**, searched alone: the running pipeline indexes
    real people on the seeded cameras, and their vectors were not written
    through this index, so a search across them fetched them."""
    own = uuid.uuid4()
    index = EmbeddingIndex(redis_client)
    for seed in range(3):
        await index.add(
            sighting_id=uuid.uuid4(),
            camera_id=own,
            ts=NOW,
            vector=vector(seed) / np.linalg.norm(vector(seed)),
        )
    fetched = []
    real_mget = redis_client.mget

    async def counting_mget(keys, *args):
        fetched.extend(keys)
        return await real_mget(keys, *args)

    redis_client.mget = counting_mget
    try:
        found = await index.search(vector(0), within=timedelta(hours=1), now=NOW, cameras=[own])
        assert len(found) == 1
        assert fetched == []  # all three were written through this index
    finally:
        redis_client.mget = real_mget

    # A second index, as the API's is, starts cold and still finds them.
    cold = EmbeddingIndex(redis_client)
    try:
        hits = await cold.search(vector(1), within=timedelta(hours=1), now=NOW, cameras=[own])
        assert len(hits) == 1 and hits[0].score == pytest.approx(1.0, abs=1e-5)
    finally:
        await redis_client.delete(INDEX_KEY.format(camera_id=own))


async def test_cameras_are_listed_from_their_set_not_a_keyspace_scan(redis_client, camera_id):
    index = EmbeddingIndex(redis_client)
    await index.add(sighting_id=uuid.uuid4(), camera_id=camera_id, ts=NOW, vector=vector(4))

    async def no_scan(*args, **kwargs):
        raise AssertionError("searched by SCAN")
        yield  # pragma: no cover

    real_scan = redis_client.scan_iter
    redis_client.scan_iter = no_scan
    try:
        assert camera_id in await index._cameras()
    finally:
        redis_client.scan_iter = real_scan

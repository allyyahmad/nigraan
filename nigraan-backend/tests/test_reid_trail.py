"""The index and the trail — FR-M04-03/04/04a/06, task 5.10.

The index tests run against the **real Redis** the stack already provides, not
a fake. A fake redis would test that the calls were made in the order I wrote
them; what matters here is that a sorted set trimmed on every write actually
expires in step with the keys behind it, which is a property of Redis rather
than of this code.

The trail tests are pure and hermetic — assembling a chronological path from
candidates needs no I/O, and FR-M04-04a's refusal to guess a subject is the
kind of guarantee worth testing without a database in the way.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.pipeline.reid.embedder import EMBEDDING_DIM
from app.pipeline.reid.index import EmbeddingIndex
from app.pipeline.reid.trail import (
    Candidate,
    build_trail,
    find_blind_spots,
)

NOW = datetime(2026, 9, 16, 12, 0, tzinfo=timezone.utc)


def unit(seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=EMBEDDING_DIM)
    return v / np.linalg.norm(v)


def candidate(minutes_ago: float, score: float, camera=None, sighting=None) -> Candidate:
    return Candidate(
        sighting_id=sighting or uuid.uuid4(),
        camera_id=camera or uuid.uuid4(),
        ts=NOW - timedelta(minutes=minutes_ago),
        score=score,
    )


# ── FR-M04-04a: the subject is chosen, never guessed ──────────────────────────


def test_building_a_trail_requires_an_explicit_subject():
    """**The requirement's whole point.** A frame in a fight holds at least two
    people, so "the suspect's embedding" is not well defined. The obvious
    heuristics — largest box, most central, highest confidence — are wrong in
    exactly the case the system exists for: the largest box is as likely to be
    the victim as the attacker.
    """
    import inspect

    parameters = inspect.signature(build_trail).parameters
    assert "subject_sighting_id" in parameters
    assert parameters["subject_sighting_id"].default is inspect.Parameter.empty


def test_the_subject_appears_on_its_own_trail_and_is_marked():
    subject = uuid.uuid4()
    trail = build_trail(
        subject_sighting_id=subject,
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[],
    )
    assert len(trail.points) == 1
    assert trail.points[0].is_subject


def test_the_subject_is_not_also_listed_as_its_own_best_match():
    """A vector compared with itself scores 1.0, which would top the trail as
    the strongest link — and is not a link at all."""
    subject = uuid.uuid4()
    trail = build_trail(
        subject_sighting_id=subject,
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[candidate(0, 1.0, sighting=subject)],
    )
    assert len([p for p in trail.points if p.sighting_id == subject]) == 1


# ── FR-M04-04: chronological, both directions ─────────────────────────────────


def test_the_trail_runs_backward_and_forward_through_the_subject():
    """An alert lands in the middle of somebody's walk, not at the end. An
    operator wants where they came from *and* where they went."""
    trail = build_trail(
        subject_sighting_id=uuid.uuid4(),
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[candidate(10, 0.9), candidate(-5, 0.85), candidate(20, 0.8)],
    )
    times = [p.ts for p in trail.points]
    assert times == sorted(times), "a trail must read in time order"

    index = next(i for i, p in enumerate(trail.points) if p.is_subject)
    assert 0 < index < len(trail.points) - 1, "the subject should sit between past and future"


def test_candidates_below_the_threshold_are_dropped():
    """0.75 is deliberately high: a missed link loses a segment, a wrong one
    puts an innocent person at an incident."""
    trail = build_trail(
        subject_sighting_id=uuid.uuid4(),
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[candidate(5, 0.95), candidate(6, 0.40)],
        threshold=0.75,
    )
    assert len(trail.points) == 2  # the 0.95 match, plus the subject


def test_every_point_carries_the_score_that_put_it_there():
    """A 0.76 link and a 0.98 link are different claims and an operator is owed
    the difference."""
    trail = build_trail(
        subject_sighting_id=uuid.uuid4(),
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[candidate(5, 0.76), candidate(6, 0.98)],
    )
    assert sorted(p.score for p in trail.points if not p.is_subject) == [0.76, 0.98]


def test_cameras_are_listed_in_order_of_first_appearance():
    a, b = uuid.uuid4(), uuid.uuid4()
    trail = build_trail(
        subject_sighting_id=uuid.uuid4(),
        subject_camera_id=a,
        subject_ts=NOW,
        candidates=[candidate(10, 0.9, camera=b), candidate(20, 0.9, camera=a)],
    )
    assert trail.cameras == [a, b]


# ── FR-M04-06: blind spots ────────────────────────────────────────────────────


def test_a_long_gap_is_marked_as_a_blind_spot():
    """**"We were not watching", not "they were not moving."** Without the
    marker a twelve-minute hole reads as a person standing still, which the
    system has no basis to claim."""
    trail = build_trail(
        subject_sighting_id=uuid.uuid4(),
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[candidate(12, 0.9), candidate(11.5, 0.9)],
    )
    assert len(trail.blind_spots) == 1
    assert trail.blind_spots[0].duration > timedelta(minutes=2)


def test_a_continuous_walk_has_no_blind_spots():
    points = build_trail(
        subject_sighting_id=uuid.uuid4(),
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[candidate(m, 0.9) for m in (1, 2, 3)],
    )
    assert points.blind_spots == []


def test_the_blind_spot_threshold_is_the_requirement():
    a = candidate(0, 1.0)
    from app.pipeline.reid.trail import TrailPoint

    early = TrailPoint(a.sighting_id, a.camera_id, NOW - timedelta(minutes=3), 0.9)
    late = TrailPoint(a.sighting_id, a.camera_id, NOW, 0.9)
    assert find_blind_spots([early, late], threshold=timedelta(minutes=2))
    assert not find_blind_spots([early, late], threshold=timedelta(minutes=5))


# ── O-12: the narrator's trail summary ────────────────────────────────────────


def test_an_empty_trail_says_so_plainly():
    """FR-M12-03's narrator may not query anything, so whatever is said about
    movement is said here — including that there is nothing to say."""
    trail = build_trail(
        subject_sighting_id=uuid.uuid4(),
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[],
    )
    assert "No matching sightings" in trail.summary()


def test_the_summary_mentions_gaps_when_there_are_any():
    trail = build_trail(
        subject_sighting_id=uuid.uuid4(),
        subject_camera_id=uuid.uuid4(),
        subject_ts=NOW,
        candidates=[candidate(20, 0.9), candidate(19.5, 0.9)],
    )
    assert "no coverage" in trail.summary()


# ── FR-M04-03: the index, against the real Redis ──────────────────────────────


@pytest.fixture
async def index():
    """Its own Redis client, not the app's — and it cleans up after itself.

    `get_redis()` returns a singleton initialised by the API's lifespan hook,
    which never runs in a test process — the first draft used it and every
    index test errored with "Redis not initialised".

    **The teardown was missing until 2026-09-20.** Keys were left to their
    30-minute TTL, so a run ended with a dozen `reid:*` entries in the estate's
    Redis. Harmless on its own — the camera ids are random, so nothing could
    collide — but it is the same class of bug as the Postgres rows this suite
    was found accumulating, and "it expires eventually" is not a teardown.

    Only the cameras and sightings this test actually indexed are cleared,
    recorded through `add`. Deleting every `reid:*` key from a fixture would be
    a fixture that empties production state, which is worse than the leak.

    **Sighting ids are recorded as well as cameras, and that is not belt and
    braces.** A first version enumerated the index sorted set and deleted the
    vectors it named, which missed exactly one key — the entry
    `test_an_aged_out_entry_is_dropped` deliberately trims out of the set. Its
    vector is then unreachable from the index while keeping its own TTL, so a
    teardown reading the set alone cannot see it. That is correct product
    behaviour (`add` gives every vector the same expiry horizon as the set, so
    the two go together) and an incomplete teardown.
    """
    import redis.asyncio as aioredis

    from app.core.config import settings
    from app.pipeline.reid.index import INDEX_KEY, VECTOR_KEY

    client = aioredis.from_url(settings.REDIS_URL)
    idx = EmbeddingIndex(client, ttl=timedelta(minutes=30))

    cameras: set[uuid.UUID] = set()
    sightings: set[uuid.UUID] = set()
    original = idx.add

    async def recording_add(*, sighting_id, camera_id, ts, vector):
        cameras.add(camera_id)
        sightings.add(sighting_id)
        return await original(
            sighting_id=sighting_id, camera_id=camera_id, ts=ts, vector=vector
        )

    idx.add = recording_add
    try:
        yield idx
    finally:
        keys = [INDEX_KEY.format(camera_id=c) for c in cameras]
        keys += [VECTOR_KEY.format(sighting_id=s) for s in sightings]
        if keys:
            await client.delete(*keys)
        await client.aclose()


@pytest.mark.asyncio
async def test_an_embedding_can_be_stored_and_found_again(index):
    camera, sighting = uuid.uuid4(), uuid.uuid4()
    vector = unit(1)
    await index.add(sighting_id=sighting, camera_id=camera, ts=NOW, vector=vector)

    found = await index.search(vector, within=timedelta(minutes=30), now=NOW, cameras=[camera])
    assert [c.sighting_id for c in found] == [sighting]
    assert found[0].score == pytest.approx(1.0, abs=1e-5)


@pytest.mark.asyncio
async def test_an_unrelated_person_does_not_match(index):
    camera = uuid.uuid4()
    await index.add(sighting_id=uuid.uuid4(), camera_id=camera, ts=NOW, vector=unit(2))

    found = await index.search(unit(99), within=timedelta(minutes=30), now=NOW, cameras=[camera])
    assert found == [], "two unrelated embeddings should not clear 0.75"


@pytest.mark.asyncio
async def test_the_search_spans_cameras(index):
    """FR-M04-04's *"across all cameras"* — the whole point of Re-ID."""
    a, b = uuid.uuid4(), uuid.uuid4()
    vector = unit(3)
    await index.add(sighting_id=uuid.uuid4(), camera_id=a, ts=NOW, vector=vector)
    await index.add(sighting_id=uuid.uuid4(), camera_id=b, ts=NOW, vector=vector)

    found = await index.search(vector, within=timedelta(minutes=30), now=NOW, cameras=[a, b])
    assert {c.camera_id for c in found} == {a, b}


@pytest.mark.asyncio
async def test_sightings_outside_the_window_are_not_returned(index):
    camera = uuid.uuid4()
    vector = unit(4)
    await index.add(
        sighting_id=uuid.uuid4(), camera_id=camera, ts=NOW - timedelta(hours=2), vector=vector
    )
    found = await index.search(vector, within=timedelta(minutes=30), now=NOW, cameras=[camera])
    assert found == []


@pytest.mark.asyncio
async def test_the_index_is_trimmed_on_write_not_by_a_sweep(index):
    """**The failure this prevents.** Redis `TTL` expires the vector keys and
    leaves their ids in the sorted set, so without a trim the index grows
    forever while the vectors behind it vanish — a search that finds a thousand
    candidates and can load two.
    """
    camera = uuid.uuid4()
    await index.add(
        sighting_id=uuid.uuid4(), camera_id=camera, ts=NOW - timedelta(hours=3), vector=unit(5)
    )
    # A later write carries the cutoff past the old entry.
    await index.add(sighting_id=uuid.uuid4(), camera_id=camera, ts=NOW, vector=unit(6))

    assert await index.size(camera) == 1, "the aged-out id should have left the index"


@pytest.mark.asyncio
async def test_a_wrong_sized_vector_is_refused(index):
    """Silently indexing a 64-D vector would produce a matrix multiply that
    fails much later, in a search, on a different request.

    **Matched against `EMBEDDING_DIM`, not a literal.** This read
    `match="128"` and would have gone on passing for the wrong reason when the
    width changed to 512 — the error message would still contain a number, and
    `ValueError` would still be raised. A test that cannot tell which width it
    is guarding is not guarding one.
    """
    from app.pipeline.reid.embedder import EMBEDDING_DIM

    with pytest.raises(ValueError, match=str(EMBEDDING_DIM)):
        await index.add(
            sighting_id=uuid.uuid4(),
            camera_id=uuid.uuid4(),
            ts=NOW,
            vector=np.zeros(64, dtype=np.float32),
        )

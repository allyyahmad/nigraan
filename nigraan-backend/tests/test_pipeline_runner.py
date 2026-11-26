"""M03 as a running service — task 3.5.

The runner's job is deciding *when* to do things, so that is what is tested
here: which frames get evaluated, which matches get published, what a config
change reaches, and what a shutdown flushes. The pieces it drives — the
cascade, the rule engine, the publisher — are tested in their own files, and
re-asserting their behaviour through the runner would only make this file fail
for reasons that have nothing to do with orchestration.

Fakes throughout, so nothing here needs Postgres, Redis or a camera. The
integration proof is the pipeline container publishing a real Intrusion, which
`DEMO_SCRIPT.md` walks through.
"""

from __future__ import annotations

import asyncio
import itertools
import time
import uuid
from contextlib import asynccontextmanager
from types import SimpleNamespace

import numpy as np
import pytest

from app.core.config import settings
from app.models.incident import IncidentPriority
from app.models.metrics import GatekeeperStage
from app.pipeline.gatekeeper.bouncer2_person import PersonDetection
from app.pipeline.gatekeeper.cascade import CascadeResult
from app.pipeline.runner import (
    CameraPipeline,
    PipelineRunner,
    ZoneBinding,
)
from app.pipeline.zones.rule_engine import BoundingBox, ZoneRuleEngine

pytestmark = pytest.mark.asyncio

SQUARE = [[0.25, 0.25], [0.75, 0.25], [0.75, 0.75], [0.25, 0.75]]
ALWAYS = [{"days": list(range(7)), "start_time": "00:00", "end_time": "23:59"}]


def zone_row(camera_id, *, polygon=SQUARE, name="Gate"):
    return SimpleNamespace(
        zone_id=uuid.uuid4(),
        name=name,
        camera_id=camera_id,
        polygon=polygon,
        active_schedule=ALWAYS,
        default_priority=IncidentPriority.MEDIUM,
        is_guard_zone=False,
    )


def camera_row(*, name="cam", frame_skip=1, camera_id=None):
    return SimpleNamespace(
        camera_id=camera_id or uuid.uuid4(),
        name=name,
        # The legacy plaintext form, so these tests need no encryption key.
        # `decrypt_url` accepts it and warns, which is the migration path.
        rtsp_url_encrypted="enc::rtsp://fake/cam",
        # No sub-stream (FR-M02-03), as a camera added without one has.
        rtsp_substream_url_encrypted=None,
        prefer_substream=False,
        frame_skip=frame_skip,
        is_active=True,
    )


def binding_for(camera_id, zones):
    return ZoneBinding(
        engine=ZoneRuleEngine(zones),
        by_camera={camera_id: {z.zone_id for z in zones}},
    )


def person_at(x, y, w=0.10, h=0.30) -> PersonDetection:
    """A person-shaped box whose **feet** are at (x, y)."""
    return PersonDetection(box=BoundingBox(x - w / 2, y - h, x + w / 2, y), confidence=0.9)


def a_frame(sequence=1, fps=10.0):
    """A frame from a `fps` camera: capture times advance with the sequence,
    as the reader's do, so `PIPELINE_MAX_FPS` sees real gaps between them."""
    return SimpleNamespace(
        image=np.zeros((360, 640, 3), dtype=np.uint8),
        captured_at=sequence / fps,
        sequence=sequence,
    )


@pytest.fixture
def published(monkeypatch):
    """Records what the runner would publish, without a Redis or a stream."""
    calls: list[dict] = []

    async def fake_publish(redis, **kwargs):
        calls.append(kwargs)
        return "1-1"

    monkeypatch.setattr("app.pipeline.runner.publish_zone_event", fake_publish)
    return calls


def pipeline_with(result: CascadeResult, zones, *, shadow=False, camera=None):
    """A `CameraPipeline` whose gatekeeper returns a fixed verdict.

    The cascade is swapped rather than fed frames: what this file tests is what
    the runner does with a verdict, and driving OpenCV to produce a specific one
    would make the test about MOG2's tuning.
    """
    camera = camera or camera_row()
    binding = binding_for(camera.camera_id, zones)
    pipeline = CameraPipeline(
        camera,
        redis=object(),
        person_detector=SimpleNamespace(impl_name="fake", detect=lambda f: []),
        binding=binding,
        shadow_mode=shadow,
    )
    pipeline._gatekeeper = SimpleNamespace(process=lambda frame: result)
    return pipeline


# -- what reaches the zone engine --------------------------------------------


async def test_a_person_in_an_armed_zone_publishes_an_intrusion(published):
    camera = camera_row()
    zones = [zone_row(camera.camera_id)]
    pipeline = pipeline_with(
        CascadeResult(stopped_at=None, people=[person_at(0.5, 0.5)]), zones, camera=camera
    )
    await pipeline._process(a_frame())

    assert len(published) == 1
    assert published[0]["camera_id"] == camera.camera_id
    assert published[0]["match"].zone_id == zones[0].zone_id


async def test_a_person_outside_every_zone_publishes_nothing(published):
    camera = camera_row()
    pipeline = pipeline_with(
        CascadeResult(stopped_at=None, people=[person_at(0.05, 0.05)]),
        [zone_row(camera.camera_id)],
        camera=camera,
    )
    await pipeline._process(a_frame())
    assert published == []


async def test_a_frame_the_chaos_gate_dropped_still_raises_an_intrusion(published):
    """**The load-bearing claim of the whole cascade.** Bouncer 3 gates Tier-1,
    not the zone rules: somebody walking *calmly* into a restricted area is the
    likeliest intrusion there is, and gating it on a chaos score would raise
    nothing (BDR-003, FR-M03-08).
    """
    camera = camera_row()
    pipeline = pipeline_with(
        CascadeResult(stopped_at=GatekeeperStage.CHAOS, people=[person_at(0.5, 0.5)]),
        [zone_row(camera.camera_id)],
        camera=camera,
    )
    await pipeline._process(a_frame())
    assert len(published) == 1, "a calm intruder raised nothing"


async def test_a_frame_stopped_before_the_person_stage_evaluates_no_zones(published):
    camera = camera_row()
    pipeline = pipeline_with(
        CascadeResult(stopped_at=GatekeeperStage.MOTION),
        [zone_row(camera.camera_id)],
        camera=camera,
    )
    await pipeline._process(a_frame())
    assert published == []


async def test_a_camera_with_no_zones_does_not_evaluate(published):
    """Every camera runs the cascade; only some have polygons."""
    camera = camera_row()
    pipeline = pipeline_with(
        CascadeResult(stopped_at=None, people=[person_at(0.5, 0.5)]), [], camera=camera
    )
    await pipeline._process(a_frame())
    assert published == []


async def test_another_cameras_zones_are_never_evaluated(published):
    """A polygon is in *one* camera's normalised frame. Testing it against
    another's would fire on coordinates that mean nothing there — and both
    cameras would report intrusions in a zone only one can see."""
    mine = camera_row()
    theirs = camera_row()
    both = ZoneBinding(
        engine=ZoneRuleEngine([zone_row(mine.camera_id), zone_row(theirs.camera_id)]),
        by_camera={},  # neither camera is bound
    )
    pipeline = CameraPipeline(
        mine,
        redis=object(),
        person_detector=SimpleNamespace(impl_name="fake", detect=lambda f: []),
        binding=both,
    )
    pipeline._gatekeeper = SimpleNamespace(
        process=lambda f: CascadeResult(stopped_at=None, people=[person_at(0.5, 0.5)])
    )
    await pipeline._process(a_frame())
    assert published == []


async def test_shadow_mode_evaluates_everything_and_publishes_nothing(published):
    """FR-M03-17 / FR-M10-07: a candidate configuration measured on live
    footage without one alert reaching an operator."""
    camera = camera_row()
    pipeline = pipeline_with(
        CascadeResult(stopped_at=None, people=[person_at(0.5, 0.5)]),
        [zone_row(camera.camera_id)],
        shadow=True,
        camera=camera,
    )
    await pipeline._process(a_frame())

    assert published == []
    assert pipeline.counters.snapshot(), "shadow mode recorded no counters either"


async def test_every_processed_frame_is_counted(published):
    camera = camera_row()
    pipeline = pipeline_with(CascadeResult(stopped_at=GatekeeperStage.MOTION), [], camera=camera)
    for i in range(5):
        await pipeline._process(a_frame(i))
    assert pipeline.counters.snapshot()[GatekeeperStage.FRAME_SKIP] == (5, 5)


async def test_shadow_counters_are_flagged(published):
    camera = camera_row()
    pipeline = pipeline_with(
        CascadeResult(stopped_at=GatekeeperStage.MOTION), [], shadow=True, camera=camera
    )
    await pipeline._process(a_frame())
    assert all(row.shadow_mode is True for row in pipeline.counters.drain())


# -- the loop ----------------------------------------------------------------


async def test_a_repeated_frame_is_not_reprocessed():
    """**Why `Frame.sequence` exists.** The reader overwrites a single slot, so
    a loop polling faster than the camera would feed the same frame in again and
    again — teaching MOG2 the scene is static and making optical flow read
    exactly zero. Both gates would fall silent on a busy camera.
    """
    camera = camera_row()
    pipeline = pipeline_with(CascadeResult(stopped_at=GatekeeperStage.MOTION), [], camera=camera)

    frames = [a_frame(1), a_frame(1), a_frame(1), a_frame(2)]
    pipeline._reader = SimpleNamespace(
        latest=lambda: frames.pop(0) if frames else None,
        start=lambda: None,
        stop=lambda *a: None,
    )

    task = asyncio.create_task(pipeline._loop())
    await asyncio.sleep(0.15)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    seen = pipeline.counters.snapshot()[GatekeeperStage.FRAME_SKIP][0]
    assert seen == 2, f"processed {seen} frames from 2 distinct ones"


async def test_the_loop_takes_at_most_max_fps(monkeypatch):
    """A 30 fps camera capped at 15 has every second frame processed, not all
    thirty: the models resample to 10 and 8 fps, and each frame processed costs
    three thread hand-offs whether a model keeps it or not."""
    monkeypatch.setattr(settings, "PIPELINE_MAX_FPS", 15.0)
    camera = camera_row()
    pipeline = pipeline_with(CascadeResult(stopped_at=GatekeeperStage.MOTION), [], camera=camera)

    frames = [a_frame(n, fps=30.0) for n in range(1, 31)]  # one second
    pipeline._reader = SimpleNamespace(
        latest=lambda: frames.pop(0) if frames else None,
        start=lambda: None,
        stop=lambda *a: None,
    )

    task = asyncio.create_task(pipeline._loop())
    deadline = time.monotonic() + 5.0
    while frames and time.monotonic() < deadline:  # noqa: ASYNC110
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    seen = pipeline.counters.snapshot()[GatekeeperStage.FRAME_SKIP][0]
    assert seen == 15, f"processed {seen} of 30 frames at a 15 fps cap"


async def test_a_failing_frame_does_not_end_the_camera(caplog):
    """A pipeline that dies on one bad frame stops surveilling a place, and
    says so only in a log line nobody is reading at 3 a.m."""
    camera = camera_row()
    pipeline = pipeline_with(CascadeResult(stopped_at=None), [], camera=camera)

    calls = {"n": 0}

    def explode(frame):
        calls["n"] += 1
        raise ValueError("bad frame")

    pipeline._gatekeeper = SimpleNamespace(process=explode)
    # **`count`, not `iter(range(...))`.** The loop under test is unbounded, so
    # a bounded source of frames is a race against the host's speed: a fast CI
    # runner drained all 99 inside the sleep below, and `next()` then raised
    # `StopIteration` *inside a coroutine* — which Python re-raises as
    # `RuntimeError: coroutine raised StopIteration`. It passed on a slower
    # machine, which is the worst way for a test to be wrong.
    counter = itertools.count(1)
    pipeline._reader = SimpleNamespace(
        latest=lambda: a_frame(next(counter)), start=lambda: None, stop=lambda *a: None
    )

    # **Polled, not slept.** The property is "the loop survives a failure", and
    # a fixed 0.1 s sleep asserts a *rate* instead: it needs the loop scheduled
    # twice inside that window, which a saturated host does not guarantee. It
    # failed in a full-suite run and passed in isolation on the same machine
    # (drift item D41). Waiting for the condition tests the same thing and is
    # not a race.
    task = asyncio.create_task(pipeline._loop())
    deadline = time.monotonic() + 5.0
    # ASYNC110 suggests an `asyncio.Event`, which is wrong here: `explode` runs
    # in a worker thread (`_loop` calls the gatekeeper through `to_thread`), and
    # `Event.set` is not thread-safe across that boundary.
    while calls["n"] <= 1 and time.monotonic() < deadline:  # noqa: ASYNC110
        await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert calls["n"] > 1, "the loop stopped after the first failure"


# -- hot reload --------------------------------------------------------------


def fake_session_factory(zones=(), cameras=()):
    """A session whose two queries answer with fixed rows.

    Discriminates on the selected entity rather than on call order, so a test
    reading zones twice does not silently get cameras the second time.
    """

    class Result:
        def __init__(self, rows):
            self._rows = rows

        def scalars(self):
            return self

        def all(self):
            return list(self._rows)

    class Session:
        async def execute(self, statement):
            sql = str(statement)
            if "FROM cameras" in sql:
                return Result(cameras)
            if "camera_id IS NULL" in sql:
                return Result([])  # the orphan-zone warning query
            return Result([z for z in zones if z.camera_id is not None])

    @asynccontextmanager
    async def factory():
        yield Session()

    return lambda: factory()


async def test_reloading_zones_rebinds_every_running_camera():
    """FR-M13-04: a zone saved in the dashboard reaches a running pipeline
    without a restart. If a reload built a new binding and left the pipelines
    holding the old one, the whole hot-reload claim would be false while every
    log line said the reload succeeded."""
    camera = camera_row()
    runner = PipelineRunner(object())
    pipeline = pipeline_with(CascadeResult(stopped_at=None), [], camera=camera)
    runner._pipelines = {camera.camera_id: pipeline}

    new_zones = [zone_row(camera.camera_id)]
    runner._session_factory = fake_session_factory(zones=new_zones)
    await runner.reload_zones()

    assert pipeline._binding is runner._binding
    assert len(pipeline._binding.engine) == 1


async def test_the_binding_is_swapped_as_one_object():
    """Replacing the engine and the camera map in two steps would leave a window
    where a camera's zone ids name polygons the engine no longer holds — briefly
    evaluating nothing, silently."""
    camera_id = uuid.uuid4()
    zones = [zone_row(camera_id)]
    binding = binding_for(camera_id, zones)
    assert binding.for_camera(camera_id) == {zones[0].zone_id}
    assert binding.for_camera(uuid.uuid4()) == set()


async def test_an_unbound_zone_is_not_evaluated_against_every_camera():
    binding = ZoneBinding(engine=ZoneRuleEngine([]), by_camera={})
    assert binding.for_camera(uuid.uuid4()) == set()


# -- shutdown ----------------------------------------------------------------


async def test_stopping_flushes_the_final_bucket():
    """A clean shutdown is exactly the window a demo ends in, and losing the
    last bucket means the funnel chart is missing the part somebody watched."""
    camera = camera_row()
    runner = PipelineRunner(object())
    pipeline = pipeline_with(CascadeResult(stopped_at=GatekeeperStage.MOTION), [], camera=camera)
    for i in range(3):
        await pipeline._process(a_frame(i))

    async def noop_stop():
        return None

    pipeline.stop = noop_stop
    runner._pipelines = {camera.camera_id: pipeline}

    written: list = []

    async def capture_write():
        written.extend(row for p in runner._pipelines.values() for row in p.counters.drain())

    runner._write_metrics = capture_write
    await runner.stop()

    assert written, "shutdown flushed nothing"
    assert runner._pipelines == {}


# -- Re-ID beside the frame loop ---------------------------------------------


class SlowRecorder:
    """Tracks synchronously and records until released, like a loaded host."""

    def __init__(self):
        self.tracked = 0
        self.recordings = 0
        self.release = asyncio.Event()

    def track(self, boxes, *, at):
        self.tracked += 1
        return ["due"]

    async def record(self, frame, due, *, at):
        self.recordings += 1
        await self.release.wait()
        return []


async def test_a_slow_sighting_does_not_hold_the_next_frame(published):
    """Awaited inline, recording a sighting held the camera's next frame for
    1.5-26 s in the demo and reset Tier-2's clip. The frame must finish while
    the recording is still running, and the tracker must still see the next
    frame, which records nothing until the first recording is done."""
    camera = camera_row()
    pipeline = pipeline_with(
        CascadeResult(stopped_at=None, people=[person_at(0.5, 0.5)]), [], camera=camera
    )
    recorder = SlowRecorder()
    pipeline._recorder = recorder

    await asyncio.wait_for(pipeline._process(a_frame(1)), timeout=1.0)
    await asyncio.sleep(0)  # let the recording start
    await asyncio.wait_for(pipeline._process(a_frame(2)), timeout=1.0)

    assert recorder.tracked == 2
    assert recorder.recordings == 1
    recorder.release.set()
    await pipeline._reid_task

"""The three-stage gatekeeper and its funnel — FR-M03-02, FR-M10-03, tasks 3.4/3.8.

The gatekeeper is the CPU-viability argument (SC-2, SC-3): it discards 90 %+ of
frames before anything expensive runs. Two things are worth defending here.

**The chaos score is tested against hand-built flow fields**, not against
whatever Farneback happens to produce for a synthetic clip. Parallel flow,
opposed flow, still — the cases that define what "chaos" means. A test that fed
video through OpenCV and asserted the number came out above a threshold would be
testing OpenCV and a fixture, not the scoring.

**The funnel arithmetic is tested for the mistake that makes it useless.** A
frame stopped at `PERSON` reached three stages and passed two. Recording only
the stage that stopped it gives every stage a `frames_in` of its own drops, and
a chart reading as though nothing ever passed anything — which looks like a
working funnel.

No stack: this is arithmetic, OpenCV on tiny arrays, and no model.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.models.metrics import GatekeeperStage
from app.pipeline.gatekeeper.bouncer1_motion import (
    MOG2Bouncer,
    MotionGateConfig,
    MotionVerdict,
    classify_motion,
    motion_ratio,
)
from app.pipeline.gatekeeper.bouncer2_person import (
    NMS_IOU_THRESHOLD,
    PERSON_CLASS_ID,
    NoPersonDetector,
    PersonDetection,
    PersonDetector,
    decode_predictions,
    person_decision,
    suppress_overlaps,
)
from app.pipeline.gatekeeper.bouncer3_chaos import ChaosGateConfig, chaos_score
from app.pipeline.gatekeeper.cascade import CASCADE_ORDER, CascadeResult, Gatekeeper
from app.pipeline.gatekeeper.metrics import GatekeeperCounters, bucket_for
from app.pipeline.zones.rule_engine import BoundingBox

rng = np.random.default_rng(20260906)


# ── Bouncer 1: the band ───────────────────────────────────────────────────────


def test_motion_ratio_is_a_fraction():
    assert motion_ratio(0, 100) == 0.0
    assert motion_ratio(50, 100) == 0.5
    assert motion_ratio(100, 100) == 1.0


def test_motion_ratio_survives_a_zero_sized_frame():
    assert motion_ratio(10, 0) == 0.0


@pytest.mark.parametrize(
    "ratio,verdict",
    [
        (0.00, MotionVerdict.STILL),
        (0.019, MotionVerdict.STILL),
        (0.02, MotionVerdict.MOTION),
        (0.30, MotionVerdict.MOTION),
        (0.60, MotionVerdict.MOTION),
        (0.61, MotionVerdict.SCENE_CHANGE),
        (1.00, MotionVerdict.SCENE_CHANGE),
    ],
)
def test_the_band_matches_the_requirement(ratio, verdict):
    """FR-M03-02: 2 %-60 %, inclusive at both ends."""
    assert classify_motion(ratio, MotionGateConfig()) is verdict


def test_the_ceiling_is_not_an_afterthought():
    """**The half people forget.** Above 60 % it is the *camera* that moved —
    somebody knocked it, the exposure jumped, the stream glitched. Without a
    ceiling, a camera being repositioned floods the pipeline with frames that
    are entirely 'motion'."""
    assert classify_motion(0.95, MotionGateConfig()) is MotionVerdict.SCENE_CHANGE


def test_a_cold_background_model_passes_frames():
    """MOG2 calls everything foreground until it has seen the scene. Passing is
    the recall-biased choice (FR-M03-13) — later stages still look, and the
    warm-up is three seconds."""
    gate = MOG2Bouncer(MotionGateConfig(warmup_frames=30))
    still = np.full((360, 640, 3), 120, dtype=np.uint8)
    verdict, _ = gate.evaluate(still)
    assert verdict is MotionVerdict.MOTION
    assert gate.is_warm is False


def test_a_warm_gate_rejects_a_still_scene():
    gate = MOG2Bouncer(MotionGateConfig(warmup_frames=5))
    still = np.full((360, 640, 3), 120, dtype=np.uint8)
    for _ in range(40):
        gate.evaluate(still)
    verdict, ratio = gate.evaluate(still)
    assert verdict is MotionVerdict.STILL, f"ratio {ratio}"


def test_a_reset_makes_the_gate_cold_again():
    gate = MOG2Bouncer(MotionGateConfig(warmup_frames=5))
    for _ in range(10):
        gate.evaluate(np.full((360, 640, 3), 120, dtype=np.uint8))
    assert gate.is_warm
    gate.reset()
    assert not gate.is_warm


# ── Bouncer 2: the threshold, and the honest fallback ─────────────────────────


def test_person_decision_uses_the_strongest_detection():
    assert person_decision([0.1, 0.9, 0.3], 0.25) == (True, 0.9)
    assert person_decision([0.1, 0.2], 0.25) == (False, 0.2)
    assert person_decision([], 0.25) == (False, 0.0)


def test_the_threshold_boundary_is_inclusive():
    assert person_decision([0.25], 0.25)[0] is True


def test_the_fallback_detects_nobody():
    """**Closing the gate, not opening it** — the opposite of every other
    recall-biased default here, and deliberately so. This feeds the zone rule
    engine, which has no later stage: a fabricated box becomes an Intrusion
    with a guard dispatched to nobody."""
    detector = NoPersonDetector()
    assert detector.detect(np.zeros((360, 640, 3), dtype=np.uint8)) == []


def test_the_fallback_satisfies_the_protocol():
    """If it stops conforming, swapping the real detector in stops being a
    config change."""
    assert isinstance(NoPersonDetector(), PersonDetector)


# ── Bouncer 3: what "chaos" actually means ────────────────────────────────────


def flow_field(magnitude: float, angles: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return np.full(angles.shape, magnitude, dtype=np.float32), angles.astype(np.float32)


def test_a_still_scene_scores_zero():
    mags, angs = flow_field(0.0, np.zeros((32, 32)))
    assert chaos_score(mags, angs, ChaosGateConfig()) == 0.0


def test_parallel_flow_scores_near_zero_however_fast():
    """**A bus driving past is not a fight.** Every vector agrees, so the
    incoherence term collapses the score regardless of speed — which is exactly
    what a mean-magnitude-only score gets wrong."""
    mags, angs = flow_field(20.0, np.full((32, 32), np.pi / 4))
    assert chaos_score(mags, angs, ChaosGateConfig()) < 0.01


def test_opposed_flow_scores_high():
    """Vectors disagreeing is the signal: a scuffle, not a crowd walking."""
    angles = np.zeros((32, 32))
    angles[:16] = 0.0
    angles[16:] = np.pi
    mags, angs = flow_field(8.0, angles)
    assert chaos_score(mags, angs, ChaosGateConfig()) > 0.3


def test_chaotic_flow_beats_parallel_flow_at_the_same_speed():
    """The discrimination the stage exists for, with speed held constant."""
    config = ChaosGateConfig()
    speed = 6.0
    parallel = chaos_score(*flow_field(speed, np.full((32, 32), 1.0)), config)
    chaotic = chaos_score(*flow_field(speed, rng.uniform(0, 2 * np.pi, size=(32, 32))), config)
    assert parallel < 0.01
    assert chaotic > 0.4, "randomly-directed flow did not read as chaotic"


def test_slow_noise_is_not_chaos():
    """**Sensor noise has no consistent direction**, so counting it would make a
    still scene look maximally chaotic. Below `min_magnitude` it is ignored."""
    config = ChaosGateConfig(min_magnitude=0.5)
    mags, angs = flow_field(0.2, rng.uniform(0, 2 * np.pi, size=(32, 32)))
    assert chaos_score(mags, angs, config) == 0.0


def test_the_score_stays_in_range():
    config = ChaosGateConfig()
    for magnitude in (0.0, 1.0, 50.0, 500.0):
        score = chaos_score(*flow_field(magnitude, rng.uniform(0, 2 * np.pi, (16, 16))), config)
        assert 0.0 <= score <= 1.0, f"{magnitude} gave {score}"


def test_angles_are_averaged_as_vectors_not_numbers():
    """359° and 1° average to 180° arithmetically — the exact opposite of the
    truth. Two nearly-parallel directions must read as coherent."""
    angles = np.zeros((32, 32))
    angles[:16] = np.deg2rad(359)
    angles[16:] = np.deg2rad(1)
    mags, angs = flow_field(8.0, angles)
    assert chaos_score(mags, angs, ChaosGateConfig()) < 0.05


# ── The cascade ───────────────────────────────────────────────────────────────


class _FakeDetector:
    """A detector that returns whatever the test wants, so the cascade's
    ordering can be exercised without a model."""

    impl_name = "fake"

    def __init__(self, people: list[PersonDetection] | None = None) -> None:
        self._people = people or []
        self.calls = 0

    def detect(self, frame):  # noqa: ARG002
        self.calls += 1
        return list(self._people)


def a_person(x=0.5, y=0.6) -> PersonDetection:
    return PersonDetection(box=BoundingBox(x - 0.05, y - 0.25, x + 0.05, y), confidence=0.8)


def noisy_frame(seed=0) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, 256, (360, 640, 3), dtype=np.uint8)


def test_frame_skip_stops_frames_before_anything_runs():
    detector = _FakeDetector([a_person()])
    gate = Gatekeeper(detector, frame_skip=3)
    results = [gate.process(noisy_frame(i)) for i in range(6)]

    skipped = [r for r in results if r.stopped_at is GatekeeperStage.FRAME_SKIP]
    assert len(skipped) == 4, "stride 3 should look at 1 frame in 3"
    assert detector.calls <= 2, "a skipped frame reached the person detector"


def test_a_still_scene_never_reaches_the_person_detector():
    """The ordering that makes the CPU budget work: the expensive stage sees
    only what the cheap one passed."""
    detector = _FakeDetector([a_person()])
    gate = Gatekeeper(detector, frame_skip=1, motion_config=MotionGateConfig(warmup_frames=2))
    still = np.full((360, 640, 3), 100, dtype=np.uint8)
    for _ in range(30):
        gate.process(still)

    before = detector.calls
    for _ in range(10):
        result = gate.process(still)
        assert result.stopped_at is GatekeeperStage.MOTION
    assert detector.calls == before


def test_no_person_stops_the_frame_at_bouncer_two():
    gate = Gatekeeper(_FakeDetector([]), frame_skip=1)
    result = gate.process(noisy_frame(1))
    assert result.stopped_at is GatekeeperStage.PERSON
    assert result.people == []


def test_people_are_carried_even_when_a_later_stage_drops_the_frame():
    """**The exception that makes Intrusion work.** Bouncer 3 gates Tier-1, not
    the zone rules: somebody walking *calmly* into a restricted area is the most
    likely intrusion there is, and gating it behind a chaos score would raise
    nothing (BDR-003, FR-M03-08).
    """
    person = a_person()
    gate = Gatekeeper(
        _FakeDetector([person]), frame_skip=1, chaos_config=ChaosGateConfig(threshold=2.0)
    )
    gate.process(noisy_frame(2))
    result = gate.process(noisy_frame(3))

    assert result.stopped_at is GatekeeperStage.CHAOS, "the chaos gate should have closed"
    assert result.people == [person], "the zone engine lost its input"
    assert result.reached_tier1 is False


def test_a_frame_clearing_every_stage_reaches_tier1():
    gate = Gatekeeper(
        _FakeDetector([a_person()]), frame_skip=1, chaos_config=ChaosGateConfig(threshold=0.0)
    )
    gate.process(noisy_frame(4))
    result = gate.process(noisy_frame(5))
    assert result.reached_tier1 is True
    assert result.stopped_at is None


def test_a_reset_clears_both_stateful_gates():
    gate = Gatekeeper(_FakeDetector([a_person()]), frame_skip=1)
    for i in range(10):
        gate.process(noisy_frame(i))
    gate.reset()
    # The first frame after a reset is the chaos gate's reference frame, so it
    # cannot have been compared against anything from before the gap.
    result = gate.process(noisy_frame(99))
    assert result.chaos_score == 0.0


# ── The funnel ────────────────────────────────────────────────────────────────


def test_a_frame_counts_in_at_every_stage_it_reached():
    """**The mistake that makes a funnel useless.** Recording only the stage
    that stopped a frame gives each stage a `frames_in` of its own drops, and a
    chart reading as though nothing ever passed anything."""
    counters = GatekeeperCounters(uuid.uuid4())
    counters.record(CascadeResult(stopped_at=GatekeeperStage.PERSON))

    counts = counters.snapshot()
    assert counts[GatekeeperStage.FRAME_SKIP] == (1, 1)
    assert counts[GatekeeperStage.MOTION] == (1, 1)
    assert counts[GatekeeperStage.PERSON] == (1, 0)
    assert GatekeeperStage.CHAOS not in counts, "a stage the frame never reached was counted"


def test_a_frame_reaching_tier1_passes_every_stage():
    counters = GatekeeperCounters(uuid.uuid4())
    counters.record(CascadeResult(stopped_at=None))
    for stage in CASCADE_ORDER:
        assert counters.snapshot()[stage] == (1, 1)


def test_the_funnel_narrows():
    counters = GatekeeperCounters(uuid.uuid4())
    for _ in range(70):
        counters.record(CascadeResult(stopped_at=GatekeeperStage.FRAME_SKIP))
    for _ in range(20):
        counters.record(CascadeResult(stopped_at=GatekeeperStage.MOTION))
    for _ in range(7):
        counters.record(CascadeResult(stopped_at=GatekeeperStage.PERSON))
    for _ in range(2):
        counters.record(CascadeResult(stopped_at=GatekeeperStage.CHAOS))
    counters.record(CascadeResult(stopped_at=None))

    counts = counters.snapshot()
    seen = [counts[s][0] for s in CASCADE_ORDER]
    assert seen == sorted(seen, reverse=True), f"the funnel widened: {seen}"


def test_the_number_sc3_is_measured_on():
    """SC-3: fewer than 10 % of frames reach Tier-2. This is the live counter
    behind that claim, so it has to be the real fraction and not an estimate."""
    counters = GatekeeperCounters(uuid.uuid4())
    for _ in range(95):
        counters.record(CascadeResult(stopped_at=GatekeeperStage.MOTION))
    for _ in range(5):
        counters.record(CascadeResult(stopped_at=None))

    assert counters.reaching_tier1() == pytest.approx(0.05)


def test_an_empty_funnel_does_not_divide_by_zero():
    counters = GatekeeperCounters(uuid.uuid4())
    assert counters.reaching_tier1() == 0.0
    assert counters.pass_rates() == {}


def test_buckets_floor_to_the_window():
    assert bucket_for(datetime(2026, 9, 6, 12, 7, 33, tzinfo=timezone.utc)) == datetime(
        2026, 9, 6, 12, 5, tzinfo=timezone.utc
    )
    assert bucket_for(datetime(2026, 9, 6, 12, 0, 0, tzinfo=timezone.utc)) == datetime(
        2026, 9, 6, 12, 0, tzinfo=timezone.utc
    )


def test_draining_produces_one_row_per_stage_and_starts_a_new_bucket():
    """Batched, not per frame: at ~80 fps across eight cameras a row per frame
    per stage would out-write every other table combined."""
    camera = uuid.uuid4()
    counters = GatekeeperCounters(camera)
    for _ in range(10):
        counters.record(CascadeResult(stopped_at=GatekeeperStage.PERSON))

    later = datetime.now(timezone.utc) + timedelta(minutes=6)
    rows = counters.drain(now=later)

    assert {r.stage for r in rows} == {
        GatekeeperStage.FRAME_SKIP,
        GatekeeperStage.MOTION,
        GatekeeperStage.PERSON,
    }
    assert all(r.camera_id == camera for r in rows)
    assert counters.snapshot() == {}, "draining left counts behind"
    assert counters.bucket_start == bucket_for(later)


def test_shadow_mode_counters_are_marked():
    """FR-M10-07 runs a candidate alongside the live pipeline. Its numbers must
    never be mixed into the live funnel."""
    counters = GatekeeperCounters(uuid.uuid4(), shadow_mode=True)
    counters.record(CascadeResult(stopped_at=None))
    rows = counters.drain()
    assert rows and all(r.shadow_mode is True for r in rows)


# -- Bouncer 2: the decode and its suppression --------------------------------


def yolo_output(rows: list[tuple[float, float, float, float, float]], classes: int = 80):
    """A synthetic `(1, 4 + classes, boxes)` tensor in YOLOv8's own layout.

    Hand-built rather than captured from a model, because `.onnx` is
    `.gitignore`d — a test that needed real weights would fail on a fresh clone,
    which is precisely how the missing NMS survived until a photo was put
    through it.

    Each row is `(cx, cy, w, h, person_score)`; every other class scores zero.
    """
    # 300 anchor slots, not `len(rows)`: a real export is 84 x 8400, and the
    # decode tells channels from anchors by which axis is larger. A tensor with
    # one anchor and 84 channels is not a shape any detector emits, and building
    # tests around it would have forced a heuristic to handle an impossible case.
    tensor = np.zeros((1, 4 + classes, max(300, len(rows))), dtype=np.float32)
    for i, (cx, cy, w, h, score) in enumerate(rows):
        tensor[0, :4, i] = (cx, cy, w, h)
        tensor[0, 4 + PERSON_CLASS_ID, i] = score
    return tensor


def test_suppression_collapses_a_cluster_to_one_box():
    """**The defect this exists for.** YOLOv8's ONNX export carries no NMS, so
    one subject arrives as a cluster of near-identical boxes: measured, 37
    detections for a photo of four people."""
    boxes = [[100, 100, 50, 120], [101, 100, 50, 120], [99, 101, 51, 119]]
    kept = suppress_overlaps(boxes, [0.9, 0.88, 0.85], 0.25)
    assert len(kept) == 1
    assert kept == [0], "suppression must keep the highest-scoring box"


def test_suppression_keeps_boxes_that_barely_overlap():
    """Two people standing near each other are two people."""
    boxes = [[0, 0, 50, 120], [200, 0, 50, 120]]
    assert len(suppress_overlaps(boxes, [0.9, 0.9], 0.25)) == 2


def test_suppression_keeps_people_who_genuinely_overlap():
    """**Why the threshold is 0.7 and not 0.45.** Two guards walking together
    overlap substantially, and merging them loses a person at a stage the zone
    rule engine reads directly — there is no later stage to recover it
    (FR-M03-13, risk R11)."""
    # ~55 % IoU: heavily overlapping, still two subjects.
    boxes = [[0, 0, 100, 200], [0, 60, 100, 200]]
    assert len(suppress_overlaps(boxes, [0.9, 0.88], 0.25, iou_threshold=0.7)) == 2
    # The same pair under a stricter threshold becomes one — the behaviour the
    # chosen value deliberately avoids.
    assert len(suppress_overlaps(boxes, [0.9, 0.88], 0.25, iou_threshold=0.4)) == 1


def test_suppression_handles_nothing():
    assert suppress_overlaps([], [], 0.25) == []


def test_decode_reads_yolos_transposed_layout():
    """`output0` is `(1, 84, 8400)` — classes on axis 1, anchors on axis 2 — so
    it has to be transposed before rows can be read as detections."""
    raw = yolo_output([(320, 400, 64, 160, 0.9)])
    people = decode_predictions(raw, (640, 640), 0.25)
    assert len(people) == 1
    box = people[0].box
    assert box.x1 == pytest.approx((320 - 32) / 640)
    assert box.y2 == pytest.approx((400 + 80) / 640)


def test_decode_normalises_by_the_model_input_not_the_frame():
    """The resize happened before inference, so the frame's own size is
    irrelevant here — and passing it in was dead weight that read as though it
    mattered."""
    raw = yolo_output([(320, 320, 640, 640, 0.9)])
    box = decode_predictions(raw, (640, 640), 0.25)[0].box
    assert (box.x1, box.y1, box.x2, box.y2) == (0.0, 0.0, 1.0, 1.0)


def test_decode_clamps_a_box_that_runs_off_the_frame():
    """A subject at the edge produces a box extending past it. The API refuses
    coordinates outside [0, 1] and the rule engine would test a point that does
    not exist."""
    raw = yolo_output([(10, 10, 200, 200, 0.9)])
    box = decode_predictions(raw, (640, 640), 0.25)[0].box
    assert box.x1 == 0.0 and box.y1 == 0.0
    assert 0.0 <= box.x2 <= 1.0 and 0.0 <= box.y2 <= 1.0


def test_decode_drops_detections_below_the_threshold():
    raw = yolo_output([(320, 320, 64, 160, 0.9), (100, 100, 64, 160, 0.1)])
    assert len(decode_predictions(raw, (640, 640), 0.25)) == 1


def test_decode_ignores_a_box_whose_strongest_class_is_not_person():
    """**A dog scoring 0.3 on "person" must not walk into a restricted zone.**
    The zone rule has no confidence to filter on afterwards (BDR-003)."""
    raw = yolo_output([(320, 320, 64, 160, 0.4)])
    raw[0, 4 + 16, 0] = 0.8  # COCO 16 is `dog`
    assert decode_predictions(raw, (640, 640), 0.25) == []


def test_decode_returns_ground_points_the_rule_engine_can_use():
    """End of the chain: what FR-M03-08 tests against a polygon is the bottom
    centre of the box, and it has to land inside the frame."""
    raw = yolo_output([(320, 480, 64, 160, 0.9)])
    gx, gy = decode_predictions(raw, (640, 640), 0.25)[0].box.ground_point
    assert gx == pytest.approx(0.5)
    assert gy == pytest.approx(560 / 640)
    assert 0.0 <= gx <= 1.0 and 0.0 <= gy <= 1.0


def test_decode_applies_suppression_to_a_cluster():
    """**The end-to-end version of the defect.** `suppress_overlaps` being
    correct is not the same as `decode_predictions` calling it: the first
    version of these tests only fed well-separated boxes, so removing NMS from
    the decode altogether changed no result. Measured on a real photo, that
    omission turned four people into 37 detections.
    """
    cluster = [
        (320, 400, 64, 160, 0.90),
        (321, 400, 64, 160, 0.88),
        (319, 401, 65, 159, 0.86),
        (320, 399, 63, 161, 0.84),
    ]
    people = decode_predictions(yolo_output(cluster), (640, 640), 0.25)
    assert len(people) == 1, f"a cluster of one subject decoded to {len(people)} people"
    assert people[0].confidence == pytest.approx(0.90)


def test_decode_keeps_two_subjects_that_overlap_at_the_default_threshold():
    """Exercises `NMS_IOU_THRESHOLD` itself rather than a value passed in.

    The overlap test above names its threshold explicitly, so tightening the
    default to 0.45 broke nothing — and 0.45 is exactly the value that merges
    two people walking together, which is the loss FR-M03-13 forbids.
    """
    assert NMS_IOU_THRESHOLD == 0.7
    # ~55 % IoU: two subjects, heavily overlapping.
    pair = [(320, 400, 100, 200, 0.90), (320, 460, 100, 200, 0.88)]
    people = decode_predictions(yolo_output(pair), (640, 640), 0.25)
    assert len(people) == 2, "two overlapping people collapsed into one"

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
    NoPersonDetector,
    PersonDetection,
    PersonDetector,
    person_decision,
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

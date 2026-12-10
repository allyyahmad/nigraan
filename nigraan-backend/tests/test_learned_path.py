"""Stages 4 and 5 — Tier-1, the K-of-N window and Tier-2, wired — tasks 5.4/5.5.

**These tests need no trained weights.** The two model classes run through a
real ONNX Runtime session over tiny graphs built here with `onnx.helper`, shaped
like the trained exports — `(N, 3, 224, 224) → 1 logit` and
`(N, 16, 3, 224, 224) → 3 logits` — beside config files in the trained
models' own formats (`preprocessing.json`, `tier2_config.json`). A "screener"
whose logit is the mean of its input and a "classifier" whose logits are the
clip's mean colour are models of nothing; what they prove is the plumbing — the
label mapping, the refusal of `Intrusion`, the uncertain path, the buffers —
because a graph that reads its input back out turns each mistake into a wrong
answer rather than a plausible one.

The trained models themselves, and the training notebooks' reference
preprocessing, are checked in `test_model_parity.py`.

The end-to-end tests run against the real Redis, for the reason
`test_tier1_aggregator.py` gives: the window's properties are Redis's.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import time
import uuid
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest

from app.core.config import settings
from app.models.incident import CrimeClass, IncidentSource
from app.models.metrics import CASCADE_ORDER, FUNNEL_ORDER, GatekeeperStage
from app.pipeline import factory
from app.pipeline.ai_config import AIConfigSnapshot
from app.pipeline.gatekeeper.bouncer2_person import PersonDetection
from app.pipeline.gatekeeper.cascade import CascadeResult
from app.pipeline.gatekeeper.metrics import GatekeeperCounters
from app.pipeline.learned_path import LearnedPath, Tier2Budget, Tier2Outcome, _union_box
from app.pipeline.model_manifest import load_tier1_recipe, load_tier2_config
from app.pipeline.tier1.base import BinaryScreener, HeuristicScreener
from app.pipeline.tier1.binary_screener import OnnxScreener, decode_logit, preprocess_stack
from app.pipeline.tier1.stack import ResampledStackBuilder
from app.pipeline.tier2.base import ModelCrimeClass, ScriptedClassifier, Tier2Classifier
from app.pipeline.tier2.clip_buffer import ClipBuffer, ResampledClipBuffer
from app.pipeline.tier2.videomae import VideoMAEClassifier, window_crop
from app.pipeline.zones.rule_engine import BoundingBox

onnx = pytest.importorskip("onnx")
from onnx import TensorProto, helper  # noqa: E402

NOW = datetime(2026, 10, 29, 10, 0, tzinfo=timezone.utc)

TIER1_CONFIG = {
    "model": "test-tier1",
    "threshold": 0.1,
    "recipe": {
        "target_fps": 10,
        "offsets": [2, 5, 10],
        "gain": 4.0,
        "blur": 3,
        "pre_size": 160,
        "size": 224,
    },
}
TIER2_CONFIG = {
    "model": "test-tier2",
    "classes": ["Fight/Assault", "Robbery", "Shooting"],
    "preprocessing": {
        "extract_fps": 8,
        "num_frames": 16,
        "frame_stride": 2,
        "store_short_side": 256,
        "img_size": 224,
        "mean": [0.485, 0.456, 0.406],
        "std": [0.229, 0.224, 0.225],
        "person_crop": True,
        "crop_margin": 0.15,
        "crop_min_frac": 0.35,
        "person_conf": 0.3,
        "eval_windows": 5,
    },
    "uncertain_below": 0.431,
}


# ── tiny real graphs, in the trained models' shapes ──────────────────────────


def _save(graph, path):
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    model.ir_version = 8
    onnx.checker.check_model(model)
    onnx.save(model, str(path))
    return path


def tier1_bundle(tmp_path, config=None):
    """logit = 8 · (mean(input) − 0.25): still stacks score low, busy ones high."""
    d = tmp_path / "tier1"
    d.mkdir(exist_ok=True)
    (d / "preprocessing.json").write_text(json.dumps(config or TIER1_CONFIG))
    x = helper.make_tensor_value_info(
        "input_motion_stack", TensorProto.FLOAT, ["batch", 3, 224, 224]
    )
    y = helper.make_tensor_value_info("output_logit", TensorProto.FLOAT, ["batch", 1])
    axes_shape = helper.make_tensor("shape", TensorProto.INT64, [2], [-1, 1])
    k = helper.make_tensor("k", TensorProto.FLOAT, [], [8.0])
    b = helper.make_tensor("b", TensorProto.FLOAT, [], [0.25])
    nodes = [
        helper.make_node("ReduceMean", ["input_motion_stack"], ["m"], axes=[1, 2, 3], keepdims=1),
        helper.make_node("Sub", ["m", "b"], ["c"]),
        helper.make_node("Mul", ["c", "k"], ["d"]),
        helper.make_node("Reshape", ["d", "shape"], ["output_logit"]),
    ]
    graph = helper.make_graph(nodes, "t1", [x], [y], [axes_shape, k, b])
    return _save(graph, d / "tier1_v3.onnx")


def tier2_bundle(tmp_path, config=None, *, gain=1.0):
    """logits = gain · mean normalised colour → [R, G, B] over the three labels."""
    d = tmp_path / "tier2"
    d.mkdir(exist_ok=True)
    (d / "tier2_config.json").write_text(json.dumps(config or TIER2_CONFIG))
    x = helper.make_tensor_value_info("pixel_values", TensorProto.FLOAT, ["batch", 16, 3, 224, 224])
    y = helper.make_tensor_value_info("logits", TensorProto.FLOAT, ["batch", 3])
    w = helper.make_tensor("w", TensorProto.FLOAT, [3, 3], list(np.eye(3).ravel() * gain))
    nodes = [
        helper.make_node("ReduceMean", ["pixel_values"], ["c"], axes=[1, 3, 4], keepdims=0),
        helper.make_node("MatMul", ["c", "w"], ["logits"]),
    ]
    return _save(helper.make_graph(nodes, "t2", [x], [y], [w]), d / "tier2_videomae_fp32.onnx")


def solid_frame(bgr, h=360, w=640):
    frame = np.zeros((h, w, 3), np.uint8)
    frame[...] = bgr
    return frame


def a_clip(classifier, bgr, *, n=31, people=None):
    buffer = classifier.make_clip_buffer()
    for i in range(n):
        buffer.push(solid_frame(bgr), 1000.0 + i / 8, people=people)
    return buffer.snapshot()


# ── the models' own config files ─────────────────────────────────────────────


def test_tier1_recipe_is_read_from_the_models_file(tmp_path):
    recipe = load_tier1_recipe(tier1_bundle(tmp_path))
    assert recipe.offsets == (2, 5, 10)
    assert (recipe.target_fps, recipe.gain, recipe.blur) == (10, 4.0, 3)
    assert recipe.threshold == pytest.approx(0.1)
    assert recipe.history == 11


def test_a_missing_recipe_refuses_rather_than_guessing(tmp_path):
    """Tier-1's stack is model-specific; there is no safe default to fall to."""
    with pytest.raises(FileNotFoundError):
        load_tier1_recipe(tmp_path / "tier1_v3.onnx")


def test_the_merged_label_maps_to_fighting(tmp_path):
    """D61: v4's `Fight/Assault` is stored as Fighting, its own label kept."""
    cfg = load_tier2_config(tier2_bundle(tmp_path))
    assert cfg.labels == ("Fight/Assault", "Robbery", "Shooting")
    assert cfg.classes == ("Fighting", "Robbery", "Shooting")
    assert cfg.window_frames == 31


@pytest.mark.parametrize(
    "classes",
    [
        ["Fight/Assault", "Robbery", "Intrusion"],
        ["Fight/Assault", "Robbery", "Loitering"],
        ["Fight/Assault", "Fighting", "Robbery"],
    ],
)
def test_tier2_refuses_labels_the_system_cannot_hold(tmp_path, classes):
    """BDR-003 arriving through a JSON file instead of code is still BDR-003 —
    and two outputs both meaning Fighting would split one class's probability."""
    with pytest.raises(ValueError):
        load_tier2_config(tier2_bundle(tmp_path, {**TIER2_CONFIG, "classes": classes}))


def test_tier2_v5s_normal_output_is_accepted_as_no_crime(tmp_path):
    """Tier-2 v5 can say "nothing criminal": loaded, mapped to no crime class."""
    config = load_tier2_config(
        tier2_bundle(tmp_path, {**TIER2_CONFIG, "classes": ["Fight/Assault", "Robbery", "Normal"]})
    )
    assert config.classes == ("Fighting", "Robbery", "Normal")


async def test_a_normal_answer_is_logged_and_never_shown(tmp_path):
    """D66: the model said Normal, so there is no incident to raise."""
    from app.incidents.priority import surfaces

    classifier = VideoMAEClassifier(
        tier2_bundle(
            tmp_path, {**TIER2_CONFIG, "classes": ["Fight/Assault", "Robbery", "Normal"]}, gain=50.0
        )
    )
    # BGR (255, 0, 0) is blue, the third output: Normal.
    outcome = await Tier2Budget(classifier, timeout=10).classify(
        a_clip(classifier, (255, 0, 0)), fallback_confidence=0.6
    )
    assert outcome.crime_class is CrimeClass.UNCLASSIFIED
    assert outcome.unavailable == "normal"
    assert outcome.label == "Normal"
    assert not surfaces(outcome.crime_class, outcome.confidence, outcome.unavailable)


# ── Tier-1 ────────────────────────────────────────────────────────────────────


def test_a_logit_is_a_sigmoid():
    assert decode_logit(np.array([[0.0]])) == pytest.approx(0.5)
    assert decode_logit(np.array([[4.0]])) > 0.98
    assert decode_logit(np.array([[-1000.0]])) == pytest.approx(0.0)


def test_tier1_refuses_a_class_head():
    """FR-M03-04: a multi-way output is a classifier, which Tier-1 must not be."""
    with pytest.raises(ValueError):
        decode_logit(np.zeros((1, 4)))


def test_the_stack_is_divided_by_255_and_nothing_else():
    """Normalisation is inside the v3 graph; doing it here too would double it."""
    tensor = preprocess_stack(np.full((224, 224, 3), 255, np.uint8), 224)
    assert tensor.shape == (1, 3, 224, 224)
    assert float(tensor.max()) == pytest.approx(1.0)


def test_onnx_screener_runs_a_real_session(tmp_path):
    screener = OnnxScreener(tier1_bundle(tmp_path))
    assert isinstance(screener, BinaryScreener)
    busy = screener.score(np.full((224, 224, 3), 255, np.uint8), person_count=3)
    still = screener.score(np.zeros((224, 224, 3), np.uint8))
    assert 0.0 <= still < 0.5 < busy <= 1.0
    assert screener.threshold == pytest.approx(0.1)


def test_the_stack_builder_resamples_by_time_not_frame_count(tmp_path):
    """A 25 fps camera and a 10 fps one must give the same offsets in seconds."""
    builder = ResampledStackBuilder(load_tier1_recipe(tier1_bundle(tmp_path)))
    kept = [builder.push(solid_frame(0), 1_761_700_000 + i / 25) for i in range(50)]
    assert sum(kept) == 20  # 2 s of 25 fps at 10 fps


def test_a_gap_drops_the_stacks_history(tmp_path):
    builder = ResampledStackBuilder(load_tier1_recipe(tier1_bundle(tmp_path)))
    for i in range(12):
        builder.push(solid_frame(0), 100.0 + i / 10)
    assert builder.stack() is not None
    builder.push(solid_frame(0), 105.0)  # five seconds later
    assert builder.stack() is None


def test_live_timestamps_do_not_accept_every_frame(tmp_path):
    """The reference counter starts at zero; with wall-clock seconds it would
    keep every frame for decades. The builder anchors to the first frame."""
    builder = ResampledStackBuilder(load_tier1_recipe(tier1_bundle(tmp_path)))
    kept = [builder.push(solid_frame(0), 1_761_700_000.0 + i / 30) for i in range(30)]
    assert sum(kept) == 10


# ── Tier-2 ────────────────────────────────────────────────────────────────────


def test_videomae_classifier_runs_a_real_session(tmp_path):
    classifier = VideoMAEClassifier(tier2_bundle(tmp_path, gain=5.0))
    assert isinstance(classifier, Tier2Classifier)
    red = classifier.classify_detailed(a_clip(classifier, (0, 0, 255)))  # BGR red
    blue = classifier.classify_detailed(a_clip(classifier, (255, 0, 0)))
    assert (red.crime_class, red.label) == (ModelCrimeClass.FIGHTING, "Fight/Assault")
    assert blue.crime_class is ModelCrimeClass.SHOOTING
    assert not red.uncertain


def test_a_flat_answer_is_uncertain(tmp_path):
    """Equal probabilities are the model saying "nothing clearly criminal"."""
    classifier = VideoMAEClassifier(tier2_bundle(tmp_path, gain=0.0))
    result = classifier.classify_detailed(a_clip(classifier, (90, 90, 90)))
    assert result.confidence == pytest.approx(1 / 3)
    assert result.uncertain


def test_the_clip_buffer_keeps_8_fps_at_short_side_256(tmp_path):
    cfg = load_tier2_config(tier2_bundle(tmp_path))
    buffer = ResampledClipBuffer(cfg)
    for i in range(100):  # 4 s at 25 fps
        buffer.push(solid_frame(0), 50.0 + i / 25)
    clip = buffer.snapshot()
    assert len(clip) == 31  # one window: 16 frames at stride 2
    assert clip.frames[0].shape == (256, 455, 3)


def test_a_short_clip_is_refused_not_padded(tmp_path):
    cfg = load_tier2_config(tier2_bundle(tmp_path))
    buffer = ResampledClipBuffer(cfg)
    for i in range(10):
        buffer.push(solid_frame(0), 50.0 + i / 8)
    assert buffer.snapshot() is None


def test_person_boxes_are_scaled_and_filtered_at_the_training_confidence(tmp_path):
    cfg = load_tier2_config(tier2_bundle(tmp_path))
    buffer = ResampledClipBuffer(cfg)
    people = [
        PersonDetection(box=BoundingBox(0.5, 0.5, 1.0, 1.0), confidence=0.9),
        PersonDetection(
            box=BoundingBox(0.0, 0.0, 0.1, 0.1), confidence=0.26
        ),  # B2 keeps, training didn't
    ]
    buffer.push(solid_frame(0), 0.0, people=people)
    buffer.push(solid_frame(0), 0.125, people=None)
    assert buffer._boxes[0] == [[227.5, 128.0, 455.0, 256.0]]
    assert buffer._boxes[1] is None


def test_the_crop_holds_everyone_with_margin(tmp_path):
    cfg = load_tier2_config(tier2_bundle(tmp_path))
    box = window_crop([[[100, 100, 150, 200]], None, [[160, 120, 200, 210]]], 455, 256, cfg)
    x0, y0, x1, y1 = box
    assert x0 <= 100 and x1 >= 200 and y0 <= 100 and y1 >= 210
    assert window_crop([None, []], 455, 256, cfg) == (0.0, 0.0, 455.0, 256.0)


def test_the_clip_is_rgb():
    """The generic buffer: OpenCV frames are BGR; VideoMAE was trained on RGB."""
    buffer = ClipBuffer(num_frames=1, size=8)
    frame = np.zeros((8, 8, 3), np.uint8)
    frame[..., 0] = 255  # blue in BGR
    buffer.push(frame)
    assert buffer.snapshot()[0, 0, 0].tolist() == [0, 0, 255]


# ── the factory ───────────────────────────────────────────────────────────────


def test_factory_loads_the_trained_screener_when_present(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "TIER1_MODEL_PATH", str(tier1_bundle(tmp_path)))
    assert factory.build_screener("onnx").impl_name == "onnx"


def test_factory_falls_back_on_an_unloadable_screener(tmp_path, monkeypatch):
    """A truncated copy must leave the box running the heuristic, not dead."""
    weights = tier1_bundle(tmp_path)
    weights.write_bytes(b"not a graph")
    monkeypatch.setattr(settings, "TIER1_MODEL_PATH", str(weights))
    assert isinstance(factory.build_screener("onnx"), HeuristicScreener)


def test_factory_falls_back_on_a_tier2_config_with_intrusion(tmp_path, monkeypatch):
    weights = tier2_bundle(
        tmp_path, {**TIER2_CONFIG, "classes": ["Fight/Assault", "Robbery", "Intrusion"]}
    )
    monkeypatch.setattr(settings, "TIER2_MODEL_PATH", str(weights))
    assert isinstance(factory.build_classifier("videomae"), ScriptedClassifier)


def test_factory_loads_the_trained_classifier_when_present(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "TIER2_MODEL_PATH", str(tier2_bundle(tmp_path)))
    assert factory.build_classifier("videomae").impl_name == "videomae"


def solid_clip(rgb, frames=16, size=8):
    clip = np.zeros((frames, size, size, 3), np.uint8)
    clip[...] = rgb
    return clip


# ── Tier-2's budget — FR-M03-17 ──────────────────────────────────────────────


class SlowClassifier:
    impl_name = "slow"

    def __init__(self, seconds: float) -> None:
        self.seconds = seconds

    def classify(self, clip, clip_key=None):
        time.sleep(self.seconds)
        return ModelCrimeClass.ASSAULT, 0.91


class BrokenClassifier:
    impl_name = "broken"

    def classify(self, clip, clip_key=None):
        raise RuntimeError("session died")


async def test_a_classified_clip_names_its_class():
    outcome = await Tier2Budget(SlowClassifier(0), timeout=1).classify(
        solid_clip(0, size=8), fallback_confidence=0.6
    )
    assert outcome.crime_class is CrimeClass.ASSAULT
    assert outcome.unavailable is None


async def test_a_timeout_is_unclassified_with_the_aggregators_confidence():
    budget = Tier2Budget(SlowClassifier(0.4), timeout=0.05)
    outcome = await budget.classify(solid_clip(0, size=8), fallback_confidence=0.6)
    assert outcome.crime_class is CrimeClass.UNCLASSIFIED
    assert outcome.unavailable == "timeout"
    assert outcome.confidence == pytest.approx(0.6)


async def test_an_abandoned_inference_still_holds_the_cpu():
    """The thread cannot be stopped, so the next escalation must not start a
    second inference beside it — it reports busy until the first finishes."""
    budget = Tier2Budget(SlowClassifier(0.4), timeout=0.05)
    await budget.classify(solid_clip(0, size=8), fallback_confidence=0.5)
    again = await budget.classify(solid_clip(0, size=8), fallback_confidence=0.5)
    assert again.unavailable == "busy"

    await asyncio.sleep(0.5)
    budget._timeout = 1.0
    recovered = await budget.classify(solid_clip(0, size=8), fallback_confidence=0.5)
    assert recovered.crime_class is CrimeClass.ASSAULT


async def test_a_camera_stopped_while_waiting_does_not_keep_the_model():
    """A camera removed, or given a new stream address, while it waits for
    Tier-2 must not take the gate with it: every other camera would answer
    "busy" until the pipeline restarted."""
    budget = Tier2Budget(SlowClassifier(0.3), timeout=2)
    running = asyncio.create_task(budget.classify(solid_clip(0, size=8), fallback_confidence=0.5))
    await asyncio.sleep(0.05)
    waiting = asyncio.create_task(budget.classify(solid_clip(0, size=8), fallback_confidence=0.5))
    await asyncio.sleep(0.05)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiting

    assert (await running).crime_class is CrimeClass.ASSAULT
    await asyncio.sleep(0.2)  # the cancelled waiter's thread takes the gate, then gives it back
    after = await budget.classify(solid_clip(0, size=8), fallback_confidence=0.5)
    assert after.unavailable is None, f"the gate was lost: {after.unavailable}"
    assert not budget._lock.locked()


async def test_an_error_is_unclassified_not_raised():
    outcome = await Tier2Budget(BrokenClassifier(), timeout=1).classify(
        solid_clip(0, size=8), fallback_confidence=0.7
    )
    assert (outcome.crime_class, outcome.unavailable) == (CrimeClass.UNCLASSIFIED, "error")


async def test_no_full_clip_is_unclassified():
    outcome = await Tier2Budget(SlowClassifier(0), timeout=1).classify(
        None, fallback_confidence=0.7
    )
    assert outcome.unavailable == "clip-not-full"


async def test_the_scripted_classifier_is_not_a_loaded_model(monkeypatch):
    """FR-M03-17's "no loaded model" — a fixture's class is not a prediction."""
    budget = Tier2Budget(ScriptedClassifier(), timeout=1)
    outcome = await budget.classify(solid_clip(0, size=8), fallback_confidence=0.7)
    assert outcome.unavailable == "no-model"

    monkeypatch.setattr(settings, "TIER2_SCRIPTED_PUBLISHES_CLASS", True)
    named = await budget.classify(solid_clip(0, size=8), fallback_confidence=0.7)
    assert named.unavailable is None


# ── the funnel ────────────────────────────────────────────────────────────────


def test_the_funnel_is_the_cascade_then_the_learned_stages():
    assert FUNNEL_ORDER == (*CASCADE_ORDER, GatekeeperStage.TIER1, GatekeeperStage.TIER2)


def test_learned_stages_are_counted_in_and_passed():
    counters = GatekeeperCounters(uuid.uuid4())
    counters.record_learned(GatekeeperStage.TIER1, passed=True)
    counters.record_learned(GatekeeperStage.TIER1, passed=False)
    counters.record_learned(GatekeeperStage.TIER2, passed=False)
    snap = counters.snapshot()
    assert snap[GatekeeperStage.TIER1] == (2, 1)
    assert snap[GatekeeperStage.TIER2] == (1, 0)
    with pytest.raises(ValueError):
        counters.record_learned(GatekeeperStage.CHAOS, passed=True)


# ── the learned path, without Redis ──────────────────────────────────────────


def a_person(x1=0.1, y1=0.2, x2=0.3, y2=0.9):
    return PersonDetection(box=BoundingBox(x1, y1, x2, y2), confidence=0.8)


def test_the_event_box_holds_everyone_on_the_frame():
    result = CascadeResult(stopped_at=None, people=[a_person(), a_person(0.5, 0.1, 0.7, 0.6)])
    assert _union_box(result) == (0.1, 0.1, 0.7, 0.9)
    assert _union_box(CascadeResult(stopped_at=None)) is None


class FixedScreener:
    def __init__(self, score=0.9, impl_name="onnx", input_size=32):
        self._score = score
        self.impl_name = impl_name
        self.input_size = input_size
        self.calls = 0

    def score(self, motion_stack, **_):
        self.calls += 1
        assert motion_stack.shape == (self.input_size, self.input_size, 3)
        return self._score


def a_path(screener, *, redis=None, mode=None, classifier=None, **kw):
    # No Tier-2 cooldown unless a test asks for one: these drive escalations
    # milliseconds apart, and the cooldown is wall-clock time (D66).
    kw.setdefault("cooldown_s", 0)
    # Nor a wait for the clip: a test that stops driving before the clip fills
    # would otherwise sit out the whole wait to see `clip-not-full`.
    kw.setdefault("clip_wait_s", 0)
    return LearnedPath(
        uuid.uuid4(),
        redis=redis,
        screener=screener,
        tier2=Tier2Budget(classifier or SlowClassifier(0), timeout=1),
        counters=GatekeeperCounters(uuid.uuid4()),
        publish_mode=mode,
        **kw,
    )


def test_auto_publishes_only_from_a_trained_screener():
    assert a_path(FixedScreener(impl_name="onnx")).publishes
    assert not a_path(FixedScreener(impl_name="heuristic")).publishes
    assert a_path(FixedScreener(impl_name="heuristic"), mode="always").publishes
    assert not a_path(FixedScreener(impl_name="onnx"), mode="never").publishes


async def test_skipped_frames_feed_nothing():
    screener = FixedScreener()
    path = a_path(screener)
    out = await path.observe(
        np.zeros((48, 64, 3), np.uint8),
        CascadeResult(stopped_at=GatekeeperStage.FRAME_SKIP),
        at=NOW,
    )
    assert out is None and len(path._clip) == 0


async def test_frames_a_bouncer_dropped_feed_history_but_are_not_scored():
    """FR-M03-02: nothing failing a Bouncer reaches Tier-1 — but the stack's
    baselines and Tier-2's clip still need the frame, or time jumps."""
    screener = FixedScreener()
    path = a_path(screener)
    for _ in range(12):
        await path.observe(
            np.zeros((48, 64, 3), np.uint8),
            CascadeResult(stopped_at=GatekeeperStage.CHAOS, people=[a_person()]),
            at=NOW,
        )
    assert screener.calls == 0
    assert len(path._clip) == 12
    assert path._stacks.is_warm


# ── the learned path, end to end against Redis ───────────────────────────────


@pytest.fixture
async def redis_client(requires_stack):
    import redis.asyncio as aioredis

    client = aioredis.from_url(settings.REDIS_URL)
    try:
        yield client
    finally:
        await client.aclose()


def eight_of_eight() -> AIConfigSnapshot:
    """K = N = 8, so the first escalation lands after the clip is full (16
    frames) rather than during the stack's warm-up."""
    return dataclasses.replace(
        AIConfigSnapshot.defaults(), aggregator_k=8, aggregator_n=8, tier1_confidence=0.5
    )


async def drive(path, frames: int, *, start=NOW):
    rng = np.random.default_rng(7)
    for i in range(frames):
        await path.observe(
            rng.integers(0, 255, (48, 64, 3), dtype=np.uint8),
            CascadeResult(stopped_at=None, people=[a_person()]),
            at=start + timedelta(milliseconds=125 * i),
        )
    if path._inflight is not None:
        await path._inflight


async def events_for(redis, camera_id):
    """This test's camera's events, newest first.

    **The stream is shared with the running estate and the rest of the suite**
    (D42), so an entry this module did not write is skipped, not decoded: a
    malformed entry another test publishes on purpose failed eleven tests here.
    """
    found = []
    for _, fields in await redis.xrevrange("detection", count=200):
        try:
            body = json.loads(fields[b"payload"])
        except (KeyError, ValueError):
            continue
        if isinstance(body, dict) and body.get("camera_id") == str(camera_id):
            found.append(body)
    return found


async def test_an_escalation_is_published_as_a_model_event(redis_client):
    path = a_path(FixedScreener(), redis=redis_client, config=eight_of_eight())
    await drive(path, 20)

    events = await events_for(redis_client, path.camera_id)
    assert len(events) == 1
    event = events[0]
    assert event["source"] == IncidentSource.MODEL.value
    assert event["crime_class"] == CrimeClass.ASSAULT.value
    # FR-M03-05a: onset is the first anomalous sample, before detection.
    assert event["event_onset_time"] < event["detection_time"]
    assert event["bbox"] == [0.1, 0.2, 0.3, 0.9]
    assert path._counters.snapshot()[GatekeeperStage.TIER2] == (1, 1)


async def test_the_tile_is_told_while_tier2_runs(redis_client):
    """FR-M07-12: on, then off, around the one classification, so the
    console's tile says "verifying" for exactly the gap and no longer."""
    seen = []

    async def on_verifying(camera_id, verifying):
        # With the stream's length, to prove "off" comes before the publish.
        seen.append((camera_id, verifying, len(await events_for(redis_client, camera_id))))

    path = a_path(
        FixedScreener(), redis=redis_client, config=eight_of_eight(), on_verifying=on_verifying
    )
    await drive(path, 20)

    assert seen == [(path.camera_id, True, 0), (path.camera_id, False, 0)]
    assert len(await events_for(redis_client, path.camera_id)) == 1


async def test_a_failed_announcement_does_not_lose_the_alert(redis_client):
    async def broken(camera_id, verifying):
        raise ConnectionError("socket layer down")

    path = a_path(FixedScreener(), redis=redis_client, config=eight_of_eight(), on_verifying=broken)
    await drive(path, 20)
    assert len(await events_for(redis_client, path.camera_id)) == 1


async def test_an_answer_nobody_will_see_does_not_claim_the_camera(redis_client):
    """D66: a Robbery at 0.55 is logged at LOW. Had it taken the camera's
    30-second claim, the fight that follows would go unclassified."""
    from app.pipeline.model_publisher import claim_active

    path = a_path(
        FixedScreener(), redis=redis_client, config=eight_of_eight(), classifier=SlowClassifier(0)
    )
    path._tier2.classify = _answer(CrimeClass.ROBBERY, 0.55)
    await drive(path, 20)

    assert len(await events_for(redis_client, path.camera_id)) == 1  # still logged
    assert not await claim_active(redis_client, path.camera_id)


async def test_an_answer_someone_will_see_does_claim_it(redis_client):
    from app.pipeline.model_publisher import claim_active

    path = a_path(
        FixedScreener(), redis=redis_client, config=eight_of_eight(), classifier=SlowClassifier(0)
    )
    path._tier2.classify = _answer(CrimeClass.FIGHTING, 0.91)
    await drive(path, 20)
    assert await claim_active(redis_client, path.camera_id)


async def test_a_medium_can_be_raised_when_the_crime_peaks(redis_client):
    """D67: a fight opening at MEDIUM must not be skipped for 30 s; the stronger
    answer at its peak raises the same alert instead of being thrown away."""
    from app.pipeline.model_publisher import claim_active

    path = a_path(
        FixedScreener(), redis=redis_client, config=eight_of_eight(), classifier=SlowClassifier(0)
    )
    path._tier2.classify = _answer(CrimeClass.FIGHTING, 0.70)
    await drive(path, 20)
    assert not await claim_active(redis_client, path.camera_id)

    path._tier2.classify = _answer(CrimeClass.FIGHTING, 0.93)
    await drive(path, 10, start=NOW + timedelta(seconds=5))
    assert await claim_active(redis_client, path.camera_id)

    events = await events_for(redis_client, path.camera_id)
    assert len(events) == 2
    newest = events[0]
    assert newest["upgrades"] is True and newest["confidence"] == 0.93


def test_repeated_answers_naming_one_crime_are_sustained():
    """D67, D71: the second MEDIUM crime answer in the window is HIGH, whichever
    crime each named; a long gap starts the count again."""
    path = a_path(FixedScreener())
    at = NOW
    assert not path._note_answer(CrimeClass.ROBBERY, at)
    assert path._note_answer(CrimeClass.ROBBERY, at + timedelta(seconds=5))
    assert path._note_answer(CrimeClass.FIGHTING, at + timedelta(seconds=15))
    assert not path._note_answer(CrimeClass.FIGHTING, at + timedelta(seconds=60))


async def test_tier2_rests_between_a_cameras_classifications(redis_client):
    """D66: one Tier-2 at a time for every camera, so a camera escalating every
    few seconds is classified at most once per cooldown and the queue cannot
    overflow into timeouts."""
    calls = []

    async def classify(clip, *, fallback_confidence, fresh=None, **_context):
        calls.append(1)
        return Tier2Outcome(crime_class=CrimeClass.ROBBERY, confidence=0.5, label=None)

    path = a_path(
        FixedScreener(),
        redis=redis_client,
        config=eight_of_eight(),
        cooldown_s=60,
        classifier=SlowClassifier(0),
    )
    path._tier2.classify = classify
    await drive(path, 20)
    await drive(path, 20, start=NOW + timedelta(seconds=5))
    assert len(calls) == 1

    path._cooldown_s = 0  # the replay tool's setting: every escalation classified
    await drive(path, 20, start=NOW + timedelta(seconds=10))
    assert len(calls) > 1


def _answer(crime_class, confidence, unavailable=None):
    async def classify(clip, *, fallback_confidence, fresh=None, **_context):
        return Tier2Outcome(
            crime_class=crime_class, confidence=confidence, label=None, unavailable=unavailable
        )

    return classify


async def test_a_confident_normal_rests_the_camera_longer(redis_client):
    """Most of Tier-2's work was confirming nothing. A Normal the model is sure
    of rests the camera for `TIER2_NORMAL_COOLDOWN_SECONDS`; an unsure one keeps
    it on the short rest (D71), so a shooting read as Normal is looked at again."""
    calls = []

    def answer(confidence):
        async def classify(clip, *, fallback_confidence, fresh=None, **_context):
            calls.append(confidence)
            return Tier2Outcome(
                crime_class=CrimeClass.UNCLASSIFIED,
                confidence=fallback_confidence,
                unavailable="normal",
                model_confidence=confidence,
            )

        return classify

    sure = a_path(
        FixedScreener(),
        redis=redis_client,
        config=eight_of_eight(),
        cooldown_s=0.01,
        classifier=SlowClassifier(0),
    )
    sure._tier2.classify = answer(0.97)
    await drive(sure, 20)
    await drive(sure, 20, start=NOW + timedelta(seconds=5))
    assert calls.count(0.97) == 1, "a sure Normal should rest the camera"

    unsure = a_path(
        FixedScreener(),
        redis=redis_client,
        config=eight_of_eight(),
        cooldown_s=0.01,
        classifier=SlowClassifier(0),
    )
    unsure._tier2.classify = answer(0.55)
    await drive(unsure, 20)
    await asyncio.sleep(0.05)
    await drive(unsure, 20, start=NOW + timedelta(seconds=5))
    assert calls.count(0.55) >= 2, "an unsure Normal is looked at again soon"


async def test_a_normal_answer_publishes_nothing(redis_client):
    """The model looked and said nothing criminal is happening: no incident,
    not even a LOW one. Those rows were the bulk of 1,800 nobody was shown."""
    path = a_path(
        FixedScreener(), redis=redis_client, config=eight_of_eight(), classifier=SlowClassifier(0)
    )
    path._tier2.classify = _answer(CrimeClass.UNCLASSIFIED, 0.6, unavailable="normal")
    await drive(path, 20)
    assert await events_for(redis_client, path.camera_id) == []


async def test_a_check_that_could_not_run_is_shown_then_named(redis_client):
    """FR-M03-17: Tier-2 ran out of time, so the anomaly is shown unclassified
    and holds the camera at the lowest level. The first answer that names a
    crime raises that same alert rather than opening a second one."""
    from app.pipeline.model_publisher import claim_active

    path = a_path(
        FixedScreener(), redis=redis_client, config=eight_of_eight(), classifier=SlowClassifier(0)
    )
    path._tier2.classify = _answer(CrimeClass.UNCLASSIFIED, 0.8, unavailable="timeout")
    await drive(path, 20)
    [first] = await events_for(redis_client, path.camera_id)
    assert first["crime_class"] == CrimeClass.UNCLASSIFIED.value
    assert not await claim_active(redis_client, path.camera_id), "only HIGH stops Tier-2"

    path._tier2.classify = _answer(CrimeClass.FIGHTING, 0.70)
    await drive(path, 10, start=NOW + timedelta(seconds=5))
    newest, _ = await events_for(redis_client, path.camera_id)
    assert newest["crime_class"] == CrimeClass.FIGHTING.value
    assert newest["upgrades"] is True
    assert newest["sustained"] is False, "an unclassified anomaly names no crime to repeat"


async def test_a_second_run_inside_the_window_is_one_incident(redis_client):
    """FR-M03-18: the window clears on escalation, so the next 8 samples
    escalate again — and the per-camera claim keeps it to one event."""
    path = a_path(FixedScreener(), redis=redis_client, config=eight_of_eight())
    await drive(path, 20)
    await drive(path, 10, start=NOW + timedelta(seconds=5))
    assert len(await events_for(redis_client, path.camera_id)) == 1


async def test_a_heuristic_screener_raises_nothing_by_default(redis_client):
    path = a_path(FixedScreener(impl_name="heuristic"), redis=redis_client, config=eight_of_eight())
    await drive(path, 20)
    assert await events_for(redis_client, path.camera_id) == []
    # …but the funnel still saw it, which is what the stub is for.
    assert path._counters.snapshot()[GatekeeperStage.TIER2] == (1, 1)


async def test_a_cold_clip_is_published_unclassified(redis_client):
    """K = 3 of N = 5 escalates on the 13th frame, before 16 exist. That is
    still an escalation, and FR-M03-17 says publish it without a class."""
    config = dataclasses.replace(AIConfigSnapshot.defaults(), tier1_confidence=0.5)
    path = a_path(FixedScreener(), redis=redis_client, config=config)
    await drive(path, 13)

    events = await events_for(redis_client, path.camera_id)
    assert [e["crime_class"] for e in events] == [CrimeClass.UNCLASSIFIED.value]
    assert "unavailable=clip-not-full" in events[0]["modality"]
    assert events[0]["confidence"] == pytest.approx(1.0)  # 3 of 3 anomalous


async def test_an_early_escalation_waits_for_the_clip_and_is_classified(redis_client):
    """The same cold start, with frames still arriving: the escalation waits
    for the clip to fill and is raised with the model's class, not as
    `clip-not-full` (TIER2_CLIP_WAIT_SECONDS)."""
    config = dataclasses.replace(AIConfigSnapshot.defaults(), tier1_confidence=0.5)
    path = a_path(FixedScreener(), redis=redis_client, config=config, clip_wait_s=5)
    rng = np.random.default_rng(7)
    for i in range(24):
        await path.observe(
            rng.integers(0, 255, (48, 64, 3), dtype=np.uint8),
            CascadeResult(stopped_at=None, people=[a_person()]),
            at=NOW + timedelta(milliseconds=125 * i),
        )
        await asyncio.sleep(0.02)  # real time passes between frames, as on a camera
    assert path._inflight is not None
    await path._inflight

    events = await events_for(redis_client, path.camera_id)
    assert [e["crime_class"] for e in events] == [CrimeClass.ASSAULT.value]
    assert "clip-not-full" not in events[0]["modality"]


async def test_a_clip_that_never_fills_is_still_raised_unclassified(redis_client):
    """The wait is bounded: a camera that stops sending is not a lost alert."""
    config = dataclasses.replace(AIConfigSnapshot.defaults(), tier1_confidence=0.5)
    path = a_path(FixedScreener(), redis=redis_client, config=config, clip_wait_s=0.3)
    await drive(path, 13)

    events = await events_for(redis_client, path.camera_id)
    assert [e["crime_class"] for e in events] == [CrimeClass.UNCLASSIFIED.value]
    assert "unavailable=clip-not-full" in events[0]["modality"]


# ── the trained-model path, end to end ───────────────────────────────────────


async def test_an_uncertain_answer_is_published_unclassified(tmp_path):
    """FR-M03-17: the model looked and named nothing. The model's own label is
    kept for the record; the class is not invented."""
    classifier = VideoMAEClassifier(tier2_bundle(tmp_path, gain=0.0))
    outcome = await Tier2Budget(classifier, timeout=10).classify(
        a_clip(classifier, (90, 90, 90)), fallback_confidence=0.6
    )
    assert outcome.crime_class is CrimeClass.UNCLASSIFIED
    assert outcome.unavailable == "uncertain"
    assert outcome.confidence == pytest.approx(0.6)
    assert outcome.label in ("Fight/Assault", "Robbery", "Shooting")


async def test_trained_path_every_frame_feeds_both_buffers(tmp_path):
    """Frame-skipped frames still feed the 10 fps and 8 fps resamples — at
    frame-skip 3 on a 10 fps camera the gatekeeper alone would leave 3.3."""
    screener = OnnxScreener(tier1_bundle(tmp_path))
    classifier = VideoMAEClassifier(tier2_bundle(tmp_path))
    path = LearnedPath(
        uuid.uuid4(),
        redis=None,
        screener=screener,
        tier2=Tier2Budget(classifier, timeout=10),
        counters=GatekeeperCounters(uuid.uuid4()),
    )
    for i in range(20):
        await path.observe(
            solid_frame(0),
            CascadeResult(stopped_at=GatekeeperStage.FRAME_SKIP),
            at=NOW + timedelta(milliseconds=100 * i),
        )
    assert path._stacks.is_warm
    assert len(path._clip) == 16  # 2 s at 8 fps


async def test_trained_path_raises_a_fighting_incident(redis_client, tmp_path):
    """Both trained-shaped models, the real window, the real stream: busy
    motion trips Tier-1, a red scene is `Fight/Assault`, the incident says
    Fighting and its modality says what the model actually called it."""
    screener = OnnxScreener(tier1_bundle(tmp_path))
    classifier = VideoMAEClassifier(tier2_bundle(tmp_path, gain=5.0))
    # The stand-in graph scores blurred noise ~0.24 and a still scene ~0.12;
    # 0.2 sits between them. (Its numbers mean nothing about the real model.)
    config = dataclasses.replace(AIConfigSnapshot.defaults(), tier1_confidence=0.2)
    path = LearnedPath(
        uuid.uuid4(),
        redis=redis_client,
        screener=screener,
        tier2=Tier2Budget(classifier, timeout=20),
        counters=GatekeeperCounters(uuid.uuid4()),
        config=config,
    )
    # A camera in steady state: 5 s of a still red scene fills Tier-2's clip
    # and scores normal, then the motion starts. (Escalating inside the first
    # ~4 s after a start or a gap is `clip-not-full` by design — see
    # `test_a_cold_clip_is_published_unclassified`.)
    rng = np.random.default_rng(3)
    for i in range(110):  # 11 s at 10 fps
        if i < 50:
            frame = solid_frame((0, 0, 255))
        else:
            frame = rng.integers(0, 255, (360, 640, 3), dtype=np.uint8)
            frame[..., 2] = 255  # still red; the noise is the motion
        await path.observe(
            frame,
            CascadeResult(stopped_at=None, people=[a_person()]),
            at=NOW + timedelta(milliseconds=100 * i),
        )
    if path._inflight is not None:
        await path._inflight

    events = await events_for(redis_client, path.camera_id)
    assert len(events) == 1
    event = events[0]
    assert event["source"] == IncidentSource.MODEL.value
    assert event["crime_class"] == CrimeClass.FIGHTING.value
    assert "label=Fight/Assault" in event["modality"]
    assert "tier1:onnx+tier2:videomae" in event["modality"]


async def test_tier2_is_not_run_for_an_event_the_claim_would_discard(redis_client):
    """On real footage a busy camera escalates every few seconds; only the first
    learned event per window is published. Classifying the rest starved the
    published ones into timeouts on the live demo, so they are skipped."""

    class Counting(SlowClassifier):
        def __init__(self):
            super().__init__(0)
            self.calls = 0

        def classify(self, clip, clip_key=None):
            self.calls += 1
            return super().classify(clip, clip_key)

    counting = Counting()
    path = a_path(FixedScreener(), redis=redis_client, config=eight_of_eight(), classifier=counting)
    await drive(path, 20)
    await drive(path, 10, start=NOW + timedelta(seconds=5))
    assert counting.calls == 1
    assert len(await events_for(redis_client, path.camera_id)) == 1


async def test_measuring_modes_still_classify_every_escalation(redis_client):
    """The replay tool (publish_mode=never) measures; nothing is discarded."""

    class Counting(SlowClassifier):
        def __init__(self):
            super().__init__(0)
            self.calls = 0

        def classify(self, clip, clip_key=None):
            self.calls += 1
            return super().classify(clip, clip_key)

    counting = Counting()
    path = a_path(
        FixedScreener(),
        redis=redis_client,
        config=eight_of_eight(),
        classifier=counting,
        mode="never",
    )
    await drive(path, 20)
    await drive(path, 10, start=NOW + timedelta(seconds=5))
    assert counting.calls == 2

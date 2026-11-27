"""The GPU seam and the motion stack — plan §3.1, BDR-002, BDR-003, tasks 2.4/2.5.

No stack, no database, no network: this is arithmetic and interfaces, and it
should stay runnable on a laptop with nothing else running.

The assertion that matters most is `test_tier2_cannot_emit_intrusion`. BDR-003
is the decision most easily undone by accident — adding `Intrusion` to the
classifier's output enum looks like a one-word improvement and would put a
learned guess in competition with a rule that is correct by construction.
"""

from __future__ import annotations

import logging

import numpy as np
import pytest

from app.core.config import settings
from app.models.incident import CrimeClass
from app.pipeline.factory import build_classifier, build_screener
from app.pipeline.motion_stack import MotionStackBuilder
from app.pipeline.tier1.base import BinaryScreener, HeuristicScreener
from app.pipeline.tier2.base import ModelCrimeClass, ScriptedClassifier, Tier2Classifier

rng = np.random.default_rng(20260906)


def _frame(value: int, size: tuple[int, int] = (48, 64)) -> np.ndarray:
    return np.full(size, value, dtype=np.uint8)


def _noise(size: tuple[int, int] = (48, 64)) -> np.ndarray:
    return rng.integers(0, 256, size=size, dtype=np.uint8)


# ── BDR-002 / BDR-003: what the classifier may say ────────────────────────────


def test_tier2_has_exactly_four_classes():
    """BDR-002. Four, not six, and not five."""
    assert len(ModelCrimeClass) == 4
    assert {m.name for m in ModelCrimeClass} == {"FIGHTING", "ASSAULT", "ROBBERY", "SHOOTING"}


def test_tier2_cannot_emit_intrusion():
    """BDR-003, mechanically.

    Intrusion comes from a deterministic zone-and-schedule predicate. A learned
    class of the same name would compete with a rule that is right by
    construction, and its errors would be indistinguishable from the rule's
    certainties.
    """
    assert not hasattr(ModelCrimeClass, "INTRUSION")
    assert "Intrusion" not in {m.value for m in ModelCrimeClass}


def test_tier2_cannot_emit_the_system_sentinels():
    """`UNCLASSIFIED` is what M06 records when Tier-2 did not answer (FR-M03-17),
    and `CAMERA_OFFLINE` belongs to M02. Neither is something a model says."""
    values = {m.value for m in ModelCrimeClass}
    assert "UNCLASSIFIED" not in values
    assert "CAMERA_OFFLINE" not in values


def test_every_model_class_widens_to_a_storage_class():
    """`to_crime_class()` must be total, or a valid prediction cannot be stored."""
    for member in ModelCrimeClass:
        assert isinstance(member.to_crime_class(), CrimeClass)


def test_the_model_classes_are_a_strict_subset_of_the_storage_classes():
    model = {m.value for m in ModelCrimeClass}
    stored = {c.value for c in CrimeClass}
    assert model < stored, "the learned classes must be a strict subset"


# ── The seam itself ───────────────────────────────────────────────────────────


def test_the_stubs_satisfy_the_protocols():
    """If a stub stops conforming, Phase 5's swap stops being a config change."""
    assert isinstance(HeuristicScreener(), BinaryScreener)
    assert isinstance(ScriptedClassifier(), Tier2Classifier)


def test_without_weights_the_factory_falls_back_to_the_stubs(monkeypatch, tmp_path):
    """The trained models are the default (task 5.4); with no weights installed,
    as on a fresh clone or in CI, the stubs run and say so. Pinned to an absent
    path, so the test means the same on a box that has the models."""
    monkeypatch.setattr(settings, "TIER1_MODEL_PATH", str(tmp_path / "absent-tier1.onnx"))
    monkeypatch.setattr(settings, "TIER2_MODEL_PATH", str(tmp_path / "absent-tier2.onnx"))
    assert build_screener().impl_name == "heuristic"
    assert build_classifier().impl_name == "scripted"


def test_an_unknown_implementation_falls_back_loudly(caplog):
    """A typo in config must not silently become "running the model"."""
    with caplog.at_level(logging.ERROR):
        screener = build_screener("onxn")
    assert screener.impl_name == "heuristic"
    assert any("not a known implementation" in r.message for r in caplog.records)


def test_onnx_without_weights_falls_back_rather_than_crashing(caplog, monkeypatch, tmp_path):
    """An edge box that will not boot because a file is absent is worse than one
    running the heuristic and saying so — nothing in the alert path needs Tier-1
    to exist (BDR-003)."""
    monkeypatch.setattr(settings, "TIER1_MODEL_PATH", str(tmp_path / "absent-tier1.onnx"))
    with caplog.at_level(logging.WARNING):
        screener = build_screener("onnx")
    assert screener.impl_name == "heuristic"
    assert any("falling back" in r.message for r in caplog.records)


def test_the_stub_announces_itself_at_warn(caplog):
    """Risk R3 and plan §9: stub output must never be mistaken for model output."""
    with caplog.at_level(logging.WARNING):
        HeuristicScreener()
        ScriptedClassifier()
    warnings = [r.message for r in caplog.records if r.levelno >= logging.WARNING]
    assert any("IMPL=heuristic" in m for m in warnings)
    assert any("IMPL=scripted" in m for m in warnings)


# ── Tier-1 behaviour ──────────────────────────────────────────────────────────


def test_the_screener_returns_a_probability_never_a_class():
    """BDR-002 in one line: it answers "worth the compute?", not "what crime?"."""
    stack = np.stack([_noise(), _noise(), _noise()], axis=2)
    score = HeuristicScreener().score(stack)
    assert isinstance(score, float)
    assert 0.0 <= score <= 1.0


def test_a_still_scene_scores_below_a_chaotic_one():
    """The screener must at least order the two cases it exists to separate."""
    still = np.stack([_frame(120), _frame(0), _frame(0)], axis=2)
    chaotic = np.stack([_noise(), _noise(), _noise()], axis=2)
    screener = HeuristicScreener()
    assert screener.score(still) < screener.score(chaotic)


def test_a_perfectly_still_scene_scores_zero():
    still = np.stack([_frame(120), _frame(0), _frame(0)], axis=2)
    assert HeuristicScreener().score(still) == 0.0


def test_the_screener_rejects_a_stack_of_the_wrong_shape():
    with pytest.raises(ValueError):
        HeuristicScreener().score(np.zeros((48, 64), dtype=np.uint8))
    with pytest.raises(ValueError):
        HeuristicScreener().score(np.zeros((48, 64, 2), dtype=np.uint8))


def test_screener_weights_must_sum_to_one():
    """Otherwise the score silently leaves [0, 1] and the threshold means nothing."""
    with pytest.raises(ValueError):
        HeuristicScreener(flow_weight=0.9, person_weight=0.9, motion_weight=0.9)


# ── Tier-2 behaviour ──────────────────────────────────────────────────────────


def test_the_scripted_classifier_is_deterministic():
    """A demo that depends on a model behaving well on the day eventually does not."""
    clip = rng.integers(0, 256, size=(16, 32, 32, 3), dtype=np.uint8)
    classifier = ScriptedClassifier()
    first = classifier.classify(clip)
    assert all(classifier.classify(clip) == first for _ in range(5))


def test_the_scripted_classifier_can_be_pinned_for_a_demo():
    clip = rng.integers(0, 256, size=(16, 32, 32, 3), dtype=np.uint8)
    classifier = ScriptedClassifier(script={"gate-fight": (ModelCrimeClass.FIGHTING, 0.91)})
    assert classifier.classify(clip, clip_key="gate-fight") == (ModelCrimeClass.FIGHTING, 0.91)


def test_the_scripted_classifier_only_ever_returns_model_classes():
    for seed in range(40):
        clip = np.random.default_rng(seed).integers(0, 256, size=(16, 16, 16, 3), dtype=np.uint8)
        crime, confidence = ScriptedClassifier().classify(clip)
        assert isinstance(crime, ModelCrimeClass)
        assert 0.0 <= confidence <= 1.0


def test_the_classifier_rejects_a_clip_of_the_wrong_rank():
    with pytest.raises(ValueError):
        ScriptedClassifier().classify(np.zeros((32, 32, 3), dtype=np.uint8))


# ── Task 2.5 — the motion stack ───────────────────────────────────────────────


def test_a_cold_builder_yields_nothing():
    """Padding a cold buffer would hand Tier-1 a confident "nothing is happening"
    for the first ten frames after every reconnect."""
    builder = MotionStackBuilder()
    for i in range(builder.long_baseline):
        assert builder.push(_frame(i)) is None
    assert not builder.is_warm


def test_the_stack_appears_on_the_eleventh_frame():
    builder = MotionStackBuilder()
    stack = None
    for _ in range(builder.long_baseline + 1):
        stack = builder.push(_frame(10))
    assert stack is not None
    assert builder.is_warm
    assert stack.shape == (48, 64, 3)
    assert stack.dtype == np.uint8


def test_the_channels_are_current_short_diff_long_diff():
    """The composite BDR-002 specifies, verified by construction.

    Frame values are chosen so the two baselines differ: the short difference
    (5 back) and the long difference (10 back) must not be the same number, or
    the test would pass on an implementation that used one baseline twice.
    """
    builder = MotionStackBuilder()
    # 0..4 = 10, 5..9 = 40, 10 = 100. So short (index 5) = 40, long (index 0) = 10.
    for value in [10] * 5 + [40] * 5:
        builder.push(_frame(value))
    stack = builder.push(_frame(100))

    assert stack is not None
    assert np.all(stack[:, :, 0] == 100), "channel 0 must be the current frame"
    assert np.all(stack[:, :, 1] == 60), "channel 1 must be |current - t-5|"
    assert np.all(stack[:, :, 2] == 90), "channel 2 must be |current - t-10|"


def test_differences_are_absolute_and_do_not_wrap():
    """The classic silent bug: uint8 subtraction turns 10-20 into 246, so a small
    darkening reads as a huge change and the screener fires on shadows."""
    builder = MotionStackBuilder()
    for _ in range(builder.long_baseline):
        builder.push(_frame(200))
    stack = builder.push(_frame(10))  # a large *decrease*

    assert stack is not None
    assert np.all(stack[:, :, 1] == 190)
    assert np.all(stack[:, :, 2] == 190)


def test_a_static_scene_produces_zero_difference_channels():
    builder = MotionStackBuilder()
    stack = None
    for _ in range(builder.long_baseline + 1):
        stack = builder.push(_frame(77))
    assert np.all(stack[:, :, 1] == 0)
    assert np.all(stack[:, :, 2] == 0)


def test_reset_makes_the_builder_cold_again():
    """Frames either side of a reconnect are not adjacent in time; differencing
    across the gap invents motion that never happened."""
    builder = MotionStackBuilder()
    for _ in range(builder.long_baseline + 1):
        builder.push(_frame(50))
    assert builder.is_warm
    builder.reset()
    assert not builder.is_warm
    assert builder.push(_frame(50)) is None


def test_a_resolution_change_resets_rather_than_raising():
    """A sub-stream switch must not crash the pipeline task for that camera."""
    builder = MotionStackBuilder()
    for _ in range(builder.long_baseline + 1):
        builder.push(_frame(50, size=(48, 64)))
    assert builder.is_warm

    assert builder.push(_frame(50, size=(24, 32))) is None
    assert not builder.is_warm


def test_the_buffer_is_bounded():
    """M02-R2 is memory exhaustion on the edge host. A builder that quietly
    retained history would be a second unbounded buffer."""
    builder = MotionStackBuilder()
    for i in range(5_000):
        builder.push(_frame(i % 256))
    assert len(builder._frames) == builder.long_baseline + 1


def test_a_colour_frame_is_refused():
    """Three colour channels would triple the arithmetic for signal Tier-1 does
    not use — so this is a caller bug, not something to silently convert."""
    builder = MotionStackBuilder()
    with pytest.raises(ValueError):
        builder.push(np.zeros((48, 64, 3), dtype=np.uint8))


def test_a_non_uint8_frame_is_refused():
    builder = MotionStackBuilder()
    with pytest.raises(ValueError):
        builder.push(np.zeros((48, 64), dtype=np.float32))


def test_a_single_channel_frame_is_accepted():
    """(H, W, 1) is what several decoders hand back; it is greyscale."""
    builder = MotionStackBuilder()
    for _ in range(builder.long_baseline + 1):
        stack = builder.push(np.full((48, 64, 1), 30, dtype=np.uint8))
    assert stack is not None and stack.shape == (48, 64, 3)


def test_the_baselines_must_be_ordered():
    with pytest.raises(ValueError):
        MotionStackBuilder(short_baseline=10, long_baseline=5)
    with pytest.raises(ValueError):
        MotionStackBuilder(short_baseline=0, long_baseline=5)


# ── The two seams meet ────────────────────────────────────────────────────────


def test_a_built_stack_is_scoreable():
    """The builder's output must be exactly what the screener's input expects.

    Two interfaces defined in the same task is precisely where a shape mismatch
    survives until something tries to run the pipeline.
    """
    builder = MotionStackBuilder()
    stack = None
    for _ in range(builder.long_baseline + 1):
        stack = builder.push(_noise())

    # The generic builder feeds the heuristic; the trained screener brings its
    # own builder (`make_stack_builder`), tested in `test_learned_path.py`.
    score = build_screener("heuristic").score(stack)
    assert 0.0 <= score <= 1.0


# ── The optional person-count input ───────────────────────────────────────────


def test_the_protocol_call_never_requires_a_person_count():
    """Phase 5's swap depends on `score(motion_stack)` alone being sufficient.

    If the heuristic ever *needed* the extra keyword, the ONNX implementation —
    which consumes the stack and nothing else — could not satisfy the same
    Protocol, and the seam would stop being a config change.
    """
    stack = np.stack([_noise(), _noise(), _noise()], axis=2)
    screener: BinaryScreener = build_screener("heuristic")
    assert 0.0 <= screener.score(stack) <= 1.0


def test_a_real_person_count_replaces_the_spread_proxy():
    """More people, higher score — all else identical."""
    stack = np.stack([_noise(), _noise(), _noise()], axis=2)
    screener = HeuristicScreener()
    assert screener.score(stack, person_count=0) < screener.score(stack, person_count=4)


def test_the_crowd_term_saturates():
    """Forty people carries no more "something is wrong" than four."""
    stack = np.stack([_noise(), _noise(), _noise()], axis=2)
    screener = HeuristicScreener()
    assert screener.score(stack, person_count=4) == screener.score(stack, person_count=400)


def test_a_negative_person_count_does_not_go_below_zero():
    stack = np.stack([_noise(), _noise(), _noise()], axis=2)
    screener = HeuristicScreener()
    assert screener.score(stack, person_count=-5) == screener.score(stack, person_count=0)

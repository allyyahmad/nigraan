"""The pipeline feeds the trained models exactly what training fed them.

**The training notebooks shipped reference implementations** beside the
exports — `nigraan-ai/tier1_backend/tier1_infer.py` and
`nigraan-ai/tier2_backend_v5/tier2_infer.py` — written from the same code that
built the training data. This file runs them side by side with the pipeline's
own classes, on the same frames, and asserts the two agree:

- **Tier-1**: the same motion stacks, byte for byte, and the same score;
- **Tier-2**: the same input tensor, element for element, and the same
  probabilities from the real model.

That is the only test that can catch the failure that matters most here. A
stack built at the wrong frame rate, a crop resized with OpenCV instead of PIL,
a channel order swapped — each gives a model that loads, runs, and is wrong on
every frame with full confidence. No unit test of the pipeline's code alone can
see it, because the code would be self-consistent.

**Skipped where the files are absent**: in the API container, which mounts only
`nigraan-backend/`, and in CI, where `.onnx` is git-ignored. It runs in a
checkout with the models in place — which is where a model swap happens.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
AI = ROOT / "nigraan-ai"
MODELS = ROOT / "models"

TIER1_REF = AI / "tier1_backend" / "tier1_infer.py"
TIER2_REF = AI / "tier2_backend_v5" / "tier2_infer.py"
TIER1_ONNX = MODELS / "tier1" / "tier1_v3.onnx"
TIER2_ONNX = MODELS / "tier2" / "tier2_videomae_fp32.onnx"

needs_tier1 = pytest.mark.skipif(
    not (TIER1_REF.exists() and TIER1_ONNX.exists()), reason="Tier-1 reference or model absent"
)
needs_tier2 = pytest.mark.skipif(
    not (TIER2_REF.exists() and TIER2_ONNX.exists()), reason="Tier-2 reference or model absent"
)


def _load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _frames(n: int, seed: int = 11, shape=(360, 640, 3)) -> list[np.ndarray]:
    """Moving content: a bright square walking across noise, so every offset
    has a real difference to compute and the blur has edges to soften."""
    rng = np.random.default_rng(seed)
    frames = []
    for i in range(n):
        f = rng.integers(0, 60, shape, dtype=np.uint8)
        x = 40 + 9 * i
        f[120:220, x : x + 80] = 230
        frames.append(f)
    return frames


# ── Tier-1 ────────────────────────────────────────────────────────────────────


@needs_tier1
def test_tier1_stacks_and_scores_match_the_training_reference():
    from app.pipeline.tier1.binary_screener import OnnxScreener

    ref_mod = _load(TIER1_REF, "tier1_infer_ref")
    ref = ref_mod.Tier1Screener(str(TIER1_ONNX), str(TIER1_ONNX.parent / "preprocessing.json"))
    ours = OnnxScreener(TIER1_ONNX)
    builder = ours.make_stack_builder()

    # 25 fps for 3 s, starting at t=0 — the reference's counter assumes video
    # time from zero, which is the case the two must agree on exactly.
    compared = 0
    for i, frame in enumerate(_frames(75)):
        t = i / 25
        ref_score = ref.push(frame, t)
        kept = builder.push(frame, t)
        if not kept or not builder.is_warm:
            continue
        ref_stack = ref.make_stack()
        our_stack = builder.stack()
        assert np.array_equal(ref_stack, our_stack), f"stacks differ at t={t:.2f}"
        if ref_score is not None:
            assert ours.score(our_stack) == pytest.approx(ref_score, abs=1e-6)
            compared += 1
    assert compared >= 3, "the reference should have scored several stacks"


@needs_tier1
def test_tier1_resamples_the_same_frames_as_the_reference():
    """Which frames the 10 fps resample keeps, at an awkward camera rate."""
    from app.pipeline.model_manifest import load_tier1_recipe
    from app.pipeline.tier1.stack import ResampledStackBuilder

    ref_mod = _load(TIER1_REF, "tier1_infer_ref2")
    ref = ref_mod.Tier1Screener(str(TIER1_ONNX), str(TIER1_ONNX.parent / "preprocessing.json"))
    builder = ResampledStackBuilder(load_tier1_recipe(TIER1_ONNX))
    frame = np.zeros((90, 160, 3), np.uint8)
    ours, theirs = [], []
    for i in range(200):
        t = i / 29.97
        before = ref.next_k
        ref.push(frame, t)
        theirs.append(ref.next_k != before)
        ours.append(builder.push(frame, t))
    assert ours == theirs


# ── Tier-2 ────────────────────────────────────────────────────────────────────


@pytest.fixture(scope="module")
def tier2_pair():
    from app.pipeline.tier2.videomae import VideoMAEClassifier

    ref_mod = _load(TIER2_REF, "tier2_infer_ref")
    ref = ref_mod.Tier2Classifier(str(AI / "tier2_backend_v5"), model="fp32")
    return ref, VideoMAEClassifier(TIER2_ONNX)


def _stored_clip(ref, n=31):
    frames = _frames(n, seed=5)
    stored = [ref.store(f) for f in frames]
    # Person boxes in stored-frame pixels, on some frames only — as Bouncer 2
    # leaves them.
    boxes = [[[60.0 + 3 * j, 70.0, 140.0 + 3 * j, 230.0]] if j % 3 == 0 else [] for j in range(n)]
    return stored, boxes


@needs_tier2
def test_tier2_config_matches_what_the_reference_reads(tier2_pair):
    ref, ours = tier2_pair
    raw = json.loads((TIER2_ONNX.parent / "tier2_config.json").read_text(encoding="utf-8"))
    assert ours.config.labels == tuple(raw["classes"]) == tuple(ref.classes)
    assert ours.config.window_frames == ref.window_frames
    assert ours.uncertain_below == pytest.approx(ref.min_conf)


@needs_tier2
def test_tier2_storage_matches_the_reference(tier2_pair):
    from app.pipeline.tier2.clip_buffer import ResampledClipBuffer

    ref, ours = tier2_pair
    buffer = ResampledClipBuffer(ours.config)
    frame = _frames(1)[0]
    assert np.array_equal(buffer.store(frame), ref.store(frame))


@needs_tier2
def test_tier2_input_tensor_matches_the_reference(tier2_pair):
    from app.pipeline.tier2.clip_buffer import Tier2Clip
    from app.pipeline.tier2.videomae import build_batch

    ref, ours = tier2_pair
    stored, boxes = _stored_clip(ref)
    idxs = ref.window_indices(len(stored), 0)
    ref_box = ref.window_crop([boxes[j] for j in idxs], stored[0].shape[1], stored[0].shape[0])
    ref_x = ref.make_input([stored[j] for j in idxs], ref_box)
    our_x = build_batch(Tier2Clip(stored, boxes), ours.config, 1)[0]
    assert our_x.shape == ref_x.shape == (16, 3, 224, 224)
    np.testing.assert_array_equal(our_x, ref_x)


@needs_tier2
def test_tier2_probabilities_match_the_reference(tier2_pair):
    from app.pipeline.tier2.clip_buffer import Tier2Clip

    ref, ours = tier2_pair
    stored, boxes = _stored_clip(ref)
    expected = ref._classify_stored(stored, [list(b) for b in boxes])
    got = ours.classify_detailed(Tier2Clip(stored, boxes))
    assert got.label == expected["label"]
    assert got.uncertain == expected["uncertain"]
    for label, p in expected["probs"].items():
        assert got.probs[label] == pytest.approx(p, abs=1e-5)


# ── the two copies of each recipe ─────────────────────────────────────────────

#: The pipeline reads `models/`; the training team's reference bundles in
#: `nigraan-ai/` read the copy beside them. Both are kept on purpose (the parity
#: tests above load the bundles), so they must stay byte-identical: a recipe
#: edited in one place and not the other makes the parity tests compare the
#: pipeline against a model it is not running.
RECIPE_COPIES = [
    (MODELS / "tier1" / "preprocessing.json", AI / "tier1_backend" / "preprocessing.json"),
    (MODELS / "tier2" / "tier2_config.json", AI / "tier2_backend_v5" / "tier2_config.json"),
]
# No pair for `models/tier2_v4`, the archived v4: since the Tier-2 v6 training run
# (2026-11-30) `nigraan-ai/tier2_backend/` holds v6's bundle, which no pipeline runs,
# so the two are different models and are meant to differ. v5, the one deployed, is
# paired above.


@pytest.mark.parametrize(("runtime", "reference"), RECIPE_COPIES, ids=lambda p: p.parent.name)
def test_the_runtime_recipe_is_the_reference_recipe(runtime, reference):
    if not (runtime.exists() and reference.exists()):
        pytest.skip("both copies are needed (the container mounts neither nigraan-ai nor models)")
    assert runtime.read_bytes() == reference.read_bytes(), f"{runtime} and {reference} differ"

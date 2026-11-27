"""`OnnxScreener` — the trained Tier-1 binary screener (v3), task 5.4.

    motion stack (224, 224, 3) uint8  →  P(anomalous) in [0, 1]

**EfficientNet-B0, motion-only input, one logit** (FR-M03-04). It returns one
probability and **never a class** (BDR-002); naming the crime is Tier-2's job,
and the only reason this stage exists is to decide whether Tier-2 should be
asked.

**The stack is not built here.** The model's recipe — 10 fps by timestamp,
offsets 2/5/10, gain 4, blur 3 — lives in `preprocessing.json` beside the
weights and is applied by `ResampledStackBuilder`, which needs every decoded
frame and so belongs to the camera rather than to this shared session.
`make_stack_builder()` hands each camera one built from this model's recipe, so
a later model with a different recipe changes nothing at the call site.

**Selected by `factory.build_screener()`, never constructed elsewhere.**
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from app.core.config import settings
from app.pipeline.model_manifest import Tier1Recipe, load_tier1_recipe
from app.pipeline.tier1.stack import ResampledStackBuilder

log = logging.getLogger(__name__)


class OnnxScreener:
    """The `BinaryScreener` backed by the exported EfficientNet-B0.

    One instance per process, shared across cameras: an ONNX Runtime session is
    thread-safe for `run()`, and per-camera copies would hold the weights eight
    times over for nothing — the same reasoning as the person detector.
    """

    def __init__(self, weights: Path, *, recipe: Tier1Recipe | None = None) -> None:
        import onnxruntime as ort

        self.recipe = recipe or load_tier1_recipe(weights)

        options = ort.SessionOptions()
        options.intra_op_num_threads = settings.TIER1_INTRA_OP_THREADS
        # Sleep between jobs: idle spinning took cores from Tier-2 (D67).
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self._session = ort.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )
        model_input = self._session.get_inputs()[0]
        self._input_name = model_input.name
        shape = model_input.shape
        if len(shape) != 4 or shape[1] != 3:
            raise ValueError(f"Tier-1 expects (N, 3, H, W); the graph takes {shape}")
        for axis in (2, 3):
            if isinstance(shape[axis], int) and shape[axis] != self.recipe.size:
                raise ValueError(
                    f"the graph takes {shape[axis]} px but the recipe builds {self.recipe.size}"
                )

        self.input_size = self.recipe.size
        log.info(
            "IMPL=onnx — Tier-1 %s loaded from %s (stack: %g fps, offsets %s, gain %g, "
            "blur %d; calibrated threshold %.2f)",
            self.recipe.model,
            weights,
            self.recipe.target_fps,
            list(self.recipe.offsets),
            self.recipe.gain,
            self.recipe.blur,
            self.recipe.threshold,
        )

    @property
    def impl_name(self) -> str:
        return "onnx"

    @property
    def model_version(self) -> str:
        return self.recipe.model

    @property
    def threshold(self) -> float:
        """The calibrated operating point (recall ≥ 0.95 on validation)."""
        return self.recipe.threshold

    def make_stack_builder(self) -> ResampledStackBuilder:
        """A per-camera builder that makes stacks the way this model was trained."""
        return ResampledStackBuilder(self.recipe)

    def score(self, motion_stack: np.ndarray, **_ignored) -> float:
        """P(anomalous). Extra keywords (the heuristic's `person_count`) are
        accepted and ignored, so the caller does not branch on implementation."""
        tensor = preprocess_stack(motion_stack, self.recipe.size)
        outputs = self._session.run(None, {self._input_name: tensor})
        return decode_logit(outputs[0])


def preprocess_stack(stack: np.ndarray, size: int) -> np.ndarray:
    """(H, W, 3) uint8 → (1, 3, H, W) float32 in [0, 1].

    `tier1_infer.score_stack`'s scaling exactly: divide by 255 and nothing
    else — ImageNet normalisation is the first layer of the v3 graph, and
    applying it here as well would normalise twice.
    """
    if stack.shape != (size, size, 3):
        raise ValueError(f"expected a ({size}, {size}, 3) motion stack, got {stack.shape}")
    return np.ascontiguousarray(stack.transpose(2, 0, 1)[None], dtype=np.float32) / 255.0


def decode_logit(raw: np.ndarray) -> float:
    """One logit → sigmoid. Tier-1 is binary; a wider head is refused."""
    values = np.asarray(raw, dtype=np.float64).reshape(-1)
    if values.size != 1:
        raise ValueError(f"Tier-1 is binary; the model returned {values.size} outputs (FR-M03-04)")
    x = float(values[0])
    # Split by sign so a large negative logit does not overflow `exp`.
    p = 1.0 / (1.0 + np.exp(-x)) if x >= 0 else np.exp(x) / (1.0 + np.exp(x))
    return float(min(max(p, 0.0), 1.0))


__all__ = ["OnnxScreener", "decode_logit", "preprocess_stack"]

"""The OSNet appearance embedder, and the refusal that guards it.

FR-M04-01 asks for a **128-dimensional appearance embedding** from the person
crops Bouncer 2 produces. FR-M04-07 bounds what may go into it:

> Re-ID SHALL NOT use any facial features. Embeddings encode clothing, body
> shape and gait only. **Audit: zero face vectors stored**, verifiable by code
> review.

**There is no stub, and the reason is stronger here than anywhere else in this
system.** `build_face_blurrer` returns `None` rather than a blurrer that blurs
nothing, because a stub would convert a missing file into a broken privacy
promise. This is that argument one step worse: a fabricated embedding does not
merely fail to work, it **works confidently and wrongly**. Random vectors match
each other at some rate, so a stub would draw trails linking residents who have
never met, present them to an operator with a cosine score beside them, and
attach one of them to an incident. A feature that is absent costs a capability;
a feature that invents evidence costs somebody their reputation.

So `build_embedder()` returns `None` when the weights are missing, every caller
must handle it, and **a test walks this module's AST to prove no fallback path
can ever produce a vector**.

**Head-and-torso crops, not whole boxes** — the top ~15% is cut before the crop
reaches the model. That is FR-M04-07 made mechanical rather than promised: OSNet
is trained on full-body crops and would happily encode a face if given one, and
"we do not use facial features" is a claim about *inputs* that only the code
feeding it can keep.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np

from app.core.config import settings

log = logging.getLogger(__name__)

#: FR-M04-01. OSNet-x0.25's native output; the index and every stored score
#: assume it, so changing it is a migration rather than a setting.
EMBEDDING_DIM = 128

#: What OSNet expects: 256 high, 128 wide, person-shaped.
INPUT_HEIGHT = 256
INPUT_WIDTH = 128

#: **The top of the box is discarded before the model sees it — FR-M04-07.**
#: 15% of a standing person's height is approximately the head. Crude, and
#: crude in the safe direction: cutting too much costs a little accuracy on
#: clothing, cutting too little would feed a face to a model that can encode it.
HEAD_FRACTION = 0.15


@runtime_checkable
class Embedder(Protocol):
    """What the pipeline needs from an appearance model."""

    def embed(self, crop: np.ndarray) -> np.ndarray:
        """A unit-norm `EMBEDDING_DIM` vector for one person crop."""
        ...


def strip_head(crop: np.ndarray, fraction: float = HEAD_FRACTION) -> np.ndarray:
    """Remove the top `fraction` of a person crop — FR-M04-07's input bound.

    Returns the crop unchanged when it is too short to cut meaningfully; a
    2-pixel-high detection has no head to remove and slicing it to nothing
    would hand the model an empty array.
    """
    height = crop.shape[0]
    if height < 8:
        return crop
    return crop[int(height * fraction) :, :]


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    """Cosine similarity between two embeddings.

    Defined here rather than in the index because it is what `cosine_score`
    means on a `person_sightings` row, and that column's check constraint bounds
    it to [-1, 1]. Vectors are unit-norm by construction, so this is a dot
    product — but the norms are divided out anyway, because a caller passing a
    raw vector should get a similarity rather than a number above 1 that
    violates the constraint at write time.
    """
    na, nb = float(np.linalg.norm(a)), float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.clip(np.dot(a, b) / (na * nb), -1.0, 1.0))


class OSNetEmbedder:
    """OSNet through ONNX Runtime, the way Bouncer 2 runs YOLOv8n.

    The backend never imports torch: the graph is exported once into
    `models/` and executed here, which is why this stage is CPU work and can
    land before any GPU is available.
    """

    def __init__(self, weights: Path) -> None:
        import onnxruntime as ort

        self._session = ort.InferenceSession(str(weights), providers=["CPUExecutionProvider"])
        self._input = self._session.get_inputs()[0].name

    def embed(self, crop: np.ndarray) -> np.ndarray:
        import cv2

        body = strip_head(crop)
        resized = cv2.resize(body, (INPUT_WIDTH, INPUT_HEIGHT), interpolation=cv2.INTER_LINEAR)
        # BGR→RGB, CHW, float32, ImageNet normalisation — what OSNet was trained on.
        rgb = cv2.cvtColor(resized, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        tensor = ((rgb - mean) / std).transpose(2, 0, 1)[None, ...]

        raw = self._session.run(None, {self._input: tensor})[0][0]
        norm = float(np.linalg.norm(raw))
        # **Unit-norm on the way out, not at comparison time.** Cosine over
        # unnormalised vectors is still correct, but every stored score and
        # every threshold in FR-M04-04 then depends on a magnitude nobody is
        # tracking. Normalising once, here, makes the index's dot product and
        # the requirement's 0.75 mean the same thing.
        return raw / norm if norm > 0 else raw


def build_embedder() -> Embedder | None:
    """The configured embedder, or `None` — never a stub that invents vectors.

    See the module note: a fabricated embedding links people who have never
    met, and does it with a confident-looking score attached. The absence of a
    model file must cost the trail feature, not produce a false one.
    """
    configured = getattr(settings, "REID_MODEL_PATH", "")
    if not configured:
        log.warning(
            "REID_MODEL_PATH is unset — no suspect trail will be drawn (FR-M04-01). "
            "Sightings and incidents are unaffected"
        )
        return None

    weights = Path(configured)
    if not weights.is_file():
        log.warning(
            "no Re-ID model at %s — no suspect trail will be drawn (FR-M04-01); "
            "export OSNet into models/ first",
            weights,
        )
        return None

    try:
        embedder = OSNetEmbedder(weights)
    except Exception:
        log.exception("could not load %s; no suspect trail will be drawn", weights)
        return None

    log.info(
        "Re-ID ready: %s, %d-D, head stripped at %.0f%%",
        weights.name,
        EMBEDDING_DIM,
        HEAD_FRACTION * 100,
    )
    return embedder


__all__ = [
    "EMBEDDING_DIM",
    "HEAD_FRACTION",
    "INPUT_HEIGHT",
    "INPUT_WIDTH",
    "Embedder",
    "OSNetEmbedder",
    "build_embedder",
    "cosine",
    "strip_head",
]

"""The OSNet appearance embedder, and the refusal that guards it.

FR-M04-01 asks for a **128-dimensional appearance embedding** from the person
crops Bouncer 2 produces, and **this module produces 512** — a deliberate,
measured deviation recorded at 3.56 and in `models/README.md`. FR-M04-07 bounds
what may go into it:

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

#: **512, where FR-M04-01 says 128 — a measured deviation, not a slip.**
#: The index and every stored score assume this value, so changing it is a
#: migration rather than a setting.
#:
#: OSNet-x0.25's own output is **512**: the architecture ends in an `fc` layer
#: projecting the last conv stage's 128 channels up to it, followed by a
#: BatchNorm. **The 128 in the requirement is that channel count**, read off
#: the wrong line — a plausible number that is not the published embedding
#: width. Confirmed by the export's completeness guard, which failed on a
#: `classifier.weight` shaped for 512 inputs.
#:
#: The only way to emit 128 is to drop `fc`, which also drops its BatchNorm —
#: and that BatchNorm is what makes cosine distances mean anything. Measured on
#: identical inputs through this class:
#:
#:     variant                params   same subject     different       margin
#:     128-D, fc dropped        558    0.9926-0.9957   0.8646-0.9588   +0.0338
#:     512-D, fc kept           565    0.9764-0.9900   0.7241-0.8847   +0.0917
#:
#: 512-D separates **2.7x better** and uses seven more pretrained parameters.
#: Pooled ReLU activations are non-negative with a large shared mean, so
#: without the BatchNorm every pair scores above 0.86 and no threshold
#: discriminates. The requirement's intent — an appearance embedding that can
#: tell two people apart — is served by 512 and defeated by 128.
#:
#: Measured again through this class on the **exported graph**, where the
#: head-strip and resize also apply: same subject 0.9686-0.9854, different
#: 0.7116-0.8560, margin **+0.1125** — better than the torch-level figure above.
#:
#: **Still not usable at FR-M04-04's 0.75**, which falls *inside* the unrelated
#: band: 7 of 10 unrelated pairs clear it. The threshold is calibrated by
#: FR-M04-08's accuracy report against real person crops; synthetic colour
#: patches cannot choose it.
EMBEDDING_DIM = 512

#: What OSNet expects: 256 high, 128 wide, person-shaped.
INPUT_HEIGHT = 256
INPUT_WIDTH = 128

#: The threshold FR-M04-04 specifies, and which no measurement supports for
#: this embedding. `build_embedder()` warns while `REID_SIMILARITY_THRESHOLD`
#: is at or below it, because a model that loads with an uncalibrated floor
#: fails silently rather than loudly. Raise this constant only alongside the
#: measurement that justifies the new number.
UNCALIBRATED_THRESHOLD = 0.75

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

        from app.core.config import settings

        # One thread per inference, as Bouncer 2's detector (see
        # `PERSON_INTRA_OP_THREADS`). Left at the library default, every
        # embedding spawned a thread per core, and a crowded frame (one
        # embedding per new track) starved every other camera's loop for
        # long enough to break Tier-2's clip.
        options = ort.SessionOptions()
        options.intra_op_num_threads = settings.REID_INTRA_OP_THREADS
        # Sleep between jobs: idle spinning took cores from Tier-2 (D67).
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self._session = ort.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )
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
            "Sightings and incidents are unaffected. Run `make weights` to export it"
        )
        return None

    weights = Path(configured)
    if not weights.is_file():
        log.warning(
            "no Re-ID model at %s — no suspect trail will be drawn (FR-M04-01); "
            "run `make weights` to export OSNet into models/",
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

    # **The threshold is the other half of this feature working, and it has no
    # file to be missing.** A model path that is set and a threshold that has
    # never been calibrated produce a trail that links strangers. Measured
    # through this class on the exported graph: unrelated subjects score
    # 0.7116-0.8560, so **7 of 10 unrelated pairs clear a floor of 0.75** while
    # the same subject scores 0.9686-0.9854. The floor sits *inside* the
    # unrelated band rather than below it, which is worse than useless: it
    # rejects some strangers and accepts most, so the failures look selective.
    #
    # That failure is silent: no exception, no empty list, just confident
    # scores beside strangers. A README cannot catch it, because the person who
    # sets `REID_MODEL_PATH` is not necessarily the person who read one. So the
    # running system says so, every start-up, until somebody moves the number.
    #
    # A warning rather than a refusal on purpose: calibrating the threshold
    # (FR-M04-08) requires running this embedder over real crops, and refusing
    # to build it would block the only work that can fix the warning.
    if settings.REID_SIMILARITY_THRESHOLD <= UNCALIBRATED_THRESHOLD:
        log.warning(
            "Re-ID is enabled with REID_SIMILARITY_THRESHOLD=%.2f, which has NOT been "
            "calibrated for this %d-D embedding — measured cosine between *different* "
            "subjects spans 0.7116-0.8560, so most unrelated pairs clear this floor and "
            "the trail will link strangers. Calibrate per FR-M04-08 before trusting a "
            "trail; see models/README.md",
            settings.REID_SIMILARITY_THRESHOLD,
            EMBEDDING_DIM,
        )

    return embedder


__all__ = [
    "EMBEDDING_DIM",
    "HEAD_FRACTION",
    "UNCALIBRATED_THRESHOLD",
    "INPUT_HEIGHT",
    "INPUT_WIDTH",
    "Embedder",
    "OSNetEmbedder",
    "build_embedder",
    "cosine",
    "strip_head",
]

"""Bouncer 2 — person presence — FR-M03-02, task 3.4.

The stage the zone rule engine depends on: it is Bouncer 2's boxes that produce
the ground points FR-M03-08 tests against a polygon. No person detection, no
Intrusion.

**ONNX Runtime, not ultralytics.** The research package runs YOLOv8n through
ultralytics, which pulls torch — multiple gigabytes, on an edge box with 8 GB
and no GPU. The CI workflow already refuses `requirements.txt` for exactly that
reason. Production runs the *exported* `.onnx` through the runtime that is
already installed, which is what `export_onnx` in the research script exists to
produce.

**Behind a Protocol, like Tier-1 and Tier-2** (plan §3.1). Weights are
`.gitignore`d and never committed, so a checkout has none — and a stage that
cannot run without a file nobody has is a stage that blocks every other phase.
The fallback is honest about what it is: it reports **no detections**, which
closes the gate rather than inventing a person. A fabricated box would put a
ground point somewhere in a zone and raise an Intrusion nobody caused, which is
worse than detecting nothing.

Drop `yolov8n.onnx` at `settings.PERSON_MODEL_PATH` and the real detector loads
on the next start — a config change plus a file, no call-site edits.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np

from app.core.config import settings
from app.pipeline.zones.rule_engine import BoundingBox

log = logging.getLogger(__name__)

# COCO class 0. YOLOv8n is pretrained and needs no fine-tune for this
# (plan §3), which is why Bouncer 2 is not GPU work.
PERSON_CLASS_ID = 0

#: Boxes overlapping more than this are treated as one detection.
#:
#: **0.7, matching ultralytics' own predict default**, rather than the 0.45
#: common elsewhere. A lower threshold merges people who genuinely overlap —
#: two guards walking together become one — and losing a person here is
#: unrecoverable: the zone rule engine reads these boxes and has no later
#: stage to catch what they miss (FR-M03-13, risk R11). Keeping a
#: near-duplicate costs one extra point-in-polygon test; dropping a real
#: person costs an alert.
NMS_IOU_THRESHOLD = 0.7


@dataclass(frozen=True, slots=True)
class PersonDetection:
    """One person, in **normalised** frame coordinates.

    Normalised at the detector rather than downstream, because the zone engine
    compares against polygons stored in [0, 1] and M02 may switch to a
    sub-stream at a different resolution mid-run (FR-M02-01).
    """

    box: BoundingBox
    confidence: float


@runtime_checkable
class PersonDetector(Protocol):
    """The Bouncer 2 seam."""

    @property
    def impl_name(self) -> str: ...

    def detect(self, frame: np.ndarray) -> list[PersonDetection]:
        """Every person in the frame. Empty means the gate closes."""
        ...

    def retune(self, *, confidence: float) -> None:
        """Change the confidence bar at runtime — FR-M13-05.

        Part of the seam rather than a detail of the ONNX implementation: the
        pipeline retunes whatever detector it was given, and a detector that
        cannot be retuned would silently ignore an operator's change.
        """
        ...


def person_decision(confidences: list[float], threshold: float) -> tuple[bool, float]:
    """Does any detection clear the bar? Carried from the research script.

    Separated so the threshold logic is testable without a model, and so the
    two implementations cannot disagree about what "a person" means.
    """
    highest = max(confidences, default=0.0)
    return highest >= threshold, highest


def suppress_overlaps(
    boxes: list[list[float]],
    scores: list[float],
    score_threshold: float,
    iou_threshold: float = NMS_IOU_THRESHOLD,
) -> list[int]:
    """Indices of the boxes that survive non-maximum suppression.

    A free function so it can be tested against hand-built boxes with known
    overlap, rather than only against whatever a model emits — which is how the
    missing NMS went unnoticed until a real photo was put through it.

    `boxes` are `[x, y, w, h]`; the coordinate space does not matter as long as
    it is consistent, because IoU is scale-free.
    """
    if not boxes:
        return []
    import cv2

    kept = cv2.dnn.NMSBoxes(boxes, scores, score_threshold, iou_threshold)
    if len(kept) == 0:
        return []
    # OpenCV has returned `[[i], [j]]` and `[i, j]` across versions.
    return sorted(int(i) for i in np.array(kept).reshape(-1))


def decode_predictions(
    raw: np.ndarray,
    input_size: tuple[int, int],
    threshold: float,
    iou_threshold: float = NMS_IOU_THRESHOLD,
) -> list[PersonDetection]:
    """Turn YOLOv8's raw output into de-duplicated person detections.

    Verified against the exported model: `output0` is `[1, 84, 8400]` — four box
    values plus eighty COCO classes across 8400 anchors, **with no NMS**,
    because `export(format="onnx")` adds none and neither does `nigraan-ai`'s
    `export_onnx`. So the raw output holds a cluster of near-identical boxes per
    subject: measured, **37 detections for a photo of four people**, the top
    four differing only in the third decimal. After suppression, four.

    Nothing downstream would have crashed on that — the zone rule's `SET NX EX`
    claim means one occurrence still makes one incident — but every consumer
    would have been wrong about *how many people* it saw, and both the weapon
    sub-detector and Re-ID run per person (FR-M03-09).

    **A free function, not a method**, because the whole point of separating it
    was to test the tensor handling without a model — and `.onnx` is
    `.gitignore`d, so a test that needed a loaded session would fail on a fresh
    clone. Coordinates are normalised by the **model input** size, not the
    frame's: the resize has already happened.
    """
    predictions = np.squeeze(raw, axis=0)
    # **Which axis is which, decided by size.** YOLOv8 emits channels-first,
    # `(4 + classes, anchors)` — 84 x 8400 for COCO — and some other exporters
    # emit the transpose. Anchors always vastly outnumber channels in a real
    # model, so the larger axis is the anchor axis. A tensor where they are
    # comparable is not something any detector produces, and guessing at it
    # would decode 8400 "classes" from 84 "boxes" in silence.
    rows, cols = predictions.shape
    if min(rows, cols) * 2 > max(rows, cols):
        raise ValueError(
            f"cannot tell channels from anchors in a {rows}x{cols} output; "
            f"expected anchors to far outnumber the 4 + classes channels"
        )
    if rows < cols:
        predictions = predictions.T  # (anchors, 4 + classes)

    in_w, in_h = input_size
    boxes: list[list[float]] = []
    scores: list[float] = []

    for row in predictions:
        class_scores = row[4:]
        if class_scores.size <= PERSON_CLASS_ID:
            continue
        confidence = float(class_scores[PERSON_CLASS_ID])
        if confidence < threshold:
            continue
        # Only if person is the strongest class — otherwise a dog scoring 0.3
        # on "person" walks into a restricted zone.
        if int(np.argmax(class_scores)) != PERSON_CLASS_ID:
            continue

        cx, cy, w, h = (float(v) for v in row[:4])
        boxes.append([cx - w / 2, cy - h / 2, w, h])
        scores.append(confidence)

    return [
        PersonDetection(
            box=BoundingBox(
                x1=max(0.0, boxes[i][0] / in_w),
                y1=max(0.0, boxes[i][1] / in_h),
                x2=min(1.0, (boxes[i][0] + boxes[i][2]) / in_w),
                y2=min(1.0, (boxes[i][1] + boxes[i][3]) / in_h),
            ),
            confidence=scores[i],
        )
        for i in suppress_overlaps(boxes, scores, threshold, iou_threshold)
    ]


class NoPersonDetector:
    """The fallback: detects nothing, and says so loudly.

    **Closes the gate rather than opening it**, which is the opposite of every
    other recall-biased default in the cascade — and deliberately so. The other
    gates pass on doubt because a later stage will still look. This one feeds
    the zone rule engine, which has no later stage: a fabricated box becomes an
    Intrusion incident with a guard dispatched to nobody.
    """

    impl_name = "none"

    def __init__(self) -> None:
        log.warning(
            "IMPL=none — Bouncer 2 has no person model, so no person is ever detected "
            "and **no Intrusion can fire** (FR-M03-08 needs a ground point). Export "
            "yolov8n.onnx to %s to enable it.",
            settings.PERSON_MODEL_PATH,
        )

    def detect(self, frame: np.ndarray) -> list[PersonDetection]:  # noqa: ARG002
        return []

    def retune(self, *, confidence: float) -> None:  # noqa: ARG002
        """Accepted and ignored. There is no model to apply a threshold to, and
        raising here would make a configuration change fail on a deployment
        whose only fault is a missing weights file."""


class OnnxPersonDetector:
    """YOLOv8n, exported to ONNX, run on CPU."""

    impl_name = "onnx"

    def __init__(self, weights: Path, confidence: float | None = None) -> None:
        import onnxruntime as ort

        self._threshold = confidence if confidence is not None else settings.PERSON_CONF_THRESHOLD
        options = ort.SessionOptions()
        # See `PERSON_INTRA_OP_THREADS`: the library default of 0 gives every
        # inference a thread per core, and this process runs one inference per
        # camera concurrently against a shared session.
        options.intra_op_num_threads = settings.PERSON_INTRA_OP_THREADS
        # Sleep between jobs: idle spinning took cores from Tier-2 (D67).
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self._session = ort.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._input_name = self._session.get_inputs()[0].name
        shape = self._session.get_inputs()[0].shape
        # YOLOv8 exports as (1, 3, H, W); a dynamic axis comes back as a string.
        self._size = (
            int(shape[3]) if isinstance(shape[3], int) else 640,
            int(shape[2]) if isinstance(shape[2], int) else 640,
        )
        log.info("Bouncer 2 loaded %s at %sx%s", weights.name, *self._size)

    def retune(self, *, confidence: float) -> None:
        """Swap the confidence bar. Read per call in `decode_predictions`, so
        this takes effect on the very next frame and the loaded session — the
        expensive part — is untouched."""
        self._threshold = confidence

    def detect(self, frame: np.ndarray) -> list[PersonDetection]:
        import cv2

        blob = cv2.resize(frame, self._size)
        blob = cv2.cvtColor(blob, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))[None, ...]

        raw = self._session.run(None, {self._input_name: blob})[0]
        return self._decode(raw)

    def _decode(self, raw: np.ndarray) -> list[PersonDetection]:
        return decode_predictions(raw, self._size, self._threshold)


def build_person_detector() -> PersonDetector:
    """The configured detector, or the honest fallback."""
    weights = Path(settings.PERSON_MODEL_PATH)
    if not weights.is_file():
        return NoPersonDetector()
    try:
        return OnnxPersonDetector(weights)
    except Exception:
        log.exception("could not load %s; falling back to no person detection", weights)
        return NoPersonDetector()

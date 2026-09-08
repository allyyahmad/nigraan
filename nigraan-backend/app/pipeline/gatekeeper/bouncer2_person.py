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


def person_decision(confidences: list[float], threshold: float) -> tuple[bool, float]:
    """Does any detection clear the bar? Carried from the research script.

    Separated so the threshold logic is testable without a model, and so the
    two implementations cannot disagree about what "a person" means.
    """
    highest = max(confidences, default=0.0)
    return highest >= threshold, highest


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


class OnnxPersonDetector:
    """YOLOv8n, exported to ONNX, run on CPU."""

    impl_name = "onnx"

    def __init__(self, weights: Path, confidence: float | None = None) -> None:
        import onnxruntime as ort

        self._threshold = confidence if confidence is not None else settings.PERSON_CONF_THRESHOLD
        self._session = ort.InferenceSession(str(weights), providers=["CPUExecutionProvider"])
        self._input_name = self._session.get_inputs()[0].name
        shape = self._session.get_inputs()[0].shape
        # YOLOv8 exports as (1, 3, H, W); a dynamic axis comes back as a string.
        self._size = (
            int(shape[3]) if isinstance(shape[3], int) else 640,
            int(shape[2]) if isinstance(shape[2], int) else 640,
        )
        log.info("Bouncer 2 loaded %s at %sx%s", weights.name, *self._size)

    def detect(self, frame: np.ndarray) -> list[PersonDetection]:
        import cv2

        height, width = frame.shape[:2]
        blob = cv2.resize(frame, self._size)
        blob = cv2.cvtColor(blob, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))[None, ...]

        raw = self._session.run(None, {self._input_name: blob})[0]
        return self._decode(raw, width, height)

    def _decode(self, raw: np.ndarray, width: int, height: int) -> list[PersonDetection]:
        """YOLOv8 emits (1, 4 + classes, boxes) with xywh in input pixels.

        Kept separate from the session call so the tensor shape handling can be
        tested against a synthetic output — the alternative is only ever
        exercising it against a model nobody has yet.
        """
        predictions = np.squeeze(raw, axis=0)
        if predictions.shape[0] < predictions.shape[1]:
            predictions = predictions.T  # (boxes, 4 + classes)

        detections: list[PersonDetection] = []
        in_w, in_h = self._size

        for row in predictions:
            scores = row[4:]
            if scores.size <= PERSON_CLASS_ID:
                continue
            confidence = float(scores[PERSON_CLASS_ID])
            if confidence < self._threshold:
                continue
            # Only if person is the strongest class — otherwise a dog scoring
            # 0.3 on "person" walks into a restricted zone.
            if int(np.argmax(scores)) != PERSON_CLASS_ID:
                continue

            cx, cy, w, h = (float(v) for v in row[:4])
            detections.append(
                PersonDetection(
                    box=BoundingBox(
                        x1=max(0.0, (cx - w / 2) / in_w),
                        y1=max(0.0, (cy - h / 2) / in_h),
                        x2=min(1.0, (cx + w / 2) / in_w),
                        y2=min(1.0, (cy + h / 2) / in_h),
                    ),
                    confidence=confidence,
                )
            )
        return detections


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

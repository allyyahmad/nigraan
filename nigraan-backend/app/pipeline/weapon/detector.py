"""The weapon sub-detector — FR-M03-09, task 5.9a.

**A YOLO export, decoded over whichever classes are weapons.** Two sources, in
order:

1. **A weapon model** at `WEAPON_MODEL_PATH`, with `weapon_classes.json` beside
   it mapping class ids to names (`{"classes": {"0": "pistol", "1": "knife"}}`).
   This is what task 5.9b's fine-tune on Roboflow / ACF / Sohas produces.
   **It does not exist yet.**
2. **Bouncer 2's COCO YOLOv8n**, decoding class 43, `knife`. Pretrained, CPU,
   no training — plan §3's "pretrained YOLO gives a working demo". It is a real
   signal and a partial one: **COCO has no firearm class**, so a pistol is
   invisible to it. The start-up log says exactly that, at WARN, so a
   deployment running on the fallback cannot believe it detects guns.

**Normalised boxes, like every detector here**, so the carrier test against a
person box and the guard-zone polygon need no knowledge of frame size.

**Never an alert source** (BDR-007). This module only finds weapons; what a
finding is allowed to do is decided in `branch.py` and, for the incident, M06.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, runtime_checkable

import numpy as np

from app.core.config import settings
from app.pipeline.gatekeeper.bouncer2_person import suppress_overlaps
from app.pipeline.zones.rule_engine import BoundingBox

log = logging.getLogger(__name__)

#: COCO's only weapon class. (34 is `baseball bat`, which is not one.)
COCO_KNIFE = 43
COCO_WEAPONS = {COCO_KNIFE: "knife"}

WEAPON_CLASSES_NAME = "weapon_classes.json"


@dataclass(frozen=True, slots=True)
class WeaponDetection:
    box: BoundingBox
    confidence: float
    label: str


@runtime_checkable
class WeaponDetector(Protocol):
    @property
    def impl_name(self) -> str: ...

    def detect(self, frame: np.ndarray) -> list[WeaponDetection]: ...


def decode_weapons(
    raw: np.ndarray,
    input_size: tuple[int, int],
    classes: dict[int, str],
    threshold: float,
) -> list[WeaponDetection]:
    """YOLOv8 raw output → weapon detections, suppressed per class.

    A free function for the reason `decode_predictions` is one: the tensor
    handling is tested without a model, and `.onnx` is git-ignored.

    **The weapon class must be the anchor's strongest**, as person must be in
    Bouncer 2: otherwise a hand scoring 0.4 on `knife` behind its 0.9 on
    `person` becomes a weapon on every frame anyone is holding anything.
    """
    predictions = np.squeeze(raw, axis=0)
    rows, cols = predictions.shape
    if min(rows, cols) * 2 > max(rows, cols):
        raise ValueError(f"cannot tell channels from anchors in a {rows}x{cols} output")
    if rows < cols:
        predictions = predictions.T

    in_w, in_h = input_size
    class_scores = predictions[:, 4:]
    best = np.argmax(class_scores, axis=1)
    found: list[WeaponDetection] = []
    for class_id, label in classes.items():
        if class_id >= class_scores.shape[1]:
            continue
        mask = (best == class_id) & (class_scores[:, class_id] >= threshold)
        if not mask.any():
            continue
        rows_ = predictions[mask]
        scores = class_scores[mask, class_id].astype(float).tolist()
        boxes = [
            [float(cx - w / 2), float(cy - h / 2), float(w), float(h)]
            for cx, cy, w, h in rows_[:, :4]
        ]
        for i in suppress_overlaps(boxes, scores, threshold):
            x, y, w, h = boxes[i]
            found.append(
                WeaponDetection(
                    box=BoundingBox(
                        x1=max(0.0, x / in_w),
                        y1=max(0.0, y / in_h),
                        x2=min(1.0, (x + w) / in_w),
                        y2=min(1.0, (y + h) / in_h),
                    ),
                    confidence=scores[i],
                    label=label,
                )
            )
    return found


class OnnxWeaponDetector:
    """A YOLOv8 ONNX export, decoded over `classes`."""

    def __init__(self, weights: Path, classes: dict[int, str], *, impl_name: str) -> None:
        import onnxruntime as ort

        if not classes:
            raise ValueError("a weapon detector needs at least one weapon class")
        if any("intrusion" in name.lower() for name in classes.values()):
            raise ValueError("Intrusion is a zone rule, not a detector class (BDR-003)")
        self.classes = dict(classes)
        self._impl = impl_name
        self._threshold = settings.WEAPON_CONF_THRESHOLD
        options = ort.SessionOptions()
        options.intra_op_num_threads = settings.WEAPON_INTRA_OP_THREADS
        self._session = ort.InferenceSession(
            str(weights), sess_options=options, providers=["CPUExecutionProvider"]
        )
        model_input = self._session.get_inputs()[0]
        self._input_name = model_input.name
        shape = model_input.shape
        self._size = (
            int(shape[3]) if isinstance(shape[3], int) else 640,
            int(shape[2]) if isinstance(shape[2], int) else 640,
        )

    @property
    def impl_name(self) -> str:
        return self._impl

    def detect(self, frame: np.ndarray) -> list[WeaponDetection]:
        import cv2

        # Bouncer 2's preprocessing exactly — the fallback *is* Bouncer 2's
        # model, and a weapon export from the same Ultralytics pipeline takes
        # the same input.
        blob = cv2.resize(frame, self._size)
        blob = cv2.cvtColor(blob, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        blob = np.transpose(blob, (2, 0, 1))[None, ...]
        raw = self._session.run(None, {self._input_name: blob})[0]
        return decode_weapons(raw, self._size, self.classes, self._threshold)


class NoWeaponDetector:
    """Detects nothing. A missing detector must never invent a weapon —
    a weapon signal raises priority, and a fabricated one raises it falsely."""

    impl_name = "none"

    def detect(self, frame: np.ndarray) -> list[WeaponDetection]:  # noqa: ARG002
        return []


def load_weapon_classes(weights: Path) -> dict[int, str]:
    path = weights.parent / WEAPON_CLASSES_NAME
    if not path.is_file():
        raise FileNotFoundError(
            f"{path} is missing — a weapon model's class ids are not knowable from the graph"
        )
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {int(k): str(v) for k, v in raw["classes"].items()}


def build_weapon_detector() -> WeaponDetector:
    """The weapon model, else COCO's knife class if `WEAPON_COCO_FALLBACK` allows it,
    else nothing — each logged."""
    weights = Path(settings.WEAPON_MODEL_PATH)
    if weights.is_file():
        try:
            detector = OnnxWeaponDetector(weights, load_weapon_classes(weights), impl_name="onnx")
            log.info(
                "weapon detector IMPL=onnx loaded from %s, classes %s",
                weights,
                sorted(detector.classes.values()),
            )
            return detector
        except Exception:
            log.exception(
                "could not load the weapon model at %s; trying the COCO fallback", weights
            )

    if not settings.WEAPON_COCO_FALLBACK:
        log.warning(
            "weapon detector IMPL=none — no weapon model at %s, and the COCO knife "
            "fallback is off (WEAPON_COCO_FALLBACK=false); no weapon signal will be raised",
            weights,
        )
        return NoWeaponDetector()

    coco = Path(settings.PERSON_MODEL_PATH)
    if coco.is_file():
        try:
            detector = OnnxWeaponDetector(coco, COCO_WEAPONS, impl_name="coco-knife")
            log.warning(
                "weapon detector IMPL=coco-knife — no weapon model at %s, so the COCO "
                "YOLOv8n runs with its one weapon class, `knife`. **COCO has no firearm "
                "class: pistols and rifles are not detected** until task 5.9b's fine-tune "
                "is installed.",
                weights,
            )
            return detector
        except Exception:
            log.exception("could not load %s as the COCO weapon fallback", coco)

    log.warning("weapon detector IMPL=none — no model; no weapon signal will ever be raised")
    return NoWeaponDetector()


__all__ = [
    "COCO_KNIFE",
    "NoWeaponDetector",
    "OnnxWeaponDetector",
    "WeaponDetection",
    "WeaponDetector",
    "build_weapon_detector",
    "decode_weapons",
    "load_weapon_classes",
]

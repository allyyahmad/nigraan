"""The backend's gatekeeper cascade, reproduced for training (review item 3.1).

Tier-1 only ever scores frames that passed motion (MOG2), person (YOLOv8n) and chaos
(optical flow). Training on every stack teaches it scenes it never sees and under-represents
the busy ones that cause false alarms, so training and evaluation filter with the same gates.

**These numbers are copied from `nigraan-backend/app/pipeline/gatekeeper/` and
`app/core/config.py`.** `tests/test_training_matches_backend.py` fails if the backend moves
and this file does not.

Two deliberate differences, both small: the person check runs only at the moments a stack is
taken (batched on the GPU afterwards), and the chaos gate sees every frame that passed motion
rather than only those that also had a person. The low-light enhancement is not applied.

Pasted into the Tier-1 notebook by its builder; needs only numpy and OpenCV.
"""

from __future__ import annotations

import cv2
import numpy as np

GATE_FPS = 5.0  # a 15 fps pipeline with the default frame skip of 3
MOTION_MIN_RATIO = 0.02
MOTION_MAX_RATIO = 0.60
MOTION_SIZE = (640, 360)
MOTION_WARMUP_FRAMES = 30
MOTION_HISTORY = 500
MOTION_VAR_THRESHOLD = 16.0
MOTION_KERNEL = 5
PERSON_CONF = 0.25
PERSON_IMGSZ = 320
CHAOS_THRESHOLD = 0.08
CHAOS_SIZE = (320, 180)
CHAOS_MIN_MAGNITUDE = 0.5


def shrink_to_fit(frame: np.ndarray, size: tuple[int, int] = MOTION_SIZE) -> np.ndarray:
    """Shrink to fit inside `size`, keeping the shape; never enlarge (backend task 3.91)."""
    h, w = frame.shape[:2]
    scale = min(size[0] / w, size[1] / h)
    if scale >= 1.0:
        return frame
    return cv2.resize(
        frame, (int(round(w * scale)), int(round(h * scale))), interpolation=cv2.INTER_AREA
    )


def chaos_score(magnitudes: np.ndarray, angles: np.ndarray) -> float:
    """Speed times disagreement of direction, in [0, 1]."""
    moving = magnitudes > CHAOS_MIN_MAGNITUDE
    if not np.any(moving):
        return 0.0
    directions = angles[moving]
    coherence = float(np.hypot(np.mean(np.cos(directions)), np.mean(np.sin(directions))))
    speed = float(min(np.mean(magnitudes[moving]) / 10.0, 1.0))
    return float(min(max(speed * (1.0 - coherence), 0.0), 1.0))


class CheapGates:
    """Motion then chaos for one video, fed one BGR frame at a time at `GATE_FPS`."""

    def __init__(self) -> None:
        self.subtractor = cv2.createBackgroundSubtractorMOG2(
            history=MOTION_HISTORY, varThreshold=MOTION_VAR_THRESHOLD, detectShadows=True
        )
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (MOTION_KERNEL, MOTION_KERNEL))
        self.seen = 0
        self.previous: np.ndarray | None = None

    def motion(self, frame: np.ndarray) -> bool:
        self.seen += 1
        h, w = frame.shape[:2]
        if w > MOTION_SIZE[0] or h > MOTION_SIZE[1]:
            frame = cv2.resize(frame, MOTION_SIZE)
        mask = self.subtractor.apply(frame)
        _, binary = cv2.threshold(mask, 200, 255, cv2.THRESH_BINARY)
        cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, self.kernel)
        cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_DILATE, self.kernel)
        if self.seen < MOTION_WARMUP_FRAMES:
            return True  # a cold background model passes everything, as the backend does
        ratio = np.count_nonzero(cleaned) / cleaned.size
        return MOTION_MIN_RATIO <= ratio <= MOTION_MAX_RATIO

    def chaos(self, frame: np.ndarray) -> bool:
        grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        small = cv2.resize(grey, CHAOS_SIZE)
        previous, self.previous = self.previous, small
        if previous is None:
            return True
        flow = cv2.calcOpticalFlowFarneback(previous, small, None, 0.5, 3, 15, 3, 5, 1.2, 0)
        magnitudes, angles = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        return chaos_score(magnitudes, angles) >= CHAOS_THRESHOLD

    def __call__(self, frame: np.ndarray) -> bool:
        return self.motion(frame) and self.chaos(frame)

"""Tier-2's clip buffers, FR-M03-06.

**Two buffers, one per kind of classifier.** `ResampledClipBuffer` (below) is
what the trained VideoMAE v4 consumes — 8 fps by timestamp, short side 256,
person boxes attached — and `VideoMAEClassifier.make_clip_buffer()` builds it
from the model's own `tier2_config.json`. `ClipBuffer` is the generic
16-most-recent-frames ring the scripted stand-in uses; what follows describes it.

---

`ClipBuffer` — the 16-frame window for a classifier with no recipe of its own.

**Not the evidence buffer, and not built from it.** `EvidenceBuffer` holds JPEGs
at 5 fps for clip extraction; decoding sixteen of them on every escalation would
spend Tier-2's latency budget on JPEG, and its frame rate is set for operators
watching footage rather than for what the model was trained on. This holds the
pipeline's own sampled frames, already at Tier-2's input size, so escalation
costs a list copy.

**Which frames.** One per frame the gatekeeper *looked at* — every frame that
survived frame skip, whether or not a later gate dropped it. At 25 fps with a
stride of 3 that is ~8 fps, so sixteen frames span **~2 seconds**, which is what
VideoMAE's usual sampling (16 frames at stride 4 from 30 fps) spans too. Pushing
only frames that reached Tier-1 would give a clip with holes wherever Bouncer 3
dropped a frame, and the model would see time jump.

**The most recent sixteen, not sixteen "around" the trigger.** FR-M03-06 says
"surrounding", but waiting for post-trigger frames costs ~1 s at 8 fps, and the
module NFR is 1.8 s from trigger to publish with 1.5 s of that already Tier-2's.
By the time K of N samples have accumulated the event has been under way for
seconds, so the trailing window is inside it.

**Bounded memory.** 16 × 224 × 224 × 3 bytes = **2.4 MB per camera**, next to
an evidence ring budgeted in tens of megabytes. M02-R2 is memory exhaustion on
the edge box, which is why this is a `deque(maxlen=...)` and nothing larger.
"""

from __future__ import annotations

import threading
from collections import deque

import cv2
import numpy as np

#: The generic buffer's shape — VideoMAE-base's native 16 frames at 224 px.
TIER2_NUM_FRAMES = 16
TIER2_INPUT_SIZE = 224


class ClipBuffer:
    """Per camera, owned by that camera's pipeline task. Not thread-safe."""

    __slots__ = ("_frames", "size")

    def __init__(self, num_frames: int = TIER2_NUM_FRAMES, size: int = TIER2_INPUT_SIZE) -> None:
        if num_frames < 1:
            raise ValueError("a clip needs at least one frame")
        self._frames: deque[np.ndarray] = deque(maxlen=num_frames)
        self.size = size

    def __len__(self) -> int:
        return len(self._frames)

    @property
    def is_full(self) -> bool:
        return len(self._frames) == self._frames.maxlen

    def push(self, frame_bgr: np.ndarray) -> None:
        """Add one BGR frame from OpenCV, stored as RGB at Tier-2's input size.

        Resized whole rather than centre-cropped, the same as Tier-1 and the
        same as `model_contract.prepare_clip_frame`: on a 16:9 CCTV frame a
        square centre crop discards 44 % of the width, and an assault at the
        edge of a car park is still an assault.
        """
        small = cv2.resize(frame_bgr, (self.size, self.size), interpolation=cv2.INTER_AREA)
        self._frames.append(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))

    def snapshot(self) -> np.ndarray | None:
        """(T, H, W, 3) uint8, or `None` before a full clip exists.

        **A short clip is refused rather than padded.** Repeating frames to fill
        sixteen would show the model a scene in which nothing moves for half the
        clip, and a temporal model reads stillness as evidence. The caller
        treats `None` as Tier-2 unavailable — FR-M03-17, `UNCLASSIFIED` — which
        is honest about what happened.
        """
        if not self.is_full:
            return None
        return np.stack(self._frames, axis=0)

    def reset(self) -> None:
        """On reconnect: frames from either side of a gap are not one clip."""
        self._frames.clear()


# ── Tier-2 v4: resampled by timestamp, stored as the model was trained ───────


class Tier2Clip:
    """A clip as `VideoMAEClassifier` consumes it: stored frames and the person
    boxes found on each, in the stored frame's pixels (`None` where Bouncer 2
    did not run on that frame)."""

    __slots__ = ("frames", "boxes")

    def __init__(self, frames: list[np.ndarray], boxes: list[list | None]) -> None:
        self.frames = frames
        self.boxes = boxes

    def __len__(self) -> int:
        return len(self.frames)


class ResampledClipBuffer:
    """`tier2_infer.Tier2Stream`'s ring, fed by the pipeline — per camera.

    - **8 fps by timestamp**, the extraction rule the training frames were
      made with: keep a frame when `t >= next_t`, then advance `next_t` by
      1/fps. A pause longer than a second clears the ring rather than
      stitching both sides of it into one clip — the reference only re-anchors,
      but a clip spanning a reconnect is two scenes.
    - **Stored at short side 256** (area resize), BGR, exactly `store()`.
    - **Person boxes from Bouncer 2**, scaled into the stored frame and filtered
      at the training detector's confidence (0.30). The reference ran its own
      YOLOv8n at 320 px on every window frame; the cascade has already run the
      same network on most of them, and a second pass per frame would spend
      Tier-2's whole latency budget on detection.

    Holds one window (31 frames, ~3.9 s) per evaluation window requested, so
    memory is ~11 MB per camera at 640x360 for the default single window.
    """

    __slots__ = ("config", "_frames", "_boxes", "_next_t", "_last_t", "_mutex")

    def __init__(self, config, *, history_frames: int | None = None) -> None:
        self.config = config
        maxlen = max(config.window_frames, history_frames or 0)
        self._frames: deque[np.ndarray] = deque(maxlen=maxlen)
        self._boxes: deque[list | None] = deque(maxlen=maxlen)
        self._next_t: float | None = None
        self._last_t: float | None = None
        # Tier-2's thread reads the newest clip while the camera's thread pushes.
        self._mutex = threading.Lock()

    def __len__(self) -> int:
        return len(self._frames)

    @property
    def is_full(self) -> bool:
        return len(self._frames) >= self.config.window_frames

    def reset(self) -> None:
        with self._mutex:
            self._frames.clear()
            self._boxes.clear()
        self._next_t = None
        self._last_t = None

    def store(self, frame_bgr: np.ndarray) -> np.ndarray:
        """`Tier2Classifier.store`: short side to 256, area interpolation."""
        h, w = frame_bgr.shape[:2]
        s = self.config.store_short_side / min(h, w)
        return cv2.resize(
            frame_bgr, (int(round(w * s)), int(round(h * s))), interpolation=cv2.INTER_AREA
        )

    def push(self, frame_bgr: np.ndarray, t: float, people=None) -> bool:
        """Offer a frame at `t` seconds with Bouncer 2's detections, if it ran.

        `people` is a list of `PersonDetection` (normalised boxes) or `None`
        when the cascade stopped before Bouncer 2 on this frame.
        """
        if self._last_t is not None and (t - self._last_t > 1.0 or t < self._last_t):
            self.reset()
        self._last_t = t
        if self._next_t is None:
            self._next_t = t
        if t + 1e-9 < self._next_t:
            return False
        stored = self.store(frame_bgr)
        boxes = _scaled_boxes(people, stored, self.config.person_conf)
        with self._mutex:
            self._frames.append(stored)
            self._boxes.append(boxes)
        self._next_t += 1.0 / self.config.extract_fps
        return True

    def snapshot(self) -> Tier2Clip | None:
        """The buffered clip, or `None` before one window's worth exists."""
        with self._mutex:
            if not self.is_full:
                return None
            return Tier2Clip(list(self._frames), list(self._boxes))


def _scaled_boxes(people, stored: np.ndarray, min_conf: float) -> list | None:
    if people is None:
        return None
    h, w = stored.shape[:2]
    return [
        [p.box.x1 * w, p.box.y1 * h, p.box.x2 * w, p.box.y2 * h]
        for p in people
        if p.confidence >= min_conf
    ]


__all__ = ["ClipBuffer", "ResampledClipBuffer", "Tier2Clip"]

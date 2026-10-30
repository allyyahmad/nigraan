"""`ResampledStackBuilder` — Tier-1 v3's motion stack, built as it was trained.

    frames (any fps) ─► 10 fps by timestamp ─► grey 160 → 224, blur 3
                     ─► [ |g_t − g_(t−2)|·4 , |g_t − g_(t−5)|·4 , |g_t − g_(t−10)|·4 ]

**The recipe is the model's, read from `preprocessing.json`**, and this is a
line-for-line port of `nigraan-ai/tier1_backend/tier1_infer.py`'s `prep`,
`make_stack` and `push` — `tests/test_model_parity.py` feeds both the same
frames and asserts identical stacks. It differs from `MotionStackBuilder`, the
heuristic's builder, in three ways that each matter to the model:

- **Resampled by timestamp, not by frame count.** Offsets 2/5/10 mean 0.2, 0.5
  and 1.0 seconds at 10 fps whatever the camera delivers. Counting decoded
  frames would make the same offsets mean different time spans on a 25 fps and
  a 10 fps camera, and the model saw only one of them.
- **Fed every decoded frame**, not only the frames the gatekeeper sampled — the
  10 fps resample needs frames to choose from, and frame-skip 3 on a 10 fps
  camera leaves 3.3.
- **Motion only.** No raw-frame channel: the v3 model was trained without one,
  which is M03-R1's mitigation for learning the room rather than the action.
  Drift **D63** against FR-M03-03's example composite.

**One change from the reference, for live streams.** The reference starts its
resampling counter at zero, which assumes video time starting at 0 s. A live
camera's timestamps are wall-clock seconds, and the counter would accept every
frame for decades before catching up. This builder anchors the counter to the
first frame it sees, and re-anchors — dropping history — after a gap of more
than a second, the same rule `tier2_infer.Tier2Stream` uses.
"""

from __future__ import annotations

import math
from collections import deque

import cv2
import numpy as np

from app.pipeline.model_manifest import Tier1Recipe

#: A pause longer than this breaks the stack: the frames either side of it are
#: not 0.2 / 0.5 / 1.0 s apart.
MAX_GAP_SECONDS = 1.0


class ResampledStackBuilder:
    """Per camera. Not thread-safe; one camera's pipeline task owns it."""

    __slots__ = ("recipe", "_buf", "_next_k", "_last_t")

    def __init__(self, recipe: Tier1Recipe) -> None:
        self.recipe = recipe
        self._buf: deque[np.ndarray] = deque(maxlen=recipe.history)
        self._next_k: int | None = None
        self._last_t: float | None = None

    @property
    def is_warm(self) -> bool:
        return len(self._buf) == self._buf.maxlen

    def reset(self) -> None:
        self._buf.clear()
        self._next_k = None
        self._last_t = None

    def prep(self, frame_bgr: np.ndarray) -> np.ndarray:
        """`tier1_infer.Tier1Screener.prep`, exactly."""
        r = self.recipe
        g = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY) if frame_bgr.ndim == 3 else frame_bgr
        g = cv2.resize(g, (r.pre_size, r.pre_size), interpolation=cv2.INTER_AREA)
        g = cv2.resize(g, (r.size, r.size), interpolation=cv2.INTER_LINEAR)
        return cv2.GaussianBlur(g, (r.blur, r.blur), 0) if r.blur else g

    def push(self, frame_bgr: np.ndarray, t: float) -> bool:
        """Offer one frame at time `t` seconds. True if the 10 fps resample kept it."""
        fps = self.recipe.target_fps
        if self._last_t is not None and (t - self._last_t > MAX_GAP_SECONDS or t < self._last_t):
            self.reset()
        if self._next_k is None:
            # Anchor: the first frame is sample `floor(t·fps)`.
            self._next_k = math.floor(t * fps + 1e-9)
        # No epsilon: the reference compares exactly, and a frame on a float
        # boundary must be kept or dropped the same way it was in training.
        if t * fps < self._next_k:
            self._last_t = t
            return False
        self._next_k += 1
        self._last_t = t
        self._buf.append(self.prep(frame_bgr))
        return True

    def stack(self) -> np.ndarray | None:
        """`tier1_infer.Tier1Screener.make_stack`, or `None` while cold."""
        if not self.is_warm:
            return None
        cur = self._buf[-1].astype(np.int16)
        gain = self.recipe.gain
        channels = [
            np.clip(np.abs(cur - self._buf[-1 - o].astype(np.int16)) * gain, 0, 255).astype(
                np.uint8
            )
            for o in self.recipe.offsets
        ]
        return np.stack(channels, axis=-1)


__all__ = ["MAX_GAP_SECONDS", "ResampledStackBuilder"]

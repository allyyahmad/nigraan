"""`MotionStackBuilder` — the 3-channel temporal composite Tier-1 consumes.

    [ frame_t , |frame_t − frame_(t−5)| , |frame_t − frame_(t−10)| ]

**Why a stack and not a frame.** BDR-002 restructured Tier-1 from a single-frame
six-class classifier into a binary screener over this composite, because a
single frame cannot show motion and the labels available cannot support
frame-level class training. Two difference channels at different baselines is
the cheapest thing that carries "something is moving, and it kept moving":

- the **short** baseline (5 frames) catches fast movement;
- the **long** baseline (10 frames) separates sustained motion from a flicker,
  a lighting step or a compression artefact, which appear in one and not both.

**Numpy only.** No GPU, no model, no OpenCV — see plan §3, where this is listed
as "frame arithmetic". It runs on the edge box alongside everything else, and
the whole point of the gatekeeper is that the stages before Tier-1 are cheap.

**The ring buffer is bounded and per-camera.** It holds exactly the frames the
two baselines need and no more, because M02-R2 is memory exhaustion on the edge
host and a builder that quietly retained history would be a second unbounded
buffer next to the one that already has a byte budget.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

# Frame offsets for the two difference channels, in frames back from current.
SHORT_BASELINE = 5
LONG_BASELINE = 10


@dataclass(slots=True)
class MotionStackBuilder:
    """Per-camera. Feed it frames in order; it yields stacks once warm.

    Not thread-safe, and deliberately not: one builder belongs to one camera's
    pipeline task, and adding a lock would only hide a caller that is sharing it
    across cameras — which would interleave two cameras' frames into one stack
    and produce a composite of nothing real.
    """

    short_baseline: int = SHORT_BASELINE
    long_baseline: int = LONG_BASELINE

    _frames: deque[np.ndarray] = field(default_factory=deque, init=False, repr=False)

    def __post_init__(self) -> None:
        if not 0 < self.short_baseline < self.long_baseline:
            raise ValueError(
                f"need 0 < short ({self.short_baseline}) < long ({self.long_baseline})"
            )
        # +1 for the current frame itself.
        self._frames = deque(maxlen=self.long_baseline + 1)

    # ── state ─────────────────────────────────────────────────────────────────

    @property
    def is_warm(self) -> bool:
        """True once enough history exists to build a stack.

        A cold builder returns `None` rather than a stack padded with repeated
        frames. Padding would make the difference channels zero and hand Tier-1
        a confident "nothing is happening" for the first ten frames after every
        camera reconnect — precisely when something may well be happening.
        """
        return len(self._frames) == self._frames.maxlen

    def reset(self) -> None:
        """Drop history. Call on reconnect: frames from either side of a gap are
        not adjacent in time, and differencing across the gap invents motion."""
        self._frames.clear()

    # ── the work ──────────────────────────────────────────────────────────────

    def push(self, frame: np.ndarray) -> np.ndarray | None:
        """Add a frame; return the stack if one can be built yet.

        `frame` is a single-channel (H, W) or (H, W, 1) greyscale image of
        `uint8`. Greyscale because the difference channels are about *where*
        pixels changed, not about colour — and three colour channels would
        triple the arithmetic for a signal Tier-1 does not use.
        """
        grey = self._as_grey(frame)

        if self._frames and grey.shape != self._frames[-1].shape:
            # A resolution change means the stream restarted or switched
            # sub-stream. Differencing across it is meaningless.
            self.reset()

        self._frames.append(grey)
        if not self.is_warm:
            return None
        return self._build()

    def _build(self) -> np.ndarray:
        current = self._frames[-1]
        short = self._frames[-1 - self.short_baseline]
        long = self._frames[-1 - self.long_baseline]

        # int16 first: uint8 subtraction wraps, so 10 - 20 becomes 246 and a
        # small darkening reads as a large change. This is the classic silent
        # bug in frame differencing and it produces a screener that fires on
        # shadows.
        short_diff = np.abs(current.astype(np.int16) - short.astype(np.int16)).astype(np.uint8)
        long_diff = np.abs(current.astype(np.int16) - long.astype(np.int16)).astype(np.uint8)

        return np.stack([current, short_diff, long_diff], axis=2)

    @staticmethod
    def _as_grey(frame: np.ndarray) -> np.ndarray:
        if frame.ndim == 3 and frame.shape[2] == 1:
            frame = frame[:, :, 0]
        if frame.ndim != 2:
            raise ValueError(f"expected greyscale (H, W) or (H, W, 1), got {frame.shape}")
        if frame.dtype != np.uint8:
            raise ValueError(f"expected uint8 frames, got {frame.dtype}")
        return frame

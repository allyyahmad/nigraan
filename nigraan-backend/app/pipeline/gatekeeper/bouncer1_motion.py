"""Bouncer 1 — MOG2 motion gate — FR-M03-02, task 3.4.

The cheapest stage, and the one that does most of the work: on a quiet camera it
discards nearly every frame before anything more expensive runs. The whole
CPU-viability argument (SC-2, SC-3) rests on this being both cheap and
recall-biased.

**A band, not a floor.** Motion below 2 % is noise — a leaf, sensor grain, a
compression artefact. Motion above 60 % is the *camera* moving, not the scene:
someone knocked it, the exposure jumped, the stream glitched. Both are rejected,
and rejecting the top of the band is the half people forget — without it a
camera being repositioned floods the pipeline with frames that are entirely
"motion".

**Ported from `nigraan-ai/training/run_two_stage_gatekeeper.py`, not imported.**
The research package produces `.onnx` and runs nothing in production (README,
plan §7). The thresholds *and the mask processing* are carried across verbatim,
because the two must not disagree about what a passing frame is — and the first
version of this port did disagree: it dropped the morphological open-and-dilate,
which measures MOG2's speckle rather than the subject and shrinks every ratio.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum

import cv2
import numpy as np

log = logging.getLogger(__name__)


class MotionVerdict(str, Enum):
    """Why a frame was let through or turned away.

    Three outcomes rather than a boolean because "nothing moved" and "everything
    moved" are different faults with different fixes, and the funnel chart is
    unreadable if they are the same number.
    """

    STILL = "STILL"  # below the floor: nothing worth looking at
    MOTION = "MOTION"  # inside the band: pass
    SCENE_CHANGE = "SCENE_CHANGE"  # above the ceiling: the camera moved


@dataclass(slots=True)
class MotionGateConfig:
    # FR-M03-02's band, carried from the research script verbatim.
    min_ratio: float = 0.02
    max_ratio: float = 0.60
    # MOG2 works on a downscaled frame: motion is a ratio, and computing it at
    # 640x360 costs a quarter of what 1280x720 does for the same answer.
    width: int = 640
    height: int = 360
    # Frames of background model before the gate is trusted. MOG2 needs to see
    # the scene a few times before "background" means anything; until then it
    # calls everything motion.
    warmup_frames: int = 30
    history: int = 500
    var_threshold: float = 16.0
    detect_shadows: bool = True

    # **Morphological cleanup, and it is not cosmetic.** MOG2's raw mask is
    # speckled and fragmented: a person comes back as a scatter of blobs
    # separated by pixels the model happened to match. `MORPH_OPEN` deletes the
    # isolated speckle, then `MORPH_DILATE` grows what remains so the fragments
    # of one subject merge into one region.
    #
    # Omitting it — which the first version of this port did — measures the
    # scatter instead of the subject and produces a systematically smaller
    # ratio, so frames that should clear the floor do not. Carried from
    # `run_two_stage_gatekeeper.py`, kernel size included.
    morph_kernel: int = 5


def motion_ratio(changed_pixels: int, total_pixels: int) -> float:
    """Fraction of the frame that changed, clamped to [0, 1]."""
    if total_pixels <= 0:
        return 0.0
    return max(0.0, min(1.0, changed_pixels / total_pixels))


def classify_motion(ratio: float, config: MotionGateConfig) -> MotionVerdict:
    """The decision, separated from OpenCV so it can be tested as arithmetic."""
    if ratio < config.min_ratio:
        return MotionVerdict.STILL
    if ratio > config.max_ratio:
        return MotionVerdict.SCENE_CHANGE
    return MotionVerdict.MOTION


class MOG2Bouncer:
    """One background model per camera. Not thread-safe, and not shared."""

    __slots__ = ("_config", "_subtractor", "_kernel", "_seen")

    def __init__(self, config: MotionGateConfig | None = None) -> None:
        self._config = config or MotionGateConfig()
        self._subtractor = cv2.createBackgroundSubtractorMOG2(
            history=self._config.history,
            varThreshold=self._config.var_threshold,
            detectShadows=self._config.detect_shadows,
        )
        size = self._config.morph_kernel
        self._kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (size, size))
        self._seen = 0

    @property
    def is_warm(self) -> bool:
        return self._seen >= self._config.warmup_frames

    def retune(self, *, min_ratio: float, max_ratio: float) -> None:
        """Change the pass band **without forgetting the background** — FR-M13-05.

        These two are read in `_verdict` at evaluate time, so swapping them costs
        nothing and keeps everything MOG2 has learned about the scene. That is
        the whole point: rebuilding the bouncer to change a threshold would
        reset `_seen`, and a cold gate **passes every frame** (see `evaluate`).
        An operator nudging a threshold would flood the pipeline for the next
        thirty frames and see the opposite of what they asked for.

        `history`, `var_threshold` and the kernel are deliberately *not* tunable
        here: they are baked into the OpenCV subtractor at construction, so
        changing them means `reset()` and losing the model. If they ever need to
        be live, that is a different method with a different cost, and it should
        say so.
        """
        self._config.min_ratio = min_ratio
        self._config.max_ratio = max_ratio

    def reset(self) -> None:
        """Forget the background. Call on reconnect — the scene after a gap is
        not the scene before it, and differencing across one invents motion."""
        self._subtractor = cv2.createBackgroundSubtractorMOG2(
            history=self._config.history,
            varThreshold=self._config.var_threshold,
            detectShadows=self._config.detect_shadows,
        )
        self._seen = 0

    def evaluate(self, frame: np.ndarray) -> tuple[MotionVerdict, float]:
        """Returns the verdict and the ratio that produced it.

        **While warming up, every frame passes.** A cold background model calls
        the whole frame foreground, so thresholding it would either reject
        everything or accept everything depending on which side of the band the
        noise lands. Passing is the recall-biased choice (FR-M03-13): the later
        stages are still there, and thirty frames is three seconds.
        """
        self._seen += 1

        # Down to the working size, never up: a frame already smaller is used as
        # it is. Enlarging a 320x240 stream to 640x360 bought nothing but the
        # cost of four times the pixels (the ratio below is size-independent).
        h, w = frame.shape[:2]
        if w > self._config.width or h > self._config.height:
            size = (self._config.width, self._config.height)
            resized = cv2.resize(frame, size)
        else:
            size, resized = (w, h), frame
        mask = self._subtractor.apply(resized)
        # MOG2 marks shadows as 127 and foreground as 255. Thresholding at 200
        # keeps only real foreground — otherwise a shadow moving across a wall
        # at dusk reads as a person.
        _, binary = cv2.threshold(mask, 200, 255, cv2.THRESH_BINARY)
        # Open then dilate: drop the speckle, then merge what is left into
        # whole regions. See the note on `morph_kernel`.
        cleaned = cv2.morphologyEx(binary, cv2.MORPH_OPEN, self._kernel)
        cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_DILATE, self._kernel)
        changed = int(np.count_nonzero(cleaned))
        ratio = motion_ratio(changed, size[0] * size[1])

        if not self.is_warm:
            return MotionVerdict.MOTION, ratio
        return classify_motion(ratio, self._config), ratio

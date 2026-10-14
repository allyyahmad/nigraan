"""Bouncer 3 — Farneback optical-flow chaos — FR-M03-02, task 3.4.

The last gate before Tier-1, and the only one that asks *how* something is
moving rather than whether it is.

**What "chaos" means here.** A person walking through frame produces flow
vectors that mostly agree: same direction, similar magnitude. A fight, a fall, a
scuffle produces vectors that disagree — fast, in conflicting directions, over a
small area. So the score is built from two things a single average would hide:

- **magnitude** — how fast things are moving, and
- **incoherence** — how much the directions disagree, measured as
  `1 - |mean unit vector|`. Perfectly parallel flow gives 0; flow pointing every
  way gives close to 1.

A mean magnitude alone calls a bus driving past the most violent thing on
camera. Direction alone calls windblown foliage a brawl. The product is what
separates them, and neither term is useful without the other.

**Classical CV, no model, no GPU** (plan §3). Farneback is dense flow on a
downscaled greyscale pair — the same reason Bouncer 1 works at 640x360.

**Recall-biased, like every gate** (FR-M03-13). The threshold is deliberately
low: this stage exists to drop the obviously-calm, not to decide what is
violent. Deciding is Tier-2's job, and a gate tuned for precision here
multiplies recall loss down the whole cascade — risk R11.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import cv2
import numpy as np

log = logging.getLogger(__name__)


@dataclass(slots=True)
class ChaosGateConfig:
    # Above this, the frame proceeds to Tier-1. Low on purpose — see the note
    # on recall bias above. Tunable at runtime via FR-M13-05.
    threshold: float = 0.08
    # Flow is computed on a smaller frame again: dense flow is the most
    # expensive thing in the cascade and its answer barely changes with scale.
    width: int = 320
    height: int = 180
    # Pixels moving slower than this are treated as still, so sensor noise does
    # not contribute direction to the incoherence term. Noise has no consistent
    # direction, so counting it would make a still scene look maximally chaotic.
    min_magnitude: float = 0.5

    # Farneback parameters. Defaults from OpenCV's own documented example;
    # nothing here was tuned, and pretending otherwise would be a fitted-looking
    # number with no fitting behind it.
    pyr_scale: float = 0.5
    levels: int = 3
    winsize: int = 15
    iterations: int = 3
    poly_n: int = 5
    poly_sigma: float = 1.2


def chaos_score(magnitudes: np.ndarray, angles: np.ndarray, config: ChaosGateConfig) -> float:
    """Combine speed and disagreement into one number in [0, 1].

    Separated from OpenCV so the scoring can be tested against hand-built flow
    fields — parallel, opposed, still — rather than against whatever Farneback
    happens to produce for a synthetic clip.
    """
    moving = magnitudes > config.min_magnitude
    if not np.any(moving):
        return 0.0

    speeds = magnitudes[moving]
    directions = angles[moving]

    # Mean unit vector: length 1 when every vector agrees, near 0 when they
    # cancel. Averaging the angles themselves is wrong — 359° and 1° average to
    # 180°, the exact opposite of the truth.
    mean_x = float(np.mean(np.cos(directions)))
    mean_y = float(np.mean(np.sin(directions)))
    coherence = float(np.hypot(mean_x, mean_y))
    incoherence = 1.0 - coherence

    # Normalised so a fast-moving scene saturates rather than growing without
    # bound; 10 px/frame at this scale is already very fast.
    speed = float(min(np.mean(speeds) / 10.0, 1.0))

    return float(min(max(speed * incoherence, 0.0), 1.0))


class OpticalFlowChaosBouncer:
    """One flow state per camera. Needs two frames before it can say anything."""

    __slots__ = ("_config", "_previous")

    def __init__(self, config: ChaosGateConfig | None = None) -> None:
        self._config = config or ChaosGateConfig()
        self._previous: np.ndarray | None = None

    @property
    def is_warm(self) -> bool:
        return self._previous is not None

    def retune(self, *, threshold: float) -> None:
        """Change the incoherence threshold at runtime — FR-M13-05.

        Read at evaluate time, so this keeps the previous frame optical flow is
        differenced against. Rebuilding to change it would discard that frame
        and make the next evaluation compare across a gap, which reads as motion
        that did not happen.
        """
        self._config.threshold = threshold

    def reset(self) -> None:
        """Frames either side of a reconnect are not consecutive; flow between
        them is meaningless and would read as violent motion."""
        self._previous = None

    def evaluate(self, frame: np.ndarray) -> tuple[bool, float]:
        """`(passes, score)`.

        **The first frame always passes.** There is no previous frame to compare
        against, so there is no score — and dropping it would mean the first
        thing that happens after every reconnect is invisible.
        """
        grey = self._as_grey(frame)
        small = cv2.resize(grey, (self._config.width, self._config.height))

        if self._previous is None:
            self._previous = small
            return True, 0.0

        flow = cv2.calcOpticalFlowFarneback(
            self._previous,
            small,
            None,
            self._config.pyr_scale,
            self._config.levels,
            self._config.winsize,
            self._config.iterations,
            self._config.poly_n,
            self._config.poly_sigma,
            0,
        )
        self._previous = small

        magnitudes, angles = cv2.cartToPolar(flow[..., 0], flow[..., 1])
        score = chaos_score(magnitudes, angles, self._config)
        return score >= self._config.threshold, score

    @staticmethod
    def _as_grey(frame: np.ndarray) -> np.ndarray:
        if frame.ndim == 3:
            return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        return frame

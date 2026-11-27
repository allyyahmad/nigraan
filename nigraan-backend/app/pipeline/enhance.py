"""`LowLightEnhancer` — CLAHE + gamma on dark frames, FR-M03-01, task 5.12.

> Apply CLAHE (clipLimit 2.0, tileGridSize 8×8) + gamma correction (1.5–2.0)
> to frames whose mean Y-channel luminance falls below a configurable
> threshold, **before** motion detection, so enhancement does not amplify
> sensor noise into false motion downstream.

**Where it sits, and what it does not touch.** It runs first in the gatekeeper,
so MOG2, YOLOv8n and optical flow all see the enhanced frame — that is the
requirement, and it is where night footage loses the most: a person at 03:00 is
a few grey levels off the background, and Bouncer 2 cannot find what it cannot
see. It does **not** change what the learned models or the evidence buffer
receive:

- **Tier-1 and Tier-2 were trained on unenhanced footage.** Feeding them
  CLAHE'd frames would be an input they never saw, the exact mismatch
  `tests/test_model_parity.py` exists to rule out.
- **Evidence is what the camera recorded.** An operator — or a court — is shown
  the original pixels, not a contrast-stretched reinterpretation of them.

**CLAHE on luminance only.** Equalising B, G and R separately shifts hue; the Y
channel of YCrCb carries the brightness and is the channel the threshold is
measured on, so it is the one enhanced. Gamma is applied through a lookup table
— 256 entries computed once — because a per-pixel `pow` on every dark frame of
eight cameras is measurable CPU on the edge box.

**Measured on a thumbnail.** The luminance test runs on a 1/8-scale copy: the
mean of 230 k pixels and of 3.6 k pixels differ by less than a grey level, and
the test runs on every frame including the bright ones it then leaves alone.

**Hysteresis.** A camera whose scene sits near the threshold would otherwise
flip between enhanced and raw frame by frame — and MOG2 reads every such flip
as the whole frame changing, which is the false motion FR-M03-01 is worded to
prevent. Enhancement switches on below the threshold and off only once the
frame is `hysteresis` grey levels above it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import cv2
import numpy as np

from app.core.config import settings

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class EnhancedFrame:
    image: np.ndarray
    #: Whether this frame was enhanced.
    enhanced: bool
    #: Mean Y-channel luminance of the *original* frame, 0-255.
    luma: float


class LowLightEnhancer:
    """Per camera — the hysteresis state is a fact about one scene."""

    __slots__ = ("_enabled", "_threshold", "_hysteresis", "_clahe", "_lut", "_gamma", "_active")

    def __init__(
        self,
        *,
        enabled: bool = False,
        threshold: float | None = None,
        gamma: float | None = None,
        hysteresis: float | None = None,
    ) -> None:
        self._enabled = bool(enabled)
        self._threshold = float(
            threshold if threshold is not None else settings.LOW_LIGHT_LUMA_THRESHOLD
        )
        self._hysteresis = float(
            hysteresis if hysteresis is not None else settings.LOW_LIGHT_HYSTERESIS
        )
        # FR-M03-01's fixed parameters, verbatim.
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        self._gamma = 0.0
        self._lut = np.arange(256, dtype=np.uint8)
        self._set_gamma(gamma if gamma is not None else settings.LOW_LIGHT_GAMMA)
        self._active = False

    @property
    def enabled(self) -> bool:
        return self._enabled

    @property
    def active(self) -> bool:
        """Whether the last frame was dark enough to be enhanced."""
        return self._active

    def retune(self, *, enabled: bool) -> None:
        """FR-M13-05's low-light toggle, applied on the next frame."""
        if bool(enabled) != self._enabled:
            log.info("low-light enhancement %s", "enabled" if enabled else "disabled")
        self._enabled = bool(enabled)
        if not self._enabled:
            self._active = False

    def _set_gamma(self, gamma: float) -> None:
        if not 1.5 <= gamma <= 2.0:
            # FR-M03-01 gives the range; outside it is a misconfiguration, and
            # a gamma below 1 would *darken* the night.
            raise ValueError(f"FR-M03-01 specifies gamma 1.5-2.0, got {gamma}")
        self._gamma = float(gamma)
        x = np.arange(256, dtype=np.float64) / 255.0
        # Brightening: out = in^(1/gamma). Monotonic, black stays black.
        self._lut = np.clip(np.round(255.0 * x ** (1.0 / self._gamma)), 0, 255).astype(np.uint8)

    @staticmethod
    def mean_luma(frame_bgr: np.ndarray) -> float:
        """Mean Y (BT.601) of the frame, from a 1/8-scale thumbnail."""
        h, w = frame_bgr.shape[:2]
        thumb = cv2.resize(
            frame_bgr, (max(1, w // 8), max(1, h // 8)), interpolation=cv2.INTER_AREA
        )
        if thumb.ndim == 2:
            return float(thumb.mean())
        y = cv2.cvtColor(thumb, cv2.COLOR_BGR2YCrCb)[:, :, 0]
        return float(y.mean())

    def apply(self, frame_bgr: np.ndarray) -> EnhancedFrame:
        """The frame the gatekeeper should evaluate, and whether it was changed."""
        if not self._enabled:
            return EnhancedFrame(frame_bgr, False, -1.0)

        luma = self.mean_luma(frame_bgr)
        if self._active:
            self._active = luma < self._threshold + self._hysteresis
        else:
            self._active = luma < self._threshold
        if not self._active:
            return EnhancedFrame(frame_bgr, False, luma)
        return EnhancedFrame(self.enhance(frame_bgr), True, luma)

    def enhance(self, frame_bgr: np.ndarray) -> np.ndarray:
        """CLAHE on Y, then gamma on Y. Chroma untouched."""
        if frame_bgr.ndim == 2:
            return cv2.LUT(self._clahe.apply(frame_bgr), self._lut)
        ycc = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2YCrCb)
        y = self._clahe.apply(ycc[:, :, 0])
        ycc[:, :, 0] = cv2.LUT(y, self._lut)
        return cv2.cvtColor(ycc, cv2.COLOR_YCrCb2BGR)


__all__ = ["EnhancedFrame", "LowLightEnhancer"]

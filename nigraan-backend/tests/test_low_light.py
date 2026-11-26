"""Low-light enhancement — FR-M03-01, task 5.12.

The enhancer's contract, checked on synthetic frames whose luminance is known:
dark frames are brightened, bright ones are untouched, the switch does not
flicker at the threshold, and it is off unless `ai_config` turns it on.

**What this cannot check is SC-4** — the ≥ 40 % F1 lift on genuinely dark real
footage. That is a measurement on a labelled dark set (`EVAL_PLAN.md` §8), not a
property of the code, and a synthetic frame proving it would be the stub-output
problem plan §9.1 forbids.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.pipeline.ai_config import AIConfigSnapshot
from app.pipeline.enhance import LowLightEnhancer
from app.pipeline.gatekeeper.cascade import Gatekeeper


def frame(level: int, *, noise: int = 0, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    f = np.full((360, 640, 3), level, np.int16)
    if noise:
        f += rng.integers(-noise, noise + 1, f.shape)
    # Some structure, so CLAHE has local contrast to work with.
    f[100:200, 200:300] += 12
    return np.clip(f, 0, 255).astype(np.uint8)


def test_off_by_default_and_a_passthrough():
    enhancer = LowLightEnhancer()
    dark = frame(15)
    out = enhancer.apply(dark)
    assert out.enhanced is False and out.image is dark


def test_a_dark_frame_is_brightened():
    enhancer = LowLightEnhancer(enabled=True, threshold=60)
    out = enhancer.apply(frame(20))
    assert out.enhanced
    assert out.luma == pytest.approx(20, abs=3)
    assert float(out.image.mean()) > 2 * 20


def test_a_bright_frame_is_left_alone():
    enhancer = LowLightEnhancer(enabled=True, threshold=60)
    bright = frame(140)
    out = enhancer.apply(bright)
    assert not out.enhanced and out.image is bright


def test_the_switch_does_not_flicker_at_the_threshold():
    """A scene sitting at the threshold must not alternate enhanced / raw —
    MOG2 would read every flip as the whole frame moving (FR-M03-01's point)."""
    enhancer = LowLightEnhancer(enabled=True, threshold=60, hysteresis=8)
    assert enhancer.apply(frame(50)).enhanced  # below: on
    assert enhancer.apply(frame(63)).enhanced  # above, inside the band: stays on
    assert not enhancer.apply(frame(72)).enhanced  # clear of the band: off
    assert not enhancer.apply(frame(59 + 4)).enhanced  # back in the band from above: stays off


def test_chroma_survives_enhancement():
    """CLAHE runs on luminance only; equalising B, G and R separately shifts hue."""
    enhancer = LowLightEnhancer(enabled=True)
    tinted = frame(20)
    tinted[..., 2] = np.clip(tinted[..., 2].astype(int) + 20, 0, 255)  # a red cast
    out = enhancer.enhance(tinted)
    b, g, r = (float(out[..., c].mean()) for c in range(3))
    assert r > g and r > b


@pytest.mark.parametrize("gamma", [1.0, 1.4, 2.1, 0.5])
def test_gamma_outside_the_requirement_is_refused(gamma):
    """FR-M03-01 fixes 1.5-2.0; below 1 would darken the night."""
    with pytest.raises(ValueError):
        LowLightEnhancer(gamma=gamma)


def test_the_toggle_reaches_the_gatekeeper():
    """`ai_config.low_light_enabled` arrives through `Gatekeeper.retune` and is
    applied on the next frame, without rebuilding the cascade (FR-M13-05)."""

    class Nobody:
        impl_name = "test"

        def detect(self, frame):
            return []

        def retune(self, *, confidence):
            pass

    gate = Gatekeeper(Nobody(), frame_skip=1)
    config = AIConfigSnapshot.defaults()
    assert gate.process(frame(15)).low_light is False

    gate.retune(frame_skip=1, **{**config.gatekeeper, "low_light_enabled": True})
    assert gate.process(frame(15)).low_light is True
    assert gate.process(frame(150)).low_light is False


def test_the_snapshot_carries_the_toggle_to_retune():
    assert "low_light_enabled" in AIConfigSnapshot.defaults().gatekeeper

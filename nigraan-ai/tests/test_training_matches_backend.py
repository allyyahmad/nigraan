"""Training filters footage with a copy of the backend's gates; the copy must not drift.

Read from the backend's source text, because this package does not install the backend.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytest.importorskip("numpy")
pytest.importorskip("cv2")
pytest.importorskip("pandas")

from training import cascade_gates as gates  # noqa: E402
from training import escalation  # noqa: E402

APP = Path(__file__).resolve().parents[2] / "nigraan-backend" / "app"


def _value(path: str, name: str) -> float:
    text = (APP / path).read_text(encoding="utf-8")
    found = re.search(rf"^\s+{name}: \w+ = ([0-9.]+)", text, re.MULTILINE)
    assert found, f"{name} not found in {path}"
    return float(found.group(1))


def test_the_settings_the_cascade_reads():
    config = "core/config.py"
    assert gates.MOTION_MIN_RATIO == _value(config, "MOTION_MIN_RATIO")
    assert gates.MOTION_MAX_RATIO == _value(config, "MOTION_MAX_RATIO")
    assert gates.PERSON_CONF == _value(config, "PERSON_CONF_THRESHOLD")
    assert gates.CHAOS_THRESHOLD == _value(config, "CHAOS_THRESHOLD")


def test_the_motion_gate():
    path = "pipeline/gatekeeper/bouncer1_motion.py"
    assert gates.MOTION_SIZE == (_value(path, "width"), _value(path, "height"))
    assert gates.MOTION_WARMUP_FRAMES == _value(path, "warmup_frames")
    assert gates.MOTION_HISTORY == _value(path, "history")
    assert gates.MOTION_VAR_THRESHOLD == _value(path, "var_threshold")
    assert gates.MOTION_KERNEL == _value(path, "morph_kernel")


def test_the_chaos_gate():
    path = "pipeline/gatekeeper/bouncer3_chaos.py"
    assert gates.CHAOS_SIZE == (_value(path, "width"), _value(path, "height"))
    assert gates.CHAOS_MIN_MAGNITUDE == _value(path, "min_magnitude")


def test_the_escalation_window_defaults():
    model = "models/ai_config.py"
    text = (APP / model).read_text(encoding="utf-8")
    for name, expected in (("aggregator_k", escalation.K), ("aggregator_n", escalation.N)):
        found = re.search(rf"{name}: .*default=(\d+)", text)
        assert found and int(found.group(1)) == expected

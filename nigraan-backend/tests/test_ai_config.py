"""AI pipeline configuration and hot reload — FR-M13-05, drift item **D39**.

The requirement is one sentence — *"changes SHALL apply without service restart
within 5 seconds"* — and almost all of the risk is in one word of it: **apply**.
Rebuilding a `Gatekeeper` would also apply a change, pass every obvious test, and
be wrong: MOG2's background model would go with it, and a cold motion gate
**passes every frame** by design (`bouncer1_motion.evaluate`). An operator who
tightened a threshold would watch the pipeline flood for the next thirty frames.

So the tests that matter here are not "did the number change" but "did anything
*else* change" — the warm background model, optical flow's previous frame, the
frame-skip phase, the loaded ONNX session.
"""

from __future__ import annotations

import numpy as np
import pytest

from app.models.ai_config import SINGLETON_ID, AIConfig, default_row
from app.pipeline.ai_config import AIConfigSnapshot
from app.pipeline.gatekeeper.bouncer1_motion import MOG2Bouncer, MotionGateConfig
from app.pipeline.gatekeeper.bouncer2_person import NoPersonDetector, PersonDetector
from app.pipeline.gatekeeper.bouncer3_chaos import ChaosGateConfig, OpticalFlowChaosBouncer
from app.pipeline.gatekeeper.cascade import Gatekeeper
from app.schemas.ai_config import AIConfigUpdate


def noise(seed: int = 0, w: int = 320, h: int = 240) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.integers(0, 255, (h, w, 3), dtype=np.uint8)


# ── the defaults must not move ────────────────────────────────────────────────


def test_the_seeded_row_matches_the_shipped_settings():
    """Closing D39 changes *where* a threshold is read from, not what it is.

    If these ever diverge, every measurement taken either side of migration 012
    is comparing two different gatekeepers.
    """
    from app.core.config import settings

    row = default_row()
    assert row["motion_min_ratio"] == settings.MOTION_MIN_RATIO
    assert row["motion_max_ratio"] == settings.MOTION_MAX_RATIO
    assert row["person_conf_threshold"] == settings.PERSON_CONF_THRESHOLD
    assert row["chaos_threshold"] == settings.CHAOS_THRESHOLD


def test_the_snapshot_defaults_agree_with_the_row():
    """Every field the snapshot carries must match the row it came from.

    **The snapshot is allowed to carry fewer fields than the row, and does.**
    `ai_config` is one singleton shared by the pipeline and the assistant, so it
    also holds `cloud_generation_enabled` (FR-M12-12) — a setting the cascade
    has no business knowing. This asserts agreement over the intersection
    rather than equality of the two field sets, which is the relationship that
    is actually true.
    """
    snap = AIConfigSnapshot.defaults()
    row = default_row()
    shared = set(snap.__dataclass_fields__) & set(row)
    assert shared, "the snapshot and the row have drifted apart entirely"
    for field in shared:
        assert getattr(snap, field) == row[field]


def test_the_snapshot_ignores_columns_that_are_not_its_business():
    """A column added to the shared singleton for another module must not reach
    the pipeline's snapshot — nor break it, which is what happened when
    `cloud_generation_enabled` was added and `defaults()` splatted the whole
    row into a constructor that had no such parameter."""
    assert "cloud_generation_enabled" in default_row()
    assert "cloud_generation_enabled" not in AIConfigSnapshot.defaults().__dataclass_fields__
    AIConfigSnapshot.defaults()  # must not raise


def test_live_fields_names_only_fields_that_exist():
    live = AIConfig.live_fields()
    assert live <= set(AIConfigSnapshot.defaults().__dataclass_fields__)
    # What reaches a running pipeline. If a task wires one of the others up,
    # this test is the reminder to move it — and tasks 5.4/5.5 wired three
    # without doing so, which is how the admin surface came to say Tier-1's
    # threshold reached nothing while the learned path was reading it.
    assert live == {
        "motion_min_ratio",
        "motion_max_ratio",
        "person_conf_threshold",
        "chaos_threshold",
        "low_light_enabled",
        "tier1_confidence",
        "aggregator_k",
        "aggregator_n",
        "weapon_detector_stride",
    }
    # Still inert: Re-ID is off until its threshold is calibrated (O-25).
    assert "reid_similarity_threshold" not in live


def test_the_gatekeeper_view_is_live():
    """Everything `Gatekeeper.retune` receives must be reported as live."""
    assert set(AIConfigSnapshot.defaults().gatekeeper) <= AIConfig.live_fields()


# ── retune applies, and preserves everything else ─────────────────────────────


def test_retuning_motion_changes_the_band():
    gate = MOG2Bouncer(MotionGateConfig(min_ratio=0.02, max_ratio=0.60))
    gate.retune(min_ratio=0.10, max_ratio=0.40)
    assert (gate._config.min_ratio, gate._config.max_ratio) == (0.10, 0.40)


def test_retuning_motion_keeps_the_background_model():
    """**The one to read first.** A rebuild would pass a "did it change?" test
    and silently reset the model — and a cold gate passes every frame."""
    gate = MOG2Bouncer(MotionGateConfig(warmup_frames=5))
    for i in range(10):
        gate.evaluate(noise(i))
    assert gate.is_warm

    subtractor = gate._subtractor
    seen = gate._seen
    gate.retune(min_ratio=0.3, max_ratio=0.9)

    assert gate.is_warm, "retuning must not send the gate back to warm-up"
    assert gate._seen == seen, "the frame count is the warm-up state; it must survive"
    assert gate._subtractor is subtractor, "the OpenCV model itself must be the same object"


def test_reset_still_does_forget_the_background():
    """The counterpart. `reset` exists for reconnects and must keep working —
    otherwise this change would have quietly removed the one path that *should*
    discard the model."""
    gate = MOG2Bouncer(MotionGateConfig(warmup_frames=5))
    for i in range(10):
        gate.evaluate(noise(i))
    assert gate.is_warm
    gate.reset()
    assert not gate.is_warm


def test_retuning_chaos_changes_the_threshold_and_keeps_the_previous_frame():
    gate = OpticalFlowChaosBouncer(ChaosGateConfig(threshold=0.08))
    gate.evaluate(noise(1))
    gate.evaluate(noise(2))
    previous = gate._previous
    gate.retune(threshold=0.5)
    assert gate._config.threshold == 0.5
    assert gate._previous is previous, "optical flow must keep the frame it differences against"


def test_the_stub_detector_accepts_a_retune_without_raising():
    """A deployment with no weights file must not fail a configuration change."""
    NoPersonDetector().retune(confidence=0.9)


def test_retune_is_part_of_the_detector_seam():
    assert isinstance(NoPersonDetector(), PersonDetector)
    assert hasattr(NoPersonDetector(), "retune")


# ── the cascade as a whole ────────────────────────────────────────────────────


def test_the_cascade_applies_every_live_field():
    gate = Gatekeeper(NoPersonDetector(), frame_skip=3)
    gate.retune(
        motion_min_ratio=0.11,
        motion_max_ratio=0.44,
        person_conf_threshold=0.66,
        chaos_threshold=0.22,
        frame_skip=5,
    )
    assert gate._motion._config.min_ratio == 0.11
    assert gate._motion._config.max_ratio == 0.44
    assert gate._chaos._config.threshold == 0.22
    assert gate._frame_skip == 5


def test_a_snapshot_splats_into_the_cascade():
    """`gatekeeper` exists so a caller does not have to know which fields are
    live; if the two ever disagree this raises a TypeError rather than silently
    tuning three of four."""
    gate = Gatekeeper(NoPersonDetector())
    gate.retune(frame_skip=2, **AIConfigSnapshot.defaults().gatekeeper)


def test_retuning_the_cascade_does_not_restart_the_frame_skip_phase():
    """`_index % _frame_skip` is a phase. Resetting it would make every camera
    sample the same frames for a moment after any edit."""
    gate = Gatekeeper(NoPersonDetector(), frame_skip=3)
    for i in range(7):
        gate.process(noise(i))
    index = gate._index
    gate.retune(
        motion_min_ratio=0.02,
        motion_max_ratio=0.60,
        person_conf_threshold=0.25,
        chaos_threshold=0.08,
        frame_skip=3,
    )
    assert gate._index == index


def test_a_frame_skip_of_zero_is_clamped_not_a_division_error():
    gate = Gatekeeper(NoPersonDetector(), frame_skip=3)
    gate.retune(
        motion_min_ratio=0.02,
        motion_max_ratio=0.60,
        person_conf_threshold=0.25,
        chaos_threshold=0.08,
        frame_skip=0,
    )
    assert gate._frame_skip == 1
    gate.process(noise(0))  # would be ZeroDivisionError unclamped


# ── the update payload ────────────────────────────────────────────────────────


def test_changes_reports_only_what_was_sent():
    body = AIConfigUpdate(motion_min_ratio=0.05)
    assert body.changes() == {"motion_min_ratio": 0.05}


def test_a_false_boolean_is_a_change_not_an_omission():
    """`exclude_none` would keep this and `exclude_defaults` would drop it;
    `model_fields_set` is the only one that gets "turn it off" right."""
    body = AIConfigUpdate(low_light_enabled=False)
    assert body.changes() == {"low_light_enabled": False}


def test_an_empty_update_is_refused():
    with pytest.raises(ValueError):
        AIConfigUpdate()


@pytest.mark.parametrize(
    "field,value",
    [
        ("motion_min_ratio", 1.5),
        ("person_conf_threshold", 0.0),
        ("chaos_threshold", -0.1),
        ("aggregator_k", 0),
        ("weapon_detector_stride", 0),
        ("reid_similarity_threshold", 1.1),
        ("reid_embedding_interval_seconds", 0.0),
    ],
)
def test_out_of_range_values_are_refused(field, value):
    with pytest.raises(ValueError):
        AIConfigUpdate(**{field: value})


def test_the_response_schema_does_not_collide_with_a_model_attribute():
    """`AIConfigOut` is built with `from_attributes=True`, so any field whose
    name matches an attribute on `AIConfig` is populated **from that
    attribute**. A method with the same name gets served as a function object
    and 500s the endpoint — which is exactly what `applied_today` did before it
    was renamed to `live_fields`. Found by calling the endpoint.
    """
    from app.schemas.ai_config import AIConfigOut

    clashes = {name for name in AIConfigOut.model_fields if callable(getattr(AIConfig, name, None))}
    assert not clashes, f"response fields shadowed by callables on the model: {clashes}"


def test_the_out_schema_serialises_a_real_row():
    """The whole round trip the endpoint does, without a database."""
    from app.schemas.ai_config import AIConfigOut

    row = AIConfig(**default_row())
    row.updated_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    out = AIConfigOut.model_validate(row)
    out.applied_today = sorted(AIConfig.live_fields())
    assert out.applied_today == sorted(AIConfig.live_fields())
    assert isinstance(out.model_dump()["applied_today"], list)


def test_the_singleton_id_is_one():
    """The model, the migration and the loader all address the same row by this
    constant; a mismatch would create a second row the pipeline never reads."""
    assert SINGLETON_ID == 1

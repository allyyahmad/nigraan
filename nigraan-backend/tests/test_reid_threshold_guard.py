"""The trail must not switch on quietly at an uncalibrated threshold — O-25.

`build_embedder()` refuses to invent an embedding when the weights are missing,
and `test_reid_embedder.py` proves no path can fabricate one. **That covers the
model and not the threshold**, and the threshold has no file to be missing.

Measured for this 512-D graph, through `OSNetEmbedder`, on synthetic
garment-colour crops:

    same subject, different noise   0.9686 - 0.9854
    different subjects              0.7116 - 0.8560

`REID_SIMILARITY_THRESHOLD` is **0.75**, the figure FR-M04-04 states, and it
falls *inside* the unrelated band: **7 of the 10 unrelated pairs clear it.**
So a deployment that sets `REID_MODEL_PATH` and leaves the threshold alone
draws trails linking strangers — with no exception, no empty list, and a
confident cosine score beside each one. Worse than a floor that is uniformly
too low, because it rejects some strangers and accepts most, so the wrong links
look selective. It is the worst failure shape this module has, and the only one
the existing tests do not cover.

So the running system says so at every start-up. A **warning** rather than a
refusal, on purpose: calibrating the threshold is FR-M04-08's accuracy report,
which has to run this embedder over real crops, and refusing to build it would
block the one task that can clear the warning.
"""

from __future__ import annotations

import logging
import pathlib

from app.pipeline.reid.embedder import UNCALIBRATED_THRESHOLD, build_embedder

SOURCE = pathlib.Path("app/pipeline/reid/embedder.py")


def test_the_uncalibrated_figure_is_the_requirement_s_own():
    """FR-M04-04 states 0.75. The constant exists to be compared against it,
    not to be a second opinion about what the requirement says."""
    assert UNCALIBRATED_THRESHOLD == 0.75


def test_a_loaded_model_warns_while_the_threshold_is_uncalibrated(monkeypatch, caplog, tmp_path):
    """**The case the other tests miss**: weights present, threshold untouched.

    Arranged rather than read off the environment — `REID_MODEL_PATH` is empty
    in every deployment today, so a test that waited for a real model would be
    a test that never runs.
    """
    import numpy as np

    from app.core.config import settings
    from app.pipeline.reid import embedder as mod

    class Loaded:
        def __init__(self, weights):  # noqa: ARG002
            pass

        def embed(self, crop):  # noqa: ARG002
            return np.zeros(mod.EMBEDDING_DIM, dtype=np.float32)

    weights = tmp_path / "osnet_x0_25.onnx"
    weights.write_bytes(b"not a real graph; OSNetEmbedder is replaced below")

    monkeypatch.setattr(mod, "OSNetEmbedder", Loaded)
    monkeypatch.setattr(settings, "REID_MODEL_PATH", str(weights))
    monkeypatch.setattr(settings, "REID_SIMILARITY_THRESHOLD", 0.75)

    with caplog.at_level(logging.WARNING, logger=mod.__name__):
        built = build_embedder()

    assert built is not None, "a present model must still load; the warning is not a refusal"
    warnings = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]
    assert warnings, "enabling Re-ID at an uncalibrated threshold must say so"
    assert "calibrat" in warnings[0].lower()
    assert "0.75" in warnings[0]


def test_it_stops_warning_once_the_threshold_is_raised(monkeypatch, caplog, tmp_path):
    """A warning that never clears is a warning nobody reads.

    This is also the mutation check on the comparison operator: `>=` instead of
    `<=` would warn on exactly the calibrated deployments and stay quiet on the
    dangerous ones.
    """
    import numpy as np

    from app.core.config import settings
    from app.pipeline.reid import embedder as mod

    class Loaded:
        def __init__(self, weights):  # noqa: ARG002
            pass

        def embed(self, crop):  # noqa: ARG002
            return np.zeros(mod.EMBEDDING_DIM, dtype=np.float32)

    weights = tmp_path / "osnet_x0_25.onnx"
    weights.write_bytes(b"not a real graph; OSNetEmbedder is replaced below")

    monkeypatch.setattr(mod, "OSNetEmbedder", Loaded)
    monkeypatch.setattr(settings, "REID_MODEL_PATH", str(weights))
    monkeypatch.setattr(settings, "REID_SIMILARITY_THRESHOLD", 0.97)

    with caplog.at_level(logging.WARNING, logger=mod.__name__):
        assert build_embedder() is not None

    assert not [r for r in caplog.records if r.levelno >= logging.WARNING], (
        "a calibrated threshold must not keep warning"
    )


def test_the_default_is_the_measured_one():
    """**Deliberately pinned, to the measurement.** Raising
    `REID_SIMILARITY_THRESHOLD` to silence the warning, without a measurement
    behind the new number, is the tempting wrong move.

    0.76 is measured (2026-11-08, D69) for the Re-ID-trained weights,
    `osnet_x0_25_msmt17.onnx`, by `nigraan-ai/evaluation/integration/compare_reid.py`
    on 280 crops from 28 tracks in the eight test clips: the best lookalike among
    other videos clears 0.747 in 1 % of searches. The 0.80 before it was measured
    (2026-11-03) for the ImageNet weights, whose scores run higher. FR-M04-08's
    pilot-site pairs replace both, and this test moves with them.
    """
    from app.core.config import settings

    assert settings.REID_SIMILARITY_THRESHOLD == 0.76, (
        "if this has moved, the change belongs with FR-M04-08's measurement "
        "and this test should carry the number it produced"
    )
    assert settings.REID_SIMILARITY_THRESHOLD > UNCALIBRATED_THRESHOLD


def test_the_warning_is_not_a_refusal():
    """Asserted against the source as well as the behaviour.

    A future edit turning this into `return None` would make every deployment
    that sets a model path silently trail-less, and the behavioural test above
    would catch it — but only if somebody runs it against a present model,
    which no deployment has. Cheap to state twice.
    """
    source = SOURCE.read_text(encoding="utf-8")
    guard = source.split("if settings.REID_SIMILARITY_THRESHOLD", 1)[1]
    guard = guard.split("return embedder", 1)[0]
    assert "log.warning" in guard
    assert "return None" not in guard

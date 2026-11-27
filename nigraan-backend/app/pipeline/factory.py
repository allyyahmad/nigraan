"""Implementation selection for the two model seams — plan §3.1.

**This is the only module that names a concrete Tier-1 or Tier-2 class.**
Everything else takes a `BinaryScreener` or a `Tier2Classifier` and does not
know or care which one it has. That is the property the whole GPU deferral rests
on: when the trained weights land in Phase 5, the change is a config value and a
file — not a search for call sites.

**Resolved once, at start-up, and logged.** Plan §3.1 requires the choice to be
visible on boot, and risk R3 requires a stub to be unmistakable. Between them:
INFO for what was selected, WARN from the stub itself for what it is.

**A missing weights file falls back rather than crashing.** An edge box that
will not start because a model file is absent is worse than one running the
heuristic and saying so — the zone rules, the lifecycle and the whole alert path
do not depend on Tier-1 existing at all (BDR-003).

**So does one that is present and will not load** — a truncated copy, an
export whose weights went to a separate `.onnx.data` that was not copied (the
OSNet export did exactly that, O-25), or a manifest naming a class Tier-2 must
not have. Those log at ERROR rather than WARN: a missing file is a deployment
that has not received its model yet, and an unloadable one is a deployment that
believes it has.
"""

from __future__ import annotations

import logging
from pathlib import Path

from app.core.config import settings
from app.pipeline.tier1.base import BinaryScreener, HeuristicScreener
from app.pipeline.tier2.base import ScriptedClassifier, Tier2Classifier

log = logging.getLogger(__name__)


def build_screener(impl: str | None = None) -> BinaryScreener:
    """Return the configured Tier-1 screener."""
    choice = (impl or settings.TIER1_IMPL).strip().lower()

    if choice == "onnx":
        weights = Path(settings.TIER1_MODEL_PATH)
        if not weights.is_file():
            log.warning(
                "TIER1_IMPL=onnx but no weights at %s — falling back to the heuristic "
                "screener. The cascade still runs; its output is not model output.",
                weights,
            )
            return _announce(HeuristicScreener())
        try:
            from app.pipeline.tier1.binary_screener import OnnxScreener

            return _announce(OnnxScreener(weights))
        except Exception:
            log.exception(
                "TIER1_IMPL=onnx and %s exists but could not be loaded — falling back to "
                "the heuristic screener",
                weights,
            )
            return _announce(HeuristicScreener())

    if choice != "heuristic":
        # Unknown value: fall back, loudly. Silently defaulting a typo'd config
        # to the stub is how a deployment believes it is running a model.
        log.error("TIER1_IMPL=%r is not a known implementation; using the heuristic", choice)

    return _announce(HeuristicScreener())


def build_classifier(impl: str | None = None) -> Tier2Classifier:
    """Return the configured Tier-2 classifier."""
    choice = (impl or settings.TIER2_IMPL).strip().lower()

    if choice == "videomae":
        weights = Path(settings.TIER2_MODEL_PATH)
        if not weights.is_file():
            log.warning(
                "TIER2_IMPL=videomae but no weights at %s — falling back to the scripted "
                "classifier. Its classes are fixture data, not predictions.",
                weights,
            )
            return _announce(ScriptedClassifier())
        try:
            from app.pipeline.tier2.videomae import VideoMAEClassifier

            return _announce(VideoMAEClassifier(weights))
        except Exception:
            log.exception(
                "TIER2_IMPL=videomae and %s exists but could not be loaded — falling back "
                "to the scripted classifier",
                weights,
            )
            return _announce(ScriptedClassifier())

    if choice != "scripted":
        log.error("TIER2_IMPL=%r is not a known implementation; using the scripted one", choice)

    return _announce(ScriptedClassifier())


def _announce(impl):
    log.info("pipeline implementation selected: %s", impl.impl_name)
    return impl

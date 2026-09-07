"""Tier-2 — the temporal classifier interface and its scripted stand-in.

**Four classes. Exactly four.** `ModelCrimeClass` is the complete set of things
the learned classifier can say, and BDR-003 is the reason `INTRUSION` is not
among them: intrusion is a **deterministic zone-and-schedule predicate**, not a
learned category. A model that could emit `Intrusion` would be competing with a
rule that is already correct by construction, and its mistakes would be
indistinguishable from the rule's certainties.

`UNCLASSIFIED` is likewise absent. It is not something the model *says* — it is
what M06 records when Tier-2 times out, errors, or has no weights loaded
(FR-M03-17). Letting the classifier return it would blur "I looked and could not
tell" into "I never ran", and only one of those is worth retraining on.

`CAMERA_OFFLINE` is a camera-loss event from M02. Also not a model output.

The separation is enforced by `tests/test_pipeline_seams.py`, not by comment.
"""

from __future__ import annotations

import enum
import logging
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

import numpy as np

from app.models.incident import CrimeClass

log = logging.getLogger(__name__)


class ModelCrimeClass(str, enum.Enum):
    """What Tier-2 is able to output — BDR-002, BDR-003.

    Values match the corresponding `CrimeClass` members exactly, so
    `to_crime_class()` is a lookup rather than a mapping table that could drift.
    """

    FIGHTING = "Fighting"
    ASSAULT = "Assault"
    ROBBERY = "Robbery"
    SHOOTING = "Shooting"

    def to_crime_class(self) -> CrimeClass:
        """Widen to the storage enum. Total by construction."""
        return CrimeClass(self.value)


@runtime_checkable
class Tier2Classifier(Protocol):
    """The Tier-2 seam."""

    @property
    def impl_name(self) -> str: ...

    def classify(self, clip: np.ndarray) -> tuple[ModelCrimeClass, float]:
        """One of **four** classes plus confidence. Intrusion is not among them."""
        ...


@dataclass(slots=True)
class ScriptedClassifier:
    """A deterministic classifier for demos and tests.

    Given the same clip it returns the same answer, every time — which is the
    entire point. A demo that depends on a model behaving well on the day is a
    demo that eventually does not, and a test that depends on model output is
    testing the model rather than the pipeline around it.

    The default derives the class from a hash of the clip's contents, so
    different fixtures get different classes without a manifest to maintain.
    Pass `script` to pin specific answers where a demo needs a named outcome.
    """

    # Optional fixed answers, keyed by whatever the caller uses to identify a
    # clip (a fixture name, a camera id). Consulted before the hash fallback.
    script: dict[str, tuple[ModelCrimeClass, float]] = field(default_factory=dict)
    default_confidence: float = 0.82

    impl_name: str = "scripted"

    def __post_init__(self) -> None:
        log.warning(
            "IMPL=scripted — Tier-2 is the SCRIPTED classifier, not a trained model. "
            "Its output is deterministic fixture data and MUST NOT appear in any "
            "evaluation table (plan §9, risk R3)."
        )

    def classify(
        self, clip: np.ndarray, clip_key: str | None = None
    ) -> tuple[ModelCrimeClass, float]:
        if clip.ndim != 4:
            raise ValueError(f"expected a (T, H, W, C) clip, got shape {clip.shape}")

        if clip_key is not None and clip_key in self.script:
            return self.script[clip_key]

        # Deterministic in the clip's own content, so the same fixture always
        # yields the same class across processes and runs — which `hash()` on a
        # str would not, since Python salts it per interpreter.
        members = list(ModelCrimeClass)
        digest = int(np.sum(clip[:: max(1, clip.shape[0] // 4)], dtype=np.int64))
        return members[digest % len(members)], self.default_confidence

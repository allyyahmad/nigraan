"""Tier-1 — the binary screener interface and its heuristic implementation.

**Tier-1 answers one question: "is this worth spending Tier-2's compute on?"**
It returns a probability and it never returns a class (BDR-002). That is not a
simplification of a richer design — it is the design. UCF-Crime carries one
label per *video*, so propagating that label to every extracted frame mislabels
the overwhelming majority of them, and a frame-level six-class classifier
trained that way learns the room rather than the action. All class assignment
moved to Tier-2, which sees a temporal window.

**Two implementations behind one Protocol** (plan §3.1). `HeuristicScreener`
runs now and stays as the permanent fallback when no weights file is present;
`OnnxScreener` arrives with the trained EfficientNet-B0 in Phase 5. Selection is
config, resolved once at start-up. Swapping the real model in is a config change
plus a file drop — **no call-site edits anywhere**, which is what lets every
other phase proceed without GPU capacity.

**The stub announces itself.** Plan §9 and risk R3 make this a hard rule: a
heuristic must never be mistaken for a trained model, and no number a stub
produces may appear in an evaluation table. So it logs at **WARN** on every
construction, loudly enough that nobody reads a funnel chart and thinks they are
looking at model accuracy.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import numpy as np

log = logging.getLogger(__name__)


@runtime_checkable
class BinaryScreener(Protocol):
    """The Tier-1 seam. `runtime_checkable` so a test can assert conformance."""

    @property
    def impl_name(self) -> str:
        """Short identifier, logged on boot and recorded on gatekeeper metrics."""
        ...

    def score(self, motion_stack: np.ndarray) -> float:
        """P(anomalous) in [0, 1]. **Never returns a class.**"""
        ...


@dataclass(slots=True)
class HeuristicScreener:
    """Optical-flow magnitude, person count and motion ratio, thresholded.

    Not a model, and not pretending to be one. It exists so the cascade is
    complete and instrumented before any weights exist — the funnel chart has
    real numbers in it, the aggregator has something to aggregate, and Phase 5
    swaps the implementation rather than building the stage.

    The score is a bounded weighted sum rather than anything learned. Weights
    are deliberately round numbers: tuning them would imply a fitting procedure
    that did not happen, and any apparent precision here would be false.
    """

    flow_weight: float = 0.5
    person_weight: float = 0.3
    motion_weight: float = 0.2

    # Above this many people in frame, the crowd term saturates. Four is a
    # scuffle; forty is a market, and the difference between forty and eighty
    # carries no extra signal about whether something is wrong.
    person_saturation: int = 4

    impl_name: str = "heuristic"

    def __post_init__(self) -> None:
        total = self.flow_weight + self.person_weight + self.motion_weight
        if abs(total - 1.0) > 1e-9:
            raise ValueError(f"screener weights must sum to 1.0, got {total}")
        log.warning(
            "IMPL=heuristic — Tier-1 is the HEURISTIC screener, not a trained model. "
            "Its output is a viability signal for the cascade and MUST NOT appear in "
            "any evaluation table (plan §9, risk R3)."
        )

    def score(self, motion_stack: np.ndarray, *, person_count: int | None = None) -> float:
        """P(anomalous) from the motion stack, and the person count if offered.

        **`person_count` is an extra keyword, not part of the Protocol.** Plan
        §3.1 describes this heuristic as "optical-flow magnitude + person-count
        + motion-ratio", but the Protocol is `score(motion_stack) -> float` and
        must stay that way: the trained EfficientNet-B0 consumes the stack and
        nothing else, so a required parameter the real implementation ignores
        would corrupt the seam Phase 5 swaps through.

        An optional keyword satisfies both. Bouncer-2 has just counted people
        when it decides to run Tier-1, so the pipeline passes the real number;
        anything calling through the bare Protocol omits it and the crowd term
        falls back to a spatial-spread proxy computed from the stack.
        """
        if motion_stack.ndim != 3 or motion_stack.shape[2] != 3:
            raise ValueError(f"expected an (H, W, 3) motion stack, got {motion_stack.shape}")

        stack = motion_stack.astype(np.float32) / 255.0
        short_diff, long_diff = stack[:, :, 1], stack[:, :, 2]

        # Sustained movement: present in both baselines. A flicker or a lighting
        # step shows in one and not the other.
        flow = float(np.mean(np.minimum(short_diff, long_diff)))

        # How much of the frame is moving at all.
        motion_ratio = float(np.mean(short_diff > 0.08))

        if person_count is not None:
            crowd = min(max(person_count, 0) / self.person_saturation, 1.0)
        else:
            # Spatial spread of the moving region, as a crowd proxy. A single
            # walker is one compact blob; a fight or a crowd is dispersed.
            # Weaker than a real count, which is why the caller passes one when
            # it has it.
            rows = np.mean(short_diff > 0.08, axis=1)
            spread = float(np.mean(rows > 0.02))
            crowd = min(spread * self.person_saturation, 1.0)

        raw = self.flow_weight * _boost(flow) + self.person_weight * crowd
        raw += self.motion_weight * motion_ratio
        return float(min(max(raw, 0.0), 1.0))


def _boost(value: float) -> float:
    """Spread small mean-difference values across a usable range.

    Frame differences on ordinary footage sit near zero, so the raw mean would
    compress every scene into the bottom of the range and the threshold would
    be picking between 0.01 and 0.02. A square root is the cheapest monotonic
    expansion and, being monotonic, changes no ordering.
    """
    return float(np.sqrt(min(max(value, 0.0), 1.0)))

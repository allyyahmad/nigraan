"""The three-stage gatekeeper, in order — FR-M03-02, tasks 3.4 and 3.8.

    frame skip → low-light (CLAHE + gamma) → MOG2 motion → YOLOv8n person
               → optical-flow chaos → Tier-1

**Low-light enhancement runs first, before MOG2** (FR-M03-01, task 5.12): a
dark frame is enhanced once and every Bouncer evaluates the enhanced copy. It is
not a stage — it drops nothing and has no funnel row — and the caller keeps the
original frame for the learned models and the evidence buffer; see
`app/pipeline/enhance.py` for why.

**Order is the whole design.** Each stage is more expensive than the one before
and sees fewer frames because of it. Reordering them — running person detection
before the motion gate, say — would put the costly stage on every frame and
destroy the CPU budget SC-2 is measured against, while producing identical
answers.

**A frame that fails any stage does not proceed** (FR-M03-02), with one
deliberate exception: **the zone rule engine reads Bouncer 2's output directly,
before the chaos gate.** Intrusion is a fact about a person standing somewhere
at a time (BDR-003) — it has nothing to do with whether the motion looks
chaotic. Gating it behind Bouncer 3 would mean somebody walking calmly into a
restricted area raises nothing, which is the single most likely intrusion there
is. Bouncer 3 gates *Tier-1*, not the zone rules.

**Every stage's counters are recorded** (FR-M10-03), including the ones that
drop everything. A funnel is only readable end to end: "Bouncer 2 passed 10 %"
means nothing without knowing what reached it.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import numpy as np

from app.core.config import settings
from app.models.metrics import CASCADE_ORDER, GatekeeperStage
from app.pipeline.enhance import LowLightEnhancer
from app.pipeline.gatekeeper.bouncer1_motion import (
    MOG2Bouncer,
    MotionGateConfig,
    MotionVerdict,
)
from app.pipeline.gatekeeper.bouncer2_person import PersonDetection, PersonDetector
from app.pipeline.gatekeeper.bouncer3_chaos import ChaosGateConfig, OpticalFlowChaosBouncer
from app.pipeline.stage_clock import StageClock, timed

log = logging.getLogger(__name__)


@dataclass(slots=True)
class CascadeResult:
    """What the gatekeeper decided about one frame."""

    #: The stage that stopped it, or `None` if it reached Tier-1.
    stopped_at: GatekeeperStage | None
    #: People found by Bouncer 2. **Populated even when a later stage drops the
    #: frame**, because the zone rule engine runs off these and does not care
    #: what Bouncer 3 thought.
    people: list[PersonDetection] = field(default_factory=list)
    motion_ratio: float = 0.0
    chaos_score: float = 0.0
    #: Whether this frame was low-light enhanced before the Bouncers saw it.
    low_light: bool = False

    @property
    def reached_tier1(self) -> bool:
        return self.stopped_at is None


class Gatekeeper:
    """One cascade per camera. Holds per-camera state; never shared."""

    __slots__ = ("_motion", "_person", "_chaos", "_enhancer", "_frame_skip", "_index", "clock")

    def __init__(
        self,
        person_detector: PersonDetector,
        *,
        frame_skip: int = 3,
        motion_config: MotionGateConfig | None = None,
        chaos_config: ChaosGateConfig | None = None,
        enhancer: LowLightEnhancer | None = None,
        clock: StageClock | None = None,
    ) -> None:
        #: Each Bouncer's time, for NFR-PER-3's published budget.
        self.clock = clock
        # Off until `ai_config.low_light_enabled` says otherwise — the runner
        # retunes every camera from the config row at start-up.
        self._enhancer = enhancer or LowLightEnhancer(enabled=False)
        self._motion = MOG2Bouncer(motion_config or _motion_config())
        self._person = person_detector
        self._chaos = OpticalFlowChaosBouncer(chaos_config or _chaos_config())
        self._frame_skip = max(1, frame_skip)
        self._index = -1

    @property
    def is_warm(self) -> bool:
        """Whether Bouncer 1's background model is trusted yet.

        **A cold gate passes every frame**, by design: MOG2 calls the whole
        frame foreground until it has seen the scene, and passing is the
        recall-biased choice (FR-M03-13). But it means the funnel is not
        measuring filtering during warm-up, and a latency taken then is not a
        steady-state latency — which is how a probe of this pipeline produced
        `MOTION (8, 8)` and read it as a result.
        """
        return self._motion.is_warm

    def retune(
        self,
        *,
        motion_min_ratio: float,
        motion_max_ratio: float,
        person_conf_threshold: float,
        chaos_threshold: float,
        frame_skip: int,
        low_light_enabled: bool = False,
    ) -> None:
        """Apply a configuration change in place — FR-M13-05, closing **D39**.

        **Nothing is rebuilt, and that is the whole design.** Every value here is
        read at evaluate time, so the cascade keeps MOG2's background model,
        optical flow's previous frame, the loaded ONNX session and the frame
        index. Constructing a fresh `Gatekeeper` would have been a smaller
        change and a worse one: `is_warm` would go false on every camera, a cold
        motion gate passes every frame, and an operator who *tightened* a
        threshold would watch the pipeline flood for the next thirty frames.

        `frame_skip` is taken as an argument rather than read from `AIConfig`
        because it lives on the camera row — per camera, which is the useful
        granularity. See `app/models/ai_config.py` for why it is not duplicated
        into the config table.
        """
        self._motion.retune(min_ratio=motion_min_ratio, max_ratio=motion_max_ratio)
        self._person.retune(confidence=person_conf_threshold)
        self._chaos.retune(threshold=chaos_threshold)
        self._enhancer.retune(enabled=low_light_enabled)
        # The index is *not* reset: `_index % _frame_skip` is a phase, and
        # restarting the count would make every camera sample the same frames
        # for a moment after any edit.
        self._frame_skip = max(1, frame_skip)

    def reset(self) -> None:
        """On reconnect. Both stateful gates compare against a previous frame,
        and the frame before a gap is not adjacent to the frame after it."""
        self._motion.reset()
        self._chaos.reset()
        self._index = -1

    def process(self, frame: np.ndarray) -> CascadeResult:
        self._index += 1

        # Stage 0 — frame skip. Not a judgement about the frame; a decision not
        # to look at it. At 25 fps with a stride of 3 the pipeline sees ~8 fps,
        # which is ample for events lasting seconds.
        if self._index % self._frame_skip != 0:
            return CascadeResult(stopped_at=GatekeeperStage.FRAME_SKIP)

        # FR-M03-01 — before motion, so every Bouncer sees the enhanced frame.
        with timed(self.clock, "low_light"):
            lit = self._enhancer.apply(frame)
        frame, dark = lit.image, lit.enhanced

        # Stage 1 — motion.
        with timed(self.clock, "motion"):
            verdict, ratio = self._motion.evaluate(frame)
        if verdict is not MotionVerdict.MOTION:
            return CascadeResult(
                stopped_at=GatekeeperStage.MOTION, motion_ratio=ratio, low_light=dark
            )

        # Stage 2 — person. Its output is the zone engine's input, so it is
        # carried on every result from here on regardless of what follows.
        with timed(self.clock, "person"):
            people = self._person.detect(frame)
        if not people:
            return CascadeResult(
                stopped_at=GatekeeperStage.PERSON, motion_ratio=ratio, low_light=dark
            )

        # Stage 3 — chaos. Gates **Tier-1 only**: see the module note. A calm
        # person in a restricted zone still raises an Intrusion, because the
        # caller reads `people` from this result either way.
        with timed(self.clock, "chaos"):
            passes, score = self._chaos.evaluate(frame)
        if not passes:
            return CascadeResult(
                stopped_at=GatekeeperStage.CHAOS,
                people=people,
                motion_ratio=ratio,
                chaos_score=score,
                low_light=dark,
            )

        return CascadeResult(
            stopped_at=None, people=people, motion_ratio=ratio, chaos_score=score, low_light=dark
        )


def _motion_config() -> MotionGateConfig:
    return MotionGateConfig(
        min_ratio=settings.MOTION_MIN_RATIO, max_ratio=settings.MOTION_MAX_RATIO
    )


def _chaos_config() -> ChaosGateConfig:
    return ChaosGateConfig(threshold=settings.CHAOS_THRESHOLD)


#: Re-exported so the pipeline's own imports read naturally; **defined in
#: `app/models/metrics.py`** beside the enum, because importing it from here
#: dragged OpenCV and Shapely into the API process.
__all__ = ["CASCADE_ORDER", "Gatekeeper"]

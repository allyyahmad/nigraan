"""Per-stage counters for the funnel chart — FR-M10-03, task 3.8.

**Accumulated in memory, flushed in buckets**, which the model's own note
insists on: at ~80 frames per second across eight cameras, a row per frame per
stage would out-write every other table in the system combined and add nothing a
bucket does not already say.

**The funnel is only readable end to end.** Every stage records `frames_in` as
well as `frames_passed`, including the stages that drop almost everything —
"Bouncer 2 passed 10 %" is meaningless without knowing what reached Bouncer 2.
That is also how SC-3's claim ("< 10 % of frames reach Tier-2") becomes
checkable rather than asserted.

Risk **R11** is the reason this exists at all: a cascade multiplies recall loss
if any stage is precision-tuned, and per-stage drop rates are how that becomes
visible before a missed incident does it for you.
"""

from __future__ import annotations

import logging
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from app.models.metrics import GatekeeperMetric, GatekeeperStage
from app.pipeline.gatekeeper.cascade import CASCADE_ORDER, CascadeResult

log = logging.getLogger(__name__)

#: One row per stage per camera per bucket. Five minutes keeps a day's funnel to
#: a few hundred rows per camera while still showing a shift changing.
BUCKET_MINUTES = 5


def bucket_for(moment: datetime) -> datetime:
    """Floor a timestamp to its bucket start."""
    floored = moment.replace(second=0, microsecond=0)
    return floored - timedelta(minutes=floored.minute % BUCKET_MINUTES)


class GatekeeperCounters:
    """Accumulates one camera's funnel and hands over rows to write.

    Not thread-safe: one instance belongs to one camera's pipeline task, the
    same ownership as the gates themselves.
    """

    __slots__ = ("_camera_id", "_shadow", "_counts", "_bucket")

    def __init__(self, camera_id: uuid.UUID, *, shadow_mode: bool = False) -> None:
        self._camera_id = camera_id
        self._shadow = shadow_mode
        # (stage) -> [frames_in, frames_passed]
        self._counts: dict[GatekeeperStage, list[int]] = defaultdict(lambda: [0, 0])
        self._bucket = bucket_for(datetime.now(timezone.utc))

    @property
    def bucket_start(self) -> datetime:
        return self._bucket

    def record(self, result: CascadeResult, *, now: datetime | None = None) -> None:
        """Count one frame through every stage it actually reached.

        A frame stopped at `PERSON` was **in** to frame-skip, motion and person,
        and **passed** the first two. Recording only the stage that stopped it
        would give every stage a `frames_in` of its own drops and a funnel that
        reads as if nothing ever passed anything.
        """
        moment = now or datetime.now(timezone.utc)
        current = bucket_for(moment)
        if current != self._bucket:
            # The caller flushes on the bucket boundary; if it has not, keep
            # counting into the old bucket rather than silently mixing two
            # windows into one row.
            log.debug("counters for %s are behind their bucket", self._camera_id)

        stopped = result.stopped_at
        for stage in CASCADE_ORDER:
            self._counts[stage][0] += 1  # reached this stage
            if stage == stopped:
                return  # and was dropped here
            self._counts[stage][1] += 1  # and passed it

    def record_learned(self, stage: GatekeeperStage, *, passed: bool) -> None:
        """Count one sample through TIER1 or TIER2 — task 5.4.

        Separate from `record`, because the learned stages are not reached by
        the cascade's own loop. `CASCADE_ORDER` stops at CHAOS, and its doc
        says TIER1/TIER2 "are appended by whatever runs them" — this is that.

        - **TIER1**: in = motion stacks scored, passed = scored anomalous.
        - **TIER2**: in = escalations, passed = named one of the four classes
          (an `UNCLASSIFIED` outcome — timeout, error, no model — is in and
          not passed, which is what makes FR-M03-17's rate visible).
        """
        if stage not in (GatekeeperStage.TIER1, GatekeeperStage.TIER2):
            raise ValueError(f"{stage} is a cascade stage; use record()")
        counts = self._counts[stage]
        counts[0] += 1
        if passed:
            counts[1] += 1

    def snapshot(self) -> dict[GatekeeperStage, tuple[int, int]]:
        return {stage: (v[0], v[1]) for stage, v in self._counts.items()}

    def pass_rates(self) -> dict[GatekeeperStage, float]:
        """Fraction passing each stage, for the live chart."""
        return {
            stage: (passed / seen if seen else 0.0)
            for stage, (seen, passed) in self.snapshot().items()
        }

    def reaching_tier1(self) -> float:
        """The number SC-3 is measured on: fraction of frames surviving the
        whole cascade. Target < 10 %."""
        counts = self.snapshot()
        entered = counts.get(GatekeeperStage.FRAME_SKIP, (0, 0))[0]
        survived = counts.get(GatekeeperStage.CHAOS, (0, 0))[1]
        return survived / entered if entered else 0.0

    def drain(self, *, now: datetime | None = None) -> list[GatekeeperMetric]:
        """Take the accumulated rows and start a new bucket.

        Returns rows rather than writing them: this runs inside a per-camera
        frame loop, and a database round trip does not belong there. The caller
        batches across cameras.
        """
        rows = [
            GatekeeperMetric(
                camera_id=self._camera_id,
                bucket_start=self._bucket,
                stage=stage,
                frames_in=seen,
                frames_passed=passed,
                shadow_mode=self._shadow,
            )
            for stage, (seen, passed) in self.snapshot().items()
            if seen > 0
        ]
        self._counts.clear()
        self._bucket = bucket_for(now or datetime.now(timezone.utc))
        return rows

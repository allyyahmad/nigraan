"""Shadow mode, and the rate it exists to measure — FR-M10-06/07, task 5.8.

> **FR-M10-06** — Report the **false-alarm rate in alerts per camera per hour**
> on normal footage, measured in shadow mode.
>
> **FR-M10-07** — Support a **shadow mode** in which the pipeline runs and logs
> every candidate alert … **without creating incidents or notifying anyone**.

**The rate is the deliverable, not the table.** SC-9 is *"≤ 2 unverified alerts
per camera per 8-hour shift"*, and `SCOPE_v2.md` calls it "the metric that
actually determines deployability". A model with excellent F1 that interrupts an
operator four times a shift is a model nobody is looking at by week two.

**Two subtleties decide whether the number means anything.**

*Per camera-hour of **observation**, not of wall clock.* A camera that was
offline for six of the eight hours did not earn a quiet shift — it earned no
shift at all. `coverage_gaps` records exactly when each camera was blind
(FR-M02-04a), so the denominator subtracts it. Without that, an estate with
flaky cameras reports a false-alarm rate that improves every time a camera
fails, which is precisely backwards.

*A rate over cameras is not the mean of per-camera rates.* Both are defensible
numbers and they answer different questions; SC-9 is a promise about **each**
camera, so `worst_camera` is the figure that decides pass or fail, and the
estate mean is reported beside it as context rather than as the answer.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.coverage import CoverageGap
from app.models.shadow import ShadowAlert

log = logging.getLogger(__name__)

#: SC-9's unit. An 8-hour shift is how the promise is phrased and how a control
#: room is actually staffed.
SHIFT_HOURS = 8

#: SC-9's threshold: 2 unverified alerts per camera per shift.
SC9_ALERTS_PER_SHIFT = 2


@dataclass(slots=True, frozen=True)
class CameraRate:
    camera_id: uuid.UUID
    alerts: int
    observed_hours: float

    @property
    def per_hour(self) -> float:
        return self.alerts / self.observed_hours if self.observed_hours > 0 else 0.0

    @property
    def per_shift(self) -> float:
        return self.per_hour * SHIFT_HOURS

    @property
    def measurable(self) -> bool:
        """Whether this camera observed anything at all.

        **A camera with no observed hours has no false-alarm rate**, and saying
        it has one of zero is the most dangerous possible answer: `alerts / 0`
        guarded to `0.0` makes a blind camera the best-behaved on the estate.
        Found by a test whose fixture happened to pick the one camera that has
        been offline since 2026-09-11.
        """
        return self.observed_hours > 0

    @property
    def passes_sc9(self) -> bool:
        """**Unmeasurable is not passing.** A camera that raised alerts while
        recorded as blind is a contradiction in the data, and reporting it as
        compliant would hide both problems at once."""
        return self.measurable and self.per_shift <= SC9_ALERTS_PER_SHIFT


@dataclass(slots=True, frozen=True)
class ShadowReport:
    """What a shadow run measured — FR-M10-06."""

    since: datetime
    until: datetime
    cameras: list[CameraRate]
    config_label: str | None = None

    @property
    def total_alerts(self) -> int:
        return sum(c.alerts for c in self.cameras)

    @property
    def observed_hours(self) -> float:
        return sum(c.observed_hours for c in self.cameras)

    @property
    def estate_per_shift(self) -> float:
        """Alerts per camera-hour across the estate, scaled to a shift.

        Context, **not the verdict**. An estate of nine quiet cameras and one
        screaming one averages to something acceptable while an operator is
        being interrupted constantly by the tenth.
        """
        hours = self.observed_hours
        return (self.total_alerts / hours * SHIFT_HOURS) if hours > 0 else 0.0

    @property
    def worst_camera(self) -> CameraRate | None:
        """**The figure SC-9 is judged on.** The promise is per camera."""
        return max(self.cameras, key=lambda c: c.per_shift, default=None)

    @property
    def unmeasurable(self) -> list[CameraRate]:
        """Cameras that raised alerts while recorded as blind for the window.

        A contradiction in the data rather than a rate: either the coverage gap
        is stale or the alert is. Either way the run cannot speak for these
        cameras, and `EVAL_PLAN.md`'s dry-run week should not silently count
        them as evidence.
        """
        return [c for c in self.cameras if not c.measurable]

    @property
    def passes_sc9(self) -> bool:
        return bool(self.cameras) and all(c.passes_sc9 for c in self.cameras)

    def summary(self) -> str:
        worst = self.worst_camera
        if worst is None:
            return "No cameras observed in this window."
        sentence = (
            f"{self.total_alerts} shadow alerts over {self.observed_hours:.1f} camera-hours; "
            f"worst camera {worst.per_shift:.2f}/shift, estate mean "
            f"{self.estate_per_shift:.2f}/shift; SC-9 "
            f"({SC9_ALERTS_PER_SHIFT}/shift) {'met' if self.passes_sc9 else 'NOT met'}."
        )
        if self.unmeasurable:
            sentence += (
                f" {len(self.unmeasurable)} camera(s) raised alerts while recorded as"
                " blind and cannot be measured."
            )
        return sentence


async def record_alert(
    db: AsyncSession,
    *,
    camera_id: uuid.UUID,
    crime_class: str,
    source: str,
    detected_at: datetime,
    zone_id: uuid.UUID | None = None,
    priority: str | None = None,
    confidence: float | None = None,
    config_label: str | None = None,
    correlation_id: str | None = None,
) -> uuid.UUID:
    """Write one candidate alert. **Creates no incident and notifies nobody.**"""
    alert = ShadowAlert(
        camera_id=camera_id,
        zone_id=zone_id,
        crime_class=crime_class,
        source=source,
        priority=priority,
        confidence=confidence,
        detected_at=detected_at,
        config_label=config_label,
        correlation_id=correlation_id,
    )
    db.add(alert)
    await db.commit()
    await db.refresh(alert)
    return alert.shadow_id


async def observed_hours(
    db: AsyncSession, camera_id: uuid.UUID, *, since: datetime, until: datetime
) -> float:
    """Hours this camera was actually watching, gaps subtracted.

    **The denominator is where this measurement is won or lost.** Using wall
    clock instead would mean an estate with failing cameras reports a steadily
    improving false-alarm rate — the cameras that raise nothing because they are
    dark would count as cameras behaving well.
    """
    window = (until - since).total_seconds() / 3600
    if window <= 0:
        return 0.0

    gaps = (
        (
            await db.execute(
                select(CoverageGap).where(
                    CoverageGap.camera_id == camera_id,
                    CoverageGap.gap_start <= until,
                )
            )
        )
        .scalars()
        .all()
    )

    blind = timedelta()
    for gap in gaps:
        # An open gap (`gap_end IS NULL`) runs to the end of the window.
        start = max(gap.gap_start, since)
        finish = min(gap.gap_end or until, until)
        if finish > start:
            blind += finish - start

    return max(0.0, window - blind.total_seconds() / 3600)


async def measure(
    db: AsyncSession, *, since: datetime, until: datetime, config_label: str | None = None
) -> ShadowReport:
    """FR-M10-06's report over one window."""
    query = (
        select(ShadowAlert.camera_id, func.count(ShadowAlert.shadow_id))
        .where(ShadowAlert.detected_at >= since, ShadowAlert.detected_at <= until)
        .group_by(ShadowAlert.camera_id)
    )
    if config_label is not None:
        query = query.where(ShadowAlert.config_label == config_label)

    counts = dict((await db.execute(query)).all())

    # **Every camera that raised an alert, and no others.** A camera with no
    # shadow alerts in the window is not evidence of a good false-alarm rate —
    # it may simply have been dark, which `observed_hours` would show as zero
    # and a naive `alerts / 0` would report as perfect.
    cameras = [
        CameraRate(
            camera_id=camera_id,
            alerts=count,
            observed_hours=await observed_hours(db, camera_id, since=since, until=until),
        )
        for camera_id, count in counts.items()
    ]

    return ShadowReport(since=since, until=until, cameras=cameras, config_label=config_label)


__all__ = [
    "SC9_ALERTS_PER_SHIFT",
    "SHIFT_HOURS",
    "CameraRate",
    "ShadowReport",
    "measure",
    "observed_hours",
    "record_alert",
]

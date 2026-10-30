"""`WeaponBranch` — WORKFLOW B3, per camera, FR-M03-09/10/11, task 5.9a.

    Bouncer-2 pass ─(1 in N)─► detector ─► persists ≥ 3 samples? ─► carrier
        ─► in a guard zone during its shift? ─yes─► AUTHORISED_GUARD (audited)
                                             └─no──► hold for the window
                                                     + weapon_signal on the stream

**A parallel branch, not a cascade stage.** It runs beside Bouncer 3 on frames
Bouncer 2 passed — frames with people in them — and drops nothing.

**What each step is for**, in the workflow's order:

1. **Duty cycle**: one Bouncer-2 pass in `weapon_detector_stride` (default 3,
   hot-reloaded — FR-M13-05). Counted over passes, not seconds, so a busy scene
   is sampled as densely as the requirement asks (D64).
2. **Persistence**: a weapon must be found on `WEAPON_PERSISTENCE_SAMPLES`
   consecutive detector runs. Single-frame YOLO artefacts — a dark object, a
   hand pose — are what this removes, and they are most of what a weapon
   detector at CCTV resolution produces.
3. **Carrier**: the person whose box holds the weapon's centre, or failing that
   overlaps it most, or failing that the nearest. Their **ground point** is what
   the guard-zone test uses — the same reference the zone rule uses, because a
   guard is where their feet are.
4. **Shift**: a guard zone *during its own schedule*. WORKFLOW B3 calls that
   "that zone's registered shift window", so the zone's `active_schedule` is the
   shift; there is no second roster to drift from it. Off-shift carrying inside
   the booth still signals.
5. **Suppressed** → audited as `AUTHORISED_GUARD`, once per zone per window, so
   twelve samples of one guard are one audit row rather than twelve.
6. **Otherwise** the weapon is **held** in Redis for the correlation window —
   an alert raised inside it attaches the weapon at creation — and a
   `weapon_signal` goes on the stream, once per window, for M06 to attach to an
   alert that is *already* open. **Neither raises an alert** (BDR-007).
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from datetime import datetime

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_correlation_id
from app.pipeline import correlation
from app.pipeline.events import WeaponSignal, publish
from app.pipeline.gatekeeper.bouncer2_person import PersonDetection
from app.pipeline.gatekeeper.cascade import CascadeResult
from app.pipeline.weapon.detector import WeaponDetection, WeaponDetector

log = logging.getLogger(__name__)

_SIGNAL_CLAIM = "weaponclaim"
_AUTHORISED_CLAIM = "weaponauth"


def carrier_of(weapon: WeaponDetection, people: list[PersonDetection]) -> PersonDetection | None:
    """Who is holding it: containment, then overlap, then distance."""
    if not people:
        return None
    wx = (weapon.box.x1 + weapon.box.x2) / 2
    wy = (weapon.box.y1 + weapon.box.y2) / 2

    holding = [p for p in people if p.box.x1 <= wx <= p.box.x2 and p.box.y1 <= wy <= p.box.y2]
    if holding:
        # The smallest containing box: a weapon held in front of a distant
        # person is inside both boxes, and the nearer, larger one is not the
        # carrier more often than the tight one is.
        return min(holding, key=lambda p: (p.box.x2 - p.box.x1) * (p.box.y2 - p.box.y1))

    def overlap(p: PersonDetection) -> float:
        w = min(p.box.x2, weapon.box.x2) - max(p.box.x1, weapon.box.x1)
        h = min(p.box.y2, weapon.box.y2) - max(p.box.y1, weapon.box.y1)
        return max(w, 0.0) * max(h, 0.0)

    best = max(people, key=overlap)
    if overlap(best) > 0:
        return best

    def distance(p: PersonDetection) -> float:
        px, py = (p.box.x1 + p.box.x2) / 2, (p.box.y1 + p.box.y2) / 2
        return (px - wx) ** 2 + (py - wy) ** 2

    return min(people, key=distance)


class WeaponBranch:
    """Per camera. Holds the duty-cycle phase and the persistence run."""

    def __init__(
        self,
        camera_id: uuid.UUID,
        *,
        redis: aioredis.Redis,
        detector: WeaponDetector,
        stride: int = 3,
        persistence: int | None = None,
        session_factory: Callable[[], AsyncSession] | None = None,
        publish_signals: bool = True,
    ) -> None:
        self.camera_id = camera_id
        self._redis = redis
        self._detector = detector
        self._stride = max(1, int(stride))
        self._persistence = max(
            1, persistence if persistence is not None else settings.WEAPON_PERSISTENCE_SAMPLES
        )
        self._session_factory = session_factory
        # False in shadow mode: run and log, publish nothing (FR-M10-07).
        self._publish = publish_signals
        self._passes = 0
        self._run = 0

    @property
    def active(self) -> bool:
        return self._detector.impl_name != "none"

    def retune(self, *, stride: int) -> None:
        """FR-M13-05's weapon-detector rate, from the next Bouncer-2 pass."""
        self._stride = max(1, int(stride))

    def reset(self) -> None:
        self._passes = 0
        self._run = 0

    def _due(self, result: CascadeResult) -> bool:
        """A Bouncer-2 pass — people found — and this one is in the duty cycle."""
        if not result.people:
            return False
        self._passes += 1
        return (self._passes - 1) % self._stride == 0

    async def observe(
        self, image, result: CascadeResult, *, at: datetime, binding=None
    ) -> WeaponDetection | None:
        """One frame. Returns the confirmed weapon when one is signalled."""
        if not self.active or not self._due(result):
            return None

        found = await asyncio.to_thread(self._detector.detect, image)
        if not found:
            self._run = 0
            return None
        self._run += 1
        if self._run < self._persistence:
            return None

        weapon = max(found, key=lambda w: w.confidence)
        carrier = carrier_of(weapon, result.people)

        guard_zone = None
        if binding is not None and carrier is not None:
            guard_zone = binding.engine.evaluate(
                carrier.box,
                now=at,
                zone_ids=binding.for_camera(self.camera_id),
                guard_zones=True,
            )
        if guard_zone is not None:
            await self._authorised(weapon, guard_zone, at=at)
            return None

        await self._signal(weapon, at=at)
        return weapon

    async def _authorised(self, weapon: WeaponDetection, zone, *, at: datetime) -> None:
        """WORKFLOW B3 step 5 — suppressed, and audited once per zone per window."""
        log.info(
            "camera %s: %s %.2f carried inside guard zone %s during its shift — "
            "AUTHORISED_GUARD, no signal (FR-M03-10)",
            self.camera_id,
            weapon.label,
            weapon.confidence,
            zone.zone_name,
        )
        claimed = await self._redis.set(
            f"{_AUTHORISED_CLAIM}:{self.camera_id}:{zone.zone_id}",
            "1",
            ex=settings.ZONE_CORRELATION_WINDOW_SECONDS,
            nx=True,
        )
        if not claimed or self._session_factory is None:
            return
        try:
            from app.utils.audit import audit_log

            async with self._session_factory() as db:
                await audit_log(
                    db,
                    action="AUTHORISED_GUARD",
                    details={
                        "camera_id": str(self.camera_id),
                        "zone_id": str(zone.zone_id),
                        "zone": zone.zone_name,
                        "label": weapon.label,
                        "confidence": round(weapon.confidence, 3),
                        "at": at.isoformat(),
                    },
                )
                await db.commit()
        except Exception:
            # An audit row lost is a gap in the record; a camera lost is a gap
            # in the surveillance. Same rule as every other side path here.
            log.exception("camera %s: could not audit AUTHORISED_GUARD", self.camera_id)

    async def _signal(self, weapon: WeaponDetection, *, at: datetime) -> None:
        box = (weapon.box.x1, weapon.box.y1, weapon.box.x2, weapon.box.y2)
        # Held — and refreshed while it stays in view — so an alert raised in
        # the next 30 s attaches it at creation (B3 step 7).
        await correlation.hold_weapon(
            self._redis,
            self.camera_id,
            label=weapon.label,
            confidence=weapon.confidence,
            bbox=box,
        )
        if not self._publish:
            log.info(
                "[shadow] camera %s: weapon %s %.2f would be signalled",
                self.camera_id,
                weapon.label,
                weapon.confidence,
            )
            return
        # One stream signal per window: M06 attaches it to an open alert, and a
        # weapon visible for a minute must not raise that alert four levels.
        claimed = await self._redis.set(
            f"{_SIGNAL_CLAIM}:{self.camera_id}",
            "1",
            ex=settings.ZONE_CORRELATION_WINDOW_SECONDS,
            nx=True,
        )
        if not claimed:
            return
        log.warning(
            "camera %s: weapon signal — %s %.2f, persisted %d samples",
            self.camera_id,
            weapon.label,
            weapon.confidence,
            self._run,
        )
        await publish(
            self._redis,
            WeaponSignal(
                camera_id=self.camera_id,
                label=weapon.label,
                confidence=weapon.confidence,
                detected_at=at,
                bbox=box,
                correlation_id=get_correlation_id(),
            ),
        )


__all__ = ["WeaponBranch", "carrier_of"]

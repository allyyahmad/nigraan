"""Camera loss is a security event — FR-M02-04/04a/04b, task 4.4a.

Closes drift item **D37**.

`StreamReader` has measured HEALTHY / DEGRADED / OFFLINE since task 3.4a and
nothing acted on it: the state lived in a Redis key with a 35-second TTL, so an
estate could go blind on one camera and the only trace expired before anyone
looked. This is the half that makes the measurement matter.

**Three things happen on a transition, and they are different things.**

1. `cameras.status` is persisted, because the API serves it and the operator's
   grid renders it. A status that only exists in the pipeline's memory is not a
   status anybody can see.
2. A `coverage_gaps` row opens on the way down and closes on the way back up —
   FR-M02-04b's "were we blind here?" is a question about *intervals*, and an
   interval needs both ends. `gap_end IS NULL` is an open gap.
3. On OFFLINE, a `CAMERA_OFFLINE` incident is published to the same detection
   stream everything else uses. **Losing sight of a place is a security fact,
   not a maintenance ticket** (FR-M02-04a) — so it becomes an incident the
   operator triages, not a red dot they learn to ignore.

**Gaps are a level; the incident is an edge.** That split matters, and it took
running to find. Reacting only to *transitions* meant a camera that was already
down when the system started never got a gap at all — the state never changed,
so nothing was recorded, and FR-M02-04b could not answer "were we blind here?"
for precisely the camera that was. Gap management therefore enforces an
invariant instead: **an unhealthy camera has an open gap, a healthy one does
not.** That is idempotent, self-healing after a crash, and safe to run from more
than one process.

The incident stays edge-triggered, because it is an event rather than a state.
Republishing it every ten seconds for as long as a camera stayed down is how an
operator learns to ignore the one alert class that matters most.

**DEGRADED opens a gap but raises no incident.** A camera at 60 % frame rate is
still watching; FR-M02-04a's security event is *loss*, and an incident per
degraded camera would train the operator to dismiss exactly the alert class that
matters. The gap still opens, because "were we blind here?" wants to know that
the footage is thin.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.camera import Camera, CameraStatus
from app.models.coverage import CoverageGap, GapCause
from app.models.incident import CrimeClass, IncidentSource
from app.pipeline.events import DetectionEvent, publish

log = logging.getLogger(__name__)

#: A camera not watching at full rate is a gap, whatever the reason.
_GAP_CAUSE: dict[CameraStatus, GapCause] = {
    CameraStatus.OFFLINE: GapCause.OFFLINE,
    CameraStatus.DEGRADED: GapCause.DEGRADED,
}


async def open_gap(
    db: AsyncSession, camera_id: uuid.UUID, cause: GapCause, *, at: datetime | None = None
) -> CoverageGap | None:
    """Start a coverage gap, unless one is already open.

    Returns the row, or `None` if a gap was already running — which is not an
    error but the normal case for a camera that has been down a while.
    """
    existing = (
        await db.execute(
            select(CoverageGap).where(
                CoverageGap.camera_id == camera_id, CoverageGap.gap_end.is_(None)
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return None

    gap = CoverageGap(camera_id=camera_id, gap_start=at or datetime.now(timezone.utc), cause=cause)
    db.add(gap)
    return gap


async def close_gap(
    db: AsyncSession, camera_id: uuid.UUID, *, at: datetime | None = None
) -> CoverageGap | None:
    """End the open gap for this camera, if there is one."""
    gap = (
        await db.execute(
            select(CoverageGap).where(
                CoverageGap.camera_id == camera_id, CoverageGap.gap_end.is_(None)
            )
        )
    ).scalar_one_or_none()
    if gap is None:
        return None
    gap.gap_end = at or datetime.now(timezone.utc)
    return gap


async def record_status(
    db: AsyncSession,
    redis: aioredis.Redis,
    camera_id: uuid.UUID,
    observed: CameraStatus,
    *,
    at: datetime | None = None,
) -> bool:
    """Apply one camera's observed state. Returns whether anything changed.

    The caller does not need to know what changed or in which direction — this
    compares against what is stored and does the right thing, which is what
    makes it safe to call on a timer from more than one process.
    """
    # DEMO ONLY: the scripted demo restarting its video player is not a camera failure; while it
    # does (a minute at most), a camera is not marked degraded or offline.
    if (
        (settings.DEMO_MODE or settings.RECORDING_MODE)
        and observed is not CameraStatus.HEALTHY
        and await redis.exists("demo:restarting")
    ):
        return False
    # DEMO ONLY: during a recording one laptop runs the cameras, the models and every console, and a
    # brief frame-rate dip there is the laptop, not the camera. It is not recorded as DEGRADED (a
    # camera that stops is still OFFLINE, with its alert).
    if (settings.DEMO_MODE or settings.RECORDING_MODE) and observed is CameraStatus.DEGRADED:
        observed = CameraStatus.HEALTHY
    moment = at or datetime.now(timezone.utc)
    camera = (
        await db.execute(select(Camera).where(Camera.camera_id == camera_id))
    ).scalar_one_or_none()
    if camera is None:
        log.warning("status reported for unknown camera %s", camera_id)
        return False

    previous = camera.status
    transitioned = previous != observed
    if transitioned:
        camera.status = observed
        log.info("camera %s: %s -> %s", camera_id, previous.value, observed.value)

    # -- the level: an unhealthy camera has an open gap, a healthy one has not -
    if observed is CameraStatus.HEALTHY:
        closed = await close_gap(db, camera_id, at=moment)
        if closed is not None:
            log.info(
                "camera %s: coverage restored after %.0fs",
                camera_id,
                (closed.gap_end - closed.gap_start).total_seconds(),
            )
        return transitioned or closed is not None

    # A camera going OFFLINE while a DEGRADED gap is open keeps the original
    # start: the question is when coverage was lost, and it was lost when the
    # rate first dropped, not when the connection finally died.
    opened = await open_gap(db, camera_id, _GAP_CAUSE[observed], at=moment)

    # -- the edge: the security event fires once, on the way down --------------
    if transitioned and observed is CameraStatus.OFFLINE:
        await _raise_camera_offline(redis, camera, moment)

    return transitioned or opened is not None


async def _raise_camera_offline(redis: aioredis.Redis, camera: Camera, at: datetime) -> None:
    """Publish the loss onto the same stream every other detection uses.

    **Not a separate notification path.** It goes through the detection stream
    so it gets the same durability, the same exactly-once handling and the same
    triage as anything else — and so the operator meets it in the queue they
    already watch rather than in a status panel they do not.
    """
    # DEMO ONLY: the scripted demo restarting its own video is not a camera failure.
    if (settings.DEMO_MODE or settings.RECORDING_MODE) and await redis.exists("demo:restarting"):
        log.info("camera %s blinked while the demo restarted its video; no alert", camera.name)
        return
    event = DetectionEvent(
        camera_id=camera.camera_id,
        source=IncidentSource.SYSTEM,
        crime_class=CrimeClass.CAMERA_OFFLINE,
        # Zero, and meaningful: no model was consulted. The operator surface
        # reads `source` and renders this as a system fact, not a 0 % detection.
        confidence=0.0,
        weapon_signal=False,
        detection_time=at,
        # **No zone id, deliberately — D36.** This used to pass
        # `cameras.zone_id`, which named the estate area the camera watches and
        # not a polygon in its frame; FR-M02-04a then read an arming schedule
        # off the wrong row. The triage consumer resolves the covering zones
        # itself, from `zones.camera_id`, and considers all of them. A camera
        # going dark is a fact about the camera, and this process has no
        # business guessing which of its polygons to name.
        zone_id=None,
        contributing_sources=[IncidentSource.SYSTEM.value],
        modality="camera_health",
    )
    await publish(redis, event)
    log.warning(
        "camera %s (%s) is OFFLINE — raised a security event", camera.camera_id, camera.name
    )

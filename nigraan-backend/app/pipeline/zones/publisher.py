"""Publishing a `ZoneEvent`, and not publishing it twice — task 3.3, FR-M03-18.

A zone match becomes an event on the **same** `detection` stream the classifier
publishes to, discriminated by `source = ZONE_RULE` (BDR-003). The Triage
consumer needs no special case: it already assigns HIGH to a zone event by
FR-M06-02, and `IncidentSource` is what tells a rule-raised Intrusion apart from
a model detection everywhere downstream.

**The suppression is the interesting half.** FR-M03-18: one occurrence in the
world is one row on the operator's screen. Two things produce duplicates here
and they are different problems:

1. **The same person, frame after frame.** A person standing in a zone is
   matched at 10 fps for as long as they stand there. Without suppression that
   is six hundred incidents a minute, and the operator's queue is destroyed by
   the feature working correctly.

2. **A zone rule and the classifier both firing** for one real occurrence — a
   fight inside a restricted area. Both are true; they are not two events. The
   incident keeps the higher priority and records both origins in
   `contributing_sources`, which is what the operator surface renders as
   *Corroborated*.

Redis holds the suppression state rather than a process-local dict, because M03
runs one task per camera and may eventually run more than one process. A local
cache would suppress per worker and duplicate across them.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone

import redis.asyncio as aioredis

from app.core.config import settings
from app.models.incident import CrimeClass, IncidentSource
from app.pipeline import correlation
from app.pipeline.events import DetectionEvent, publish
from app.pipeline.zones.rule_engine import BoundingBox, ZoneMatch

log = logging.getLogger(__name__)

# One key per (camera, zone). Its TTL *is* the correlation window: an expiring
# key needs no sweeper, and there is no cleanup path to forget to run.
_SUPPRESS_PREFIX = "zoneseen"

# The cross-source facts — where the classifier and the zone rules last fired,
# and any held weapon — live in `app/pipeline/correlation.py`, shared with the
# classifier's publisher.


def _zone_key(camera_id: uuid.UUID, zone_id: uuid.UUID) -> str:
    return f"{_SUPPRESS_PREFIX}:{camera_id}:{zone_id}"


async def zone_fired_recently(redis: aioredis.Redis, camera_id: uuid.UUID) -> bool:
    """Whether any zone on this camera raised an Intrusion inside the window."""
    return await correlation.zone_seen(redis, camera_id) is not None


async def note_model_detection(
    redis: aioredis.Redis, camera_id: uuid.UUID, bbox: correlation.Box | None = None
) -> None:
    """Record that the classifier fired on this camera, and where."""
    await correlation.note_model(redis, camera_id, bbox)


async def publish_zone_event(
    redis: aioredis.Redis,
    *,
    camera_id: uuid.UUID,
    match: ZoneMatch,
    detected_at: datetime | None = None,
    correlation_id: str | None = None,
    bbox: BoundingBox | None = None,
) -> str | None:
    """Publish an Intrusion, or `None` if it was suppressed as a duplicate.

    Returns the stream message id when something was published, so a caller can
    log the difference between "raised" and "seen again".
    """
    key = _zone_key(camera_id, match.zone_id)

    # SET NX EX: claim the window atomically. A plain get-then-set would let two
    # frames a millisecond apart both see an empty key and both publish, which
    # at 10 fps is not a theoretical race.
    claimed = await redis.set(key, "1", ex=settings.ZONE_CORRELATION_WINDOW_SECONDS, nx=True)
    if not claimed:
        log.debug(
            "zone %s on camera %s already raised within the correlation window",
            match.zone_id,
            camera_id,
        )
        return None

    box = (bbox.x1, bbox.y1, bbox.x2, bbox.y2) if bbox is not None else None
    await correlation.note_zone(redis, camera_id, box)

    # FR-M03-18: if the classifier fired on this camera inside the window, and
    # where it fired overlaps this person, this is one occurrence seen two
    # ways — and M06 folds it into the classifier's open incident.
    corroborated = correlation.corroborated_by(await correlation.model_seen(redis, camera_id), box)
    sources = [IncidentSource.ZONE_RULE.value]
    if corroborated:
        sources.append(IncidentSource.MODEL.value)
    # FR-M03-11 / WORKFLOW B3 step 7: a weapon held on this camera attaches to
    # the alert raised inside its window.
    weapon = await correlation.held_weapon(redis, camera_id)

    event = DetectionEvent(
        camera_id=camera_id,
        source=IncidentSource.ZONE_RULE,
        # BDR-003. The rule names the class; no model is consulted, and
        # `Intrusion` is deliberately not something Tier-2 can emit.
        crime_class=CrimeClass.INTRUSION,
        # **Zero, and meaningful.** `confidence` is a model output and there is
        # no model here. The operator surface reads `source` and renders
        # "Deterministic" rather than "0%", precisely so a correct rule finding
        # is not displayed as a failed detection.
        confidence=0.0,
        weapon_signal=weapon is not None,
        detection_time=detected_at or datetime.now(timezone.utc),
        zone_id=match.zone_id,
        # FR-M03-07 lists `bbox` among the fields an event carries, and until
        # task 4.4 no producer had ever set it. FR-M05-02's keyframes draw the
        # overlay from this, so an event without it yields three stills with
        # nothing marked on them.
        bbox=(bbox.x1, bbox.y1, bbox.x2, bbox.y2) if bbox is not None else None,
        correlation_id=correlation_id,
        contributing_sources=sources,
        modality="zone_rule" + (f":weapon={weapon.get('label')}" if weapon else ""),
        corroborates=corroborated,
    )

    message_id = await publish(redis, event)
    log.info(
        "intrusion raised: camera %s zone %s (%s)%s",
        camera_id,
        match.zone_name,
        match.priority.value,
        " corroborated by the classifier" if corroborated else "",
    )
    return message_id

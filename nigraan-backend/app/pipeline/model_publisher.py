"""Publishing a learned detection, and not publishing it twice — FR-M03-07/17/18.

The classifier's counterpart to `zones/publisher.py`, and deliberately the same
shape: a `SET NX EX` claim per camera whose TTL *is* the correlation window, then
one `DetectionEvent` on the shared `detection` stream with `source = MODEL`.
The Triage consumer needs no new case — `assign_priority` already reads
confidence for a model event and routes `UNCLASSIFIED` at MEDIUM (FR-M03-17).

**One claim per camera, not per class.** An escalation that came back
`UNCLASSIFIED` because Tier-2 timed out, followed ten seconds later by one that
says `Fighting`, is one fight seen twice — FR-M03-18's "one event in the world
is one row on the operator's screen". The aggregator already clears its window
on escalation, so the next escalation needs a fresh K of N; this claim is what
stops that fresh run becoming a second incident for the same occurrence.

**Cross-source, both directions** (`app/pipeline/correlation.py`). This event
records where it fired so a later zone event can tell it overlaps; it reads
where a zone last fired, and if the two overlap it sets `corroborates`, which
asks M06 to **fold it into the zone's open incident** rather than raise a
second one (`incidents/fold.py`, closing D60). M03 judges the overlap because
only M03 still holds both boxes; M06 does the write because only M06 may.

**A held weapon attaches here** (FR-M03-11): if the weapon branch confirmed a
weapon on this camera inside the window, the event carries `weapon_signal`.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime

import redis.asyncio as aioredis

from app.core.config import settings
from app.models.incident import CrimeClass, IncidentSource
from app.pipeline import correlation
from app.pipeline.events import DetectionEvent, publish

log = logging.getLogger(__name__)

_CLAIM_PREFIX = "modelclaim"
#: An `UNCLASSIFIED` Tier-2 could not check, shown at MEDIUM (FR-M03-17). Lowest,
#: so the first named answer for the camera raises that same row rather than
#: opening a second one beside it.
_UNCLASSIFIED_CLAIM = "0"
_MEDIUM_CLAIM = "1"
_HIGH_CLAIM = "2"
_CLAIM_RANK = {_UNCLASSIFIED_CLAIM: 0, _MEDIUM_CLAIM: 1, _HIGH_CLAIM: 2}


def _claim_key(camera_id: uuid.UUID) -> str:
    return f"{_CLAIM_PREFIX}:{camera_id}"


async def claim_active(redis: aioredis.Redis, camera_id: uuid.UUID) -> bool:
    """Whether a learned detection on this camera would be suppressed right now.

    Read by the learned path *before* Tier-2 runs: an escalation whose event
    the claim below would discard is a transformer pass nobody will see.

    **Only a HIGH claim stops Tier-2 (D67).** A fight that opens at MEDIUM has
    not been seen at its peak yet; skipping it for 30 s is how a crime in
    progress stayed MEDIUM on the wall.
    """
    value = await redis.get(_claim_key(camera_id))
    return value is not None and _as_text(value) == _HIGH_CLAIM


def _as_text(value: bytes | str) -> str:
    return value.decode() if isinstance(value, bytes) else value


async def publish_model_event(
    redis: aioredis.Redis,
    *,
    camera_id: uuid.UUID,
    crime_class: CrimeClass,
    confidence: float,
    detected_at: datetime,
    onset: datetime | None,
    bbox: tuple[float, float, float, float] | None = None,
    modality: str | None = None,
    correlation_id: str | None = None,
    claim: bool = True,
    high: bool = False,
    sustained: bool = False,
) -> str | None:
    """Publish one learned detection, or `None` if it duplicates a recent one.

    `claim=False` publishes without taking the camera's correlation window: a
    detection that will only be logged (LOW) must not suppress the next one.
    """
    if crime_class in (CrimeClass.INTRUSION, CrimeClass.CAMERA_OFFLINE):
        # BDR-003 and FR-M02-04a. Neither is something the learned path can
        # say; reaching here would mean a caller widened a class it should not
        # have, and publishing it would put a model's guess where a rule's
        # certainty belongs.
        raise ValueError(f"{crime_class.value} is not a learned class")

    if high:
        level = _HIGH_CLAIM
    elif crime_class is CrimeClass.UNCLASSIFIED:
        level = _UNCLASSIFIED_CLAIM
    else:
        level = _MEDIUM_CLAIM
    claimed = not claim or await redis.set(
        _claim_key(camera_id), level, ex=settings.ZONE_CORRELATION_WINDOW_SECONDS, nx=True
    )
    upgrades = False
    if not claimed:
        # D67: a stronger answer raises the camera's open alert — a HIGH over a
        # MEDIUM, or any named class over an unclassified anomaly. Same claim,
        # same window, one row on the operator's screen (FR-M03-18).
        current = await redis.get(_claim_key(camera_id))
        held = _CLAIM_RANK.get(_as_text(current)) if current is not None else None
        if held is not None and _CLAIM_RANK[level] > held:
            await redis.set(_claim_key(camera_id), level, keepttl=True)
            claimed = upgrades = True
    if not claimed:
        log.info(
            "camera %s: %s suppressed — the classifier already raised one inside the "
            "%d s correlation window (FR-M03-18)",
            camera_id,
            crime_class.value,
            settings.ZONE_CORRELATION_WINDOW_SECONDS,
        )
        return None

    await correlation.note_model(redis, camera_id, bbox)
    corroborated = correlation.corroborated_by(await correlation.zone_seen(redis, camera_id), bbox)
    sources = [IncidentSource.MODEL.value]
    if corroborated:
        sources.append(IncidentSource.ZONE_RULE.value)
    # FR-M03-11: a weapon held on this camera attaches to this alert.
    weapon = await correlation.held_weapon(redis, camera_id)
    if weapon is not None:
        modality = (modality or "model") + f":weapon={weapon.get('label')}"

    event = DetectionEvent(
        camera_id=camera_id,
        source=IncidentSource.MODEL,
        crime_class=crime_class,
        confidence=float(confidence),
        detection_time=detected_at,
        # FR-M03-05a / FR-M05-01a: evidence anchors to when the run began, not
        # to when the vote was reached or Tier-2 answered.
        event_onset_time=onset,
        bbox=bbox,
        modality=modality,
        correlation_id=correlation_id,
        contributing_sources=sources,
        weapon_signal=weapon is not None,
        corroborates=corroborated,
        sustained=sustained,
        upgrades=upgrades,
    )
    message_id = await publish(redis, event)
    log.info(
        "learned detection raised: camera %s %s %.2f%s",
        camera_id,
        crime_class.value,
        confidence,
        " (a zone rule also fired)" if corroborated else "",
    )
    return message_id


__all__ = ["publish_model_event"]

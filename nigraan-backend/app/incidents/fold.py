"""Folding into an open incident — FR-M03-18 (closing D60) and FR-M03-11.

Two things M03 may report that must **change an incident rather than create
one**:

- **A corroborating detection** (FR-M03-18). A zone rule and the classifier
  firing for one real occurrence — a fight inside a restricted area — are one
  event in the world, and "one event in the world SHALL produce one incident on
  the operator's screen". The incident keeps **the higher priority** and
  records **both contributing sources**. Until task 5.9a, each order produced
  two rows: the second publisher marked its event corroborated and triage
  created a second incident anyway (D60).
- **A weapon signal** (FR-M03-11, BDR-007). It "SHALL raise the priority of an
  existing action or zone alert by one level and annotate the evidence", and
  "SHALL NOT create an alert on its own".

**M03 decides *whether* two things are the same occurrence; M06 does the
write.** M03 still holds both detection boxes, so it judges spatial overlap
(`pipeline/correlation.py`) and sets `corroborates`; only M06 may write an
incident (MODULES §M03 boundary), so the fold is here.

**Promotion to CRITICAL takes the CRITICAL path.** FR-M06-02a: a CRITICAL is
verified and dispatched immediately. An incident raised HIGH and then promoted
by a weapon or a corroborating Shooting is no less critical for having arrived
in two steps, so a `PENDING_VERIFICATION` incident promoted to CRITICAL is
auto-verified and dispatched exactly as one created CRITICAL would be — system
actions, recorded as such on the timeline.

**"Annotate the evidence"** is a `WEAPON_SIGNAL` entry on the incident timeline
carrying the label, confidence and box, plus `weapon_signal = true` on the
incident — which is what the evidence view renders beside the clip. The clip
itself is the camera's recording and is not drawn on.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.rls import system_scope
from app.incidents.priority import raise_one_level
from app.incidents.service import _dispatch_critical, _record_event, find_replayed_transition
from app.models.incident import (
    Incident,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
)
from app.pipeline.events import DetectionEvent, WeaponSignal

log = logging.getLogger(__name__)

#: An incident a new signal can still fold into. Resolved and dismissed ones are
#: closed; folding into them would hide a fresh occurrence inside an old record.
OPEN_STATUSES = (
    IncidentStatus.DETECTED,
    IncidentStatus.PENDING_VERIFICATION,
    IncidentStatus.VERIFIED,
    IncidentStatus.DISPATCHED,
    IncidentStatus.ACKNOWLEDGED,
    IncidentStatus.ON_SCENE,
)

#: "An existing action or zone alert" (FR-M03-11) — never a panic press or a
#: camera-loss event, which are not detections a weapon can corroborate.
DETECTION_SOURCES = (IncidentSource.MODEL, IncidentSource.ZONE_RULE)

_RANK = {
    IncidentPriority.LOW: 0,
    IncidentPriority.MEDIUM: 1,
    IncidentPriority.HIGH: 2,
    IncidentPriority.CRITICAL: 3,
}


def higher(a: IncidentPriority, b: IncidentPriority) -> IncidentPriority:
    return a if _RANK[a] >= _RANK[b] else b


def stream_action_id(message_id: str | None) -> str | None:
    """The timeline's idempotency key for a change made by one stream entry.

    **A redelivered entry must not write its timeline line twice.** The
    consumer commits and then acknowledges; a crash between the two, or a
    reclaim after the idle timeout, hands the same entry over again. Priority
    is safe to reapply (`higher` and the weapon flag are idempotent), but every
    pass added another `CORROBORATED` or `WEAPON_SIGNAL` line. The key rides on
    `client_action_id`, whose unique index per incident (FR-M06-06) already
    stops a replayed guard action the same way.
    """
    return f"stream:{message_id}" if message_id else None


async def _already_applied(db: AsyncSession, incident: Incident, action_id: str | None) -> bool:
    if action_id is None:
        return False
    return await find_replayed_transition(db, incident.incident_id, action_id) is not None


async def find_open_alert(
    db: AsyncSession,
    camera_id: uuid.UUID,
    *,
    sources: tuple[IncidentSource, ...] = DETECTION_SOURCES,
    at: datetime,
) -> Incident | None:
    """The most recent open detection incident on this camera inside the window."""
    since = at - timedelta(seconds=settings.ZONE_CORRELATION_WINDOW_SECONDS)
    async with system_scope(db):
        return (
            await db.execute(
                select(Incident)
                .where(
                    Incident.camera_id == camera_id,
                    Incident.source.in_(sources),
                    Incident.status.in_(OPEN_STATUSES),
                    Incident.detection_time >= since,
                )
                .order_by(Incident.detection_time.desc())
                .limit(1)
            )
        ).scalar_one_or_none()


async def fold_detection(
    db: AsyncSession,
    incident: Incident,
    event: DetectionEvent,
    priority: IncidentPriority,
    *,
    message_id: str | None = None,
) -> bool:
    """FR-M03-18 — the second sighting of one occurrence. True if anything changed."""
    action_id = stream_action_id(message_id)
    async with system_scope(db):
        if await _already_applied(db, incident, action_id):
            return False
        before = incident.priority
        sources = list(incident.contributing_sources or [incident.source.value])
        for source in [incident.source.value, *event.contributing_sources, event.source.value]:
            if source not in sources:
                sources.append(source)
        incident.contributing_sources = sources
        incident.priority = higher(incident.priority, priority)
        # A zone event folding into the classifier's incident brings the zone
        # with it — the operator should see *where*, and FR-M06-02's per-zone
        # routing reads it.
        if incident.zone_id is None and event.zone_id is not None:
            incident.zone_id = event.zone_id
        if event.weapon_signal:
            incident.weapon_signal = True

        await _record_event(
            db,
            incident=incident,
            event_type="CORROBORATED",
            actor_id=None,
            actor_role="SYSTEM",
            prev_status=incident.status,
            new_status=incident.status,
            notes=(
                f"{event.source.value} {event.crime_class.value} "
                f"{event.confidence:.2f} corroborates this incident (FR-M03-18); "
                f"priority {before.value} -> {incident.priority.value}"
            ),
            client_action_id=action_id,
            correlation_id=incident.correlation_id,
        )
        await _promote_if_critical(db, incident, before)
        await db.flush()
        return True


async def raise_detection(
    db: AsyncSession,
    incident: Incident,
    event: DetectionEvent,
    priority: IncidentPriority,
    *,
    message_id: str | None = None,
) -> bool:
    """D67: the same occurrence seen more strongly. One row, now at `priority`.

    False when this stream entry was already applied (a redelivery).
    """
    action_id = stream_action_id(message_id)
    async with system_scope(db):
        if await _already_applied(db, incident, action_id):
            return False
        before = incident.priority
        before_class = incident.crime_class
        incident.priority = higher(incident.priority, priority)
        incident.crime_class = event.crime_class
        incident.confidence = max(incident.confidence, event.confidence)
        if event.weapon_signal:
            incident.weapon_signal = True
        await _record_event(
            db,
            incident=incident,
            event_type="CORROBORATED",
            actor_id=None,
            actor_role="SYSTEM",
            prev_status=incident.status,
            new_status=incident.status,
            notes=(
                f"{before_class.value} raised by {event.crime_class.value} "
                f"{event.confidence:.2f}{' (sustained)' if event.sustained else ''}; "
                f"priority {before.value} -> {incident.priority.value}"
            ),
            client_action_id=action_id,
            correlation_id=incident.correlation_id,
        )
        await _promote_if_critical(db, incident, before)
        await db.flush()
        return True


async def attach_weapon(
    db: AsyncSession,
    incident: Incident,
    signal: WeaponSignal,
    *,
    message_id: str | None = None,
) -> bool:
    """FR-M03-11 — one level up, once, and annotated. True if the priority moved."""
    action_id = stream_action_id(message_id)
    async with system_scope(db):
        if await _already_applied(db, incident, action_id):
            return False
        before = incident.priority
        first = not incident.weapon_signal
        if first:
            incident.weapon_signal = True
            incident.priority = raise_one_level(incident.priority)
        await _record_event(
            db,
            incident=incident,
            event_type="WEAPON_SIGNAL",
            actor_id=None,
            actor_role="SYSTEM",
            prev_status=incident.status,
            new_status=incident.status,
            notes=(
                f"{signal.label} {signal.confidence:.2f} at "
                f"{[round(v, 3) for v in signal.bbox] if signal.bbox else 'unknown'} — "
                + (
                    f"priority {before.value} -> {incident.priority.value} (FR-M03-11)"
                    if first
                    # One bump per incident: a weapon in view for a minute is
                    # one weapon, not four reasons to escalate.
                    else "already weapon-flagged; annotated only"
                )
            ),
            client_action_id=action_id,
            correlation_id=incident.correlation_id or signal.correlation_id,
        )
        await _promote_if_critical(db, incident, before)
        await db.flush()
        return first


async def _promote_if_critical(db: AsyncSession, incident: Incident, before) -> None:
    """FR-M06-02a for an incident that *became* CRITICAL."""
    if incident.priority is not IncidentPriority.CRITICAL or before is IncidentPriority.CRITICAL:
        return
    if incident.status is IncidentStatus.PENDING_VERIFICATION:
        incident.auto_verified = True
        await _record_event(
            db,
            incident=incident,
            event_type="AUTO_VERIFIED",
            actor_id=None,
            actor_role="SYSTEM",
            prev_status=IncidentStatus.PENDING_VERIFICATION,
            new_status=IncidentStatus.VERIFIED,
            notes="Promoted to CRITICAL — verified as a CRITICAL is on creation (FR-M06-02a).",
            correlation_id=incident.correlation_id,
        )
        incident.status = IncidentStatus.VERIFIED
    if incident.status is IncidentStatus.VERIFIED and incident.guard_id is None:
        await _dispatch_critical(db, incident)


__all__ = ["attach_weapon", "find_open_alert", "fold_detection", "higher", "raise_detection"]

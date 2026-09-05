"""
Incident service — DB operations for creating incidents and applying transitions.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.incidents.state_machine import assert_transition
from app.models.incident import Incident, IncidentEvent, IncidentPriority, IncidentStatus
from app.models.user import User


async def create_incident(db: AsyncSession, data: dict) -> Incident:
    """Create an incident and route it by priority (FR-M06-02a, BDR-008).

    **Priority decides the path, not just the sort order.** A CRITICAL
    armed-robbery alert and a MEDIUM ambiguous-scuffle alert previously followed
    the same queue through the same two people; SCOPE §4.5 promised otherwise
    and no such path existed.

    - **CRITICAL** enters directly at `VERIFIED` with `auto_verified = True`.
      Human review happens *after*, and the operator or Security Command may
      recall it in one action (FR-M06-02b).
    - **Everything else** enters at `PENDING_VERIFICATION` for a human to judge.

    Auto-dispatch of CRITICAL to the nearest on-duty guard is **not** done here.
    It needs a duty roster and guard positions, neither of which exists yet —
    see D33. Until then a CRITICAL incident arrives verified and waits for a
    dispatcher, which is the safe half of the requirement rather than a guess at
    the other half.
    """
    incident = Incident(**data)
    db.add(incident)
    await db.flush()

    is_critical = incident.priority is IncidentPriority.CRITICAL
    target = IncidentStatus.VERIFIED if is_critical else IncidentStatus.PENDING_VERIFICATION

    if is_critical:
        incident.auto_verified = True

    await _record_event(
        db,
        incident=incident,
        event_type="AUTO_VERIFIED" if is_critical else "AUTO_PENDING",
        # The system is the actor for both. `actor_id` is not a foreign key yet
        # (D32), so the zero UUID stands in; when that FK lands this needs a
        # real service principal rather than a magic value.
        actor_id=data.get("operator_id") or uuid.UUID(int=0),
        actor_role="SYSTEM",
        prev_status=IncidentStatus.DETECTED,
        new_status=target,
        correlation_id=incident.correlation_id,
    )
    incident.status = target
    await db.flush()
    return incident


async def find_replayed_transition(
    db: AsyncSession,
    incident_id: uuid.UUID,
    client_action_id: str,
) -> IncidentEvent | None:
    """Return the event a previous identical request already wrote, if any.

    FR-M06-06. The mobile offline queue resends a transition whose response was
    lost, carrying the same `client_action_id`. That resend must return the
    original result rather than a 409 — from the guard's point of view the
    action succeeded, and a spurious conflict for work that was actually done
    is worse than useless.
    """
    result = await db.execute(
        select(IncidentEvent).where(
            IncidentEvent.incident_id == incident_id,
            IncidentEvent.client_action_id == client_action_id,
        )
    )
    return result.scalar_one_or_none()


async def apply_transition(
    db: AsyncSession,
    incident: Incident,
    target: IncidentStatus,
    actor: User,
    event_type: str,
    notes: str | None = None,
    client_action_id: str | None = None,
    correlation_id: str | None = None,
) -> Incident:
    assert_transition(incident.status, target, actor.role)

    prev = incident.status
    incident.status = target
    incident.updated_at = datetime.now(timezone.utc)

    await _record_event(
        db,
        incident=incident,
        event_type=event_type,
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        prev_status=prev,
        new_status=target,
        notes=notes,
        client_action_id=client_action_id,
        correlation_id=correlation_id or incident.correlation_id,
    )
    await db.flush()
    return incident


async def _record_event(
    db: AsyncSession,
    incident: Incident,
    event_type: str,
    actor_id: uuid.UUID,
    actor_role: str,
    prev_status: IncidentStatus | None,
    new_status: IncidentStatus,
    notes: str | None = None,
    client_action_id: str | None = None,
    correlation_id: str | None = None,
) -> IncidentEvent:
    event = IncidentEvent(
        event_id=uuid.uuid4(),
        incident_id=incident.incident_id,
        event_type=event_type,
        actor_id=actor_id,
        actor_role=actor_role,
        ts=datetime.now(timezone.utc),
        prev_status=prev_status.value if prev_status else None,
        new_status=new_status.value,
        notes=notes,
        client_action_id=client_action_id,
        correlation_id=correlation_id,
    )
    db.add(event)
    return event


async def get_incident_with_events(db: AsyncSession, incident_id: uuid.UUID) -> Incident | None:
    result = await db.execute(
        select(Incident)
        .options(selectinload(Incident.events))
        .where(Incident.incident_id == incident_id)
    )
    return result.scalar_one_or_none()


async def get_incidents_paginated(
    db: AsyncSession,
    page: int,
    page_size: int,
    status_filter: IncidentStatus | None = None,
    priority_filter: str | None = None,
    camera_id_filter: str | None = None,
) -> tuple[int, list[Incident]]:
    query = select(Incident)

    if status_filter:
        query = query.where(Incident.status == status_filter)
    if priority_filter:
        query = query.where(Incident.priority == priority_filter)
    if camera_id_filter:
        query = query.where(Incident.camera_id == camera_id_filter)

    # Count
    count_result = await db.execute(select(func.count()).select_from(query.subquery()))
    total = count_result.scalar_one()

    # Page
    offset = (page - 1) * page_size
    paged = await db.execute(
        query.order_by(Incident.detection_time.desc()).offset(offset).limit(page_size)
    )
    items = list(paged.scalars().all())
    return total, items

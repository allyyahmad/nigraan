"""
Incident service — DB operations for creating incidents and applying transitions.
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.rls import system_scope
from app.incidents.duty import find_nearest_on_duty_guard
from app.incidents.state_machine import assert_transition
from app.models.incident import Incident, IncidentEvent, IncidentPriority, IncidentStatus
from app.models.user import User

log = logging.getLogger(__name__)


async def create_incident(
    db: AsyncSession, data: dict, *, exclude_guard: uuid.UUID | None = None
) -> Incident:
    """Create an incident and route it by priority (FR-M06-02a, BDR-008).

    **Priority decides the path, not just the sort order.** A CRITICAL
    armed-robbery alert and a MEDIUM ambiguous-scuffle alert previously followed
    the same queue through the same two people; SCOPE §4.5 promised otherwise
    and no such path existed.

    - **CRITICAL** enters directly at `VERIFIED` with `auto_verified = True`.
      Human review happens *after*, and the operator or Security Command may
      recall it in one action (FR-M06-02b).
    - **Everything else** enters at `PENDING_VERIFICATION` for a human to judge.

    **CRITICAL is now also dispatched immediately**, which is the other half of
    FR-M06-02a and was blocked for three phases by D33: the requirement says
    "the nearest **on-duty** guard" and `USER` had neither a shift state nor a
    position. Task 4.8a added both, so the fast path no longer stops at
    `VERIFIED` waiting for a human to do what the priority already decided.

    When nobody is on shift the incident stays `VERIFIED` and is flagged
    `unassignable` — FR-M06-04b's outcome, reached here for the same reason the
    escalation sweep reaches it. A CRITICAL that cannot be dispatched must look
    different from one that has been.
    """
    # **Raising an incident is the system acting, whoever triggered it — and
    # under RLS that is load-bearing rather than philosophical.** A guard's
    # panic insert carries `guard_id = NULL` (so `exclude_guard` can stop the
    # alarm returning to the presser), which makes the row invisible to that
    # guard under `incidents_select_guard`; the `VERIFIED` update below then
    # matched **0 rows** and raised `StaleDataError`. Postgres applies the
    # SELECT policy when finding rows to update, so a row the actor cannot see
    # is a row they cannot modify. See `app/db/rls.py::system_scope`.
    async with system_scope(db):
        return await _create_incident_unscoped(db, data, exclude_guard=exclude_guard)


async def _create_incident_unscoped(
    db: AsyncSession, data: dict, *, exclude_guard: uuid.UUID | None = None
) -> Incident:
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
        # No user routed this — priority did. `actor_id` is NULL rather than
        # the id of whoever posted the incident, because attributing an
        # automatic decision to a person misreports who made it.
        actor_id=None,
        actor_role="SYSTEM",
        prev_status=IncidentStatus.DETECTED,
        new_status=target,
        correlation_id=incident.correlation_id,
    )
    incident.status = target

    if is_critical:
        await _dispatch_critical(db, incident, exclude_guard=exclude_guard)

    await db.flush()
    return incident


async def _dispatch_critical(
    db: AsyncSession, incident: Incident, *, exclude_guard: uuid.UUID | None = None
) -> None:
    """FR-M06-02a's immediate dispatch. Silent about nothing.

    Split out rather than inlined because the two outcomes are different events
    in the incident's history, and a reviewer asking "why did nobody come?"
    reads that history.
    """
    guard_id = await find_nearest_on_duty_guard(
        db, camera_id=incident.camera_id, zone_id=incident.zone_id, exclude=exclude_guard
    )

    if guard_id is None:
        # Stays VERIFIED. The 90-second sweep will try again, and by then
        # somebody may have come on shift.
        incident.unassignable = True
        await _record_event(
            db,
            incident=incident,
            event_type="AUTO_DISPATCH_FAILED",
            actor_id=None,
            actor_role="SYSTEM",
            prev_status=IncidentStatus.VERIFIED,
            new_status=IncidentStatus.VERIFIED,
            notes="CRITICAL, but no guard is on duty to dispatch (FR-M06-02a, FR-M06-04b).",
            correlation_id=incident.correlation_id,
        )
        log.warning(
            "incident %s is CRITICAL and unassignable: nobody is on shift",
            incident.incident_id,
        )
        return

    incident.guard_id = guard_id
    incident.unassignable = False
    await _record_event(
        db,
        incident=incident,
        event_type="AUTO_DISPATCHED",
        actor_id=None,
        actor_role="SYSTEM",
        prev_status=IncidentStatus.VERIFIED,
        new_status=IncidentStatus.DISPATCHED,
        notes="CRITICAL: dispatched immediately to the nearest on-duty guard (FR-M06-02a).",
        correlation_id=incident.correlation_id,
    )
    incident.status = IncidentStatus.DISPATCHED
    log.warning(
        "incident %s is CRITICAL — dispatched immediately to guard %s",
        incident.incident_id,
        guard_id,
    )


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

    # **As SYSTEM, because the authorisation already happened above this.** The
    # handler read the incident under the actor's own policy — so a guard
    # cannot arrive here holding somebody else's row — and then compared
    # `guard_id` to the caller and answered 403. What remains is the state
    # machine, and running it as the actor breaks correct actions: a guard
    # declining an assignment nulls their own `guard_id` and so removes their
    # visibility of the row mid-transaction, and the `UPDATE` matches nothing.
    async with system_scope(db):
        return await _apply_transition_unscoped(
            db,
            incident,
            target,
            actor,
            event_type,
            notes=notes,
            client_action_id=client_action_id,
            correlation_id=correlation_id,
        )


async def _apply_transition_unscoped(
    db: AsyncSession,
    incident: Incident,
    target: IncidentStatus,
    actor: User,
    event_type: str,
    notes: str | None = None,
    client_action_id: str | None = None,
    correlation_id: str | None = None,
) -> Incident:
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
    actor_id: uuid.UUID | None,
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
    status_filter: list[IncidentStatus] | IncidentStatus | None = None,
    priority_filter: list | None = None,
    camera_id_filter: str | None = None,
    notification_failed: bool | None = None,
    unassignable: bool | None = None,
    open_only: bool = False,
    order: str = "recent",
    search: str | None = None,
) -> tuple[int, list[Incident]]:
    query = select(Incident)

    # B7 (FR-M08-08, D58): one box for an incident's id, its camera's name or
    # area, or its class, across every incident rather than the loaded page.
    # An id is matched from its start, as people read one out ("3f2a…"); the
    # rest anywhere in the text, ignoring case.
    if search and search.strip():
        from sqlalchemy import String, cast, or_

        from app.models.camera import Camera

        term = search.strip()
        like = f"%{term}%"
        cameras = select(Camera.camera_id).where(
            or_(Camera.name.ilike(like), Camera.area.ilike(like))
        )
        query = query.where(
            or_(
                cast(Incident.incident_id, String).ilike(f"{term}%"),
                Incident.camera_id.in_(cameras),
                cast(Incident.crime_class, String).ilike(like),
            )
        )

    if status_filter:
        statuses = status_filter if isinstance(status_filter, list) else [status_filter]
        query = query.where(Incident.status.in_(statuses))
    if priority_filter:
        query = query.where(Incident.priority.in_(priority_filter))
    if camera_id_filter:
        query = query.where(Incident.camera_id == camera_id_filter)
    # B13: the persistent banners (FR-M06-11, FR-M06-04b) ask for every incident
    # carrying a flag, not those that happen to be on the latest page.
    if notification_failed is not None:
        query = query.where(Incident.notification_failed.is_(notification_failed))
    if unassignable is not None:
        query = query.where(Incident.unassignable.is_(unassignable))
    if open_only:
        # Resolved is final; a dismissal can be reopened for a day, but it is not
        # an open case a banner should keep raising.
        query = query.where(
            Incident.status.notin_([IncidentStatus.RESOLVED, IncidentStatus.DISMISSED])
        )

    # Count
    count_result = await db.execute(select(func.count()).select_from(query.subquery()))
    total = count_result.scalar_one()

    # Page
    offset = (page - 1) * page_size
    ordering = [Incident.detection_time.desc()]
    if order == "priority":
        # Spelled out rather than trusting the enum type's declaration order.
        rank = case(
            (Incident.priority == IncidentPriority.CRITICAL, 0),
            (Incident.priority == IncidentPriority.HIGH, 1),
            (Incident.priority == IncidentPriority.MEDIUM, 2),
            else_=3,
        )
        ordering = [rank, *ordering]
    paged = await db.execute(query.order_by(*ordering).offset(offset).limit(page_size))
    items = list(paged.scalars().all())
    return total, items

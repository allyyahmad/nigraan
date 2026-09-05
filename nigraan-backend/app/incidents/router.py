"""
Incident endpoints — /incidents/*
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user, require_role
from app.db.session import get_db
from app.incidents.service import (
    apply_transition,
    create_incident,
    find_replayed_transition,
    get_incident_with_events,
    get_incidents_paginated,
)
from app.models.incident import IncidentStatus
from app.models.user import User, UserRole
from app.schemas.incident import (
    IncidentCreate,
    IncidentDetail,
    IncidentEventOut,
    IncidentOut,
    PaginatedIncidents,
    TransitionRequest,
)

router = APIRouter(prefix="/incidents", tags=["incidents"])


# ── helpers ────────────────────────────────────────────────────────────────────


async def _get_incident_or_404(incident_id: uuid.UUID, db: AsyncSession):
    incident = await get_incident_with_events(db, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return incident


# ── GET /incidents ──────────────────────────────────────────────────────────────


@router.get("", response_model=PaginatedIncidents)
async def list_incidents(
    current_user: Annotated[
        User,
        Depends(require_role(UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: IncidentStatus | None = Query(None),
    priority: str | None = Query(None),
    camera_id: str | None = Query(None),
):
    total, items = await get_incidents_paginated(
        db,
        page=page,
        page_size=page_size,
        status_filter=status,
        priority_filter=priority,
        camera_id_filter=camera_id,
    )
    return PaginatedIncidents(
        total=total,
        page=page,
        page_size=page_size,
        items=items,
    )


# ── GET /incidents/{id} ─────────────────────────────────────────────────────────


@router.get("/{incident_id}", response_model=IncidentDetail)
async def get_incident(
    incident_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)

    # FIELD_GUARD may only access incidents they are assigned to
    if current_user.role == UserRole.FIELD_GUARD:
        if incident.guard_id != current_user.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Field guard may only view their assigned incidents",
            )

    if current_user.role not in (
        UserRole.OPERATOR,
        UserRole.SECURITY_COMMAND,
        UserRole.FIELD_GUARD,
        UserRole.ADMIN,
        UserRole.SOCIETY_MANAGER,
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    return incident


# ── POST /incidents ──────────────────────────────────────────────────────────────


@router.post("", response_model=IncidentOut, status_code=status.HTTP_201_CREATED)
async def create_incident_endpoint(
    body: IncidentCreate,
    current_user: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await create_incident(
        db,
        data={
            "incident_id": uuid.uuid4(),
            "crime_class": body.crime_class,
            "confidence": body.confidence,
            "source": body.source,
            "weapon_signal": body.weapon_signal,
            "camera_id": body.camera_id,
            "zone_id": body.zone_id,
            "detection_time": body.detection_time,
            "event_onset_time": body.event_onset_time,
            "priority": body.priority,
            "correlation_id": body.correlation_id,
            "status": IncidentStatus.DETECTED,
            "operator_id": current_user.user_id,
        },
    )
    await db.commit()
    await db.refresh(incident)
    return incident


# ── POST /incidents/{id}/transitions ─────────────────────────────────────────
#
# FR-M06-05: **one** endpoint for every state change. This replaced seven verb
# endpoints (`/verify`, `/dismiss`, `/dispatch`, `/ack`, `/enroute`, `/onscene`,
# `/resolve`), and the requirement gives the reason plainly — "so the state
# machine is enforced at exactly one point in the code". With seven handlers it
# was enforced in seven, and two of them (`/ack` and `/enroute`) drove the same
# transition, so calling both returned a 409 for an action the guard had every
# reason to think was legitimate.


@router.post("/{incident_id}/transitions", response_model=IncidentOut)
async def transition_incident(
    incident_id: uuid.UUID,
    body: TransitionRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Move an incident to `body.to`.

    Role permission is decided by the state machine per (from, to) pair rather
    than by a decorator, because the same endpoint serves every target and the
    permitted roles differ for each.

    The actor is always `current_user`. Any `actor_id` in the request body is
    ignored — see `TransitionRequest`.
    """
    incident = await _get_incident_or_404(incident_id, db)

    # ── Idempotent replay (FR-M06-06) ─────────────────────────────────────────
    # Checked before validation, not after: a replay of an action that already
    # succeeded must not be rejected for being illegal *now*. The guard sent it
    # when it was legal; the response was lost, not the action.
    if body.client_action_id:
        replayed = await find_replayed_transition(db, incident_id, body.client_action_id)
        if replayed is not None:
            return incident

    # ── Per-target requirements ───────────────────────────────────────────────
    if body.to is IncidentStatus.DISMISSED and body.reason is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A bounded dismissal reason is required (FR-M07-06)",
        )
    if body.to is IncidentStatus.DISPATCHED and body.guard_id is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="guard_id is required when dispatching",
        )

    # A guard may only act on an incident that is actually theirs. The state
    # machine knows FIELD_GUARD is allowed to make the move; only this knows
    # *which* guard. Rejection is included: a guard cannot decline an
    # assignment that was never made to them.
    if current_user.role is UserRole.FIELD_GUARD:
        if incident.guard_id != current_user.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="A guard may only act on incidents assigned to them",
            )

    # ── Apply ─────────────────────────────────────────────────────────────────
    if body.to is IncidentStatus.DISPATCHED:
        guard = await db.get(User, body.guard_id)
        if guard is None or guard.role is not UserRole.FIELD_GUARD:
            # 422 rather than letting the foreign key raise: an unknown guard is
            # bad input, and a database error surfacing as a 500 tells the
            # caller nothing about what they got wrong.
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="guard_id does not identify an active field guard",
            )
        incident.guard_id = body.guard_id

    if body.to is IncidentStatus.DISMISSED:
        incident.dismissal_reason = body.reason

    if body.to is IncidentStatus.RESOLVED and body.guard_outcome is not None:
        incident.guard_outcome = body.guard_outcome

    # A guard declining an assignment (DISPATCHED → VERIFIED) is not a dismissal:
    # the incident is still real, only the assignment failed. Clearing guard_id
    # returns it to the dispatch queue rather than leaving it pinned to someone
    # who already said they cannot attend.
    if body.to is IncidentStatus.VERIFIED and incident.status is IncidentStatus.DISPATCHED:
        incident.guard_id = None

    await apply_transition(
        db,
        incident,
        body.to,
        current_user,
        event_type=body.to.value,
        notes=body.notes,
        client_action_id=body.client_action_id,
    )

    try:
        await db.commit()
    except IntegrityError:
        # Two identical requests raced past the replay check above and both
        # reached the unique index on (incident_id, client_action_id). One won;
        # this one returns what the winner produced, which is the same answer
        # the caller would have got had it arrived a moment later.
        await db.rollback()
        if body.client_action_id:
            return await _get_incident_or_404(incident_id, db)
        raise

    await db.refresh(incident)
    return incident


# ── GET /incidents/{id}/events ────────────────────────────────────────────────────


@router.get("/{incident_id}/events", response_model=list[IncidentEventOut])
async def get_incident_events(
    incident_id: uuid.UUID,
    current_user: Annotated[
        User,
        Depends(require_role(UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)
    return incident.events

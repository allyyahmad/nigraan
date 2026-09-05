"""
Incident endpoints — /incidents/*
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user, require_role
from app.db.session import get_db
from app.incidents.service import (
    apply_transition,
    create_incident,
    get_incident_with_events,
    get_incidents_paginated,
)
from app.models.incident import IncidentStatus
from app.models.user import User, UserRole
from app.schemas.incident import (
    DismissBody,
    DispatchBody,
    IncidentCreate,
    IncidentDetail,
    IncidentEventOut,
    IncidentOut,
    PaginatedIncidents,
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


# ── POST /incidents/{id}/verify ──────────────────────────────────────────────────


@router.post("/{incident_id}/verify", response_model=IncidentOut)
async def verify_incident(
    incident_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_role(UserRole.OPERATOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)
    await apply_transition(
        db, incident, IncidentStatus.VERIFIED, current_user, event_type="VERIFIED"
    )
    await db.commit()
    await db.refresh(incident)
    return incident


# ── POST /incidents/{id}/dismiss ─────────────────────────────────────────────────


@router.post("/{incident_id}/dismiss", response_model=IncidentOut)
async def dismiss_incident(
    incident_id: uuid.UUID,
    body: DismissBody,
    current_user: Annotated[User, Depends(require_role(UserRole.OPERATOR))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)
    incident.dismissal_reason = body.reason
    await apply_transition(
        db,
        incident,
        IncidentStatus.DISMISSED,
        current_user,
        event_type="DISMISSED",
        notes=body.reason,
    )
    await db.commit()
    await db.refresh(incident)
    return incident


# ── POST /incidents/{id}/dispatch ────────────────────────────────────────────────


@router.post("/{incident_id}/dispatch", response_model=IncidentOut)
async def dispatch_incident(
    incident_id: uuid.UUID,
    body: DispatchBody,
    current_user: Annotated[User, Depends(require_role(UserRole.SECURITY_COMMAND))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)
    incident.guard_id = body.guard_id
    await apply_transition(
        db, incident, IncidentStatus.DISPATCHED, current_user, event_type="DISPATCHED"
    )
    await db.commit()
    await db.refresh(incident)
    return incident


# ── POST /incidents/{id}/ack ─────────────────────────────────────────────────────


@router.post("/{incident_id}/ack", response_model=IncidentOut)
async def ack_incident(
    incident_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)
    if incident.guard_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned guard may acknowledge this incident",
        )
    await apply_transition(
        db, incident, IncidentStatus.ACKNOWLEDGED, current_user, event_type="ACKNOWLEDGED"
    )
    await db.commit()
    await db.refresh(incident)
    return incident


# ── POST /incidents/{id}/enroute ──────────────────────────────────────────────────
# enroute is an alias for ack (guard acknowledges and is en-route)
# The state machine has DISPATCHED → ACKNOWLEDGED only, so enroute triggers ack.


@router.post("/{incident_id}/enroute", response_model=IncidentOut)
async def enroute_incident(
    incident_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Alias for /ack — guard is en-route (same state transition: DISPATCHED → ACKNOWLEDGED)."""
    incident = await _get_incident_or_404(incident_id, db)
    if incident.guard_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned guard may update this incident",
        )
    await apply_transition(
        db, incident, IncidentStatus.ACKNOWLEDGED, current_user, event_type="ENROUTE"
    )
    await db.commit()
    await db.refresh(incident)
    return incident


# ── POST /incidents/{id}/onscene ──────────────────────────────────────────────────


@router.post("/{incident_id}/onscene", response_model=IncidentOut)
async def onscene_incident(
    incident_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)
    if incident.guard_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned guard may update this incident",
        )
    await apply_transition(
        db, incident, IncidentStatus.ON_SCENE, current_user, event_type="ON_SCENE"
    )
    await db.commit()
    await db.refresh(incident)
    return incident


# ── POST /incidents/{id}/resolve ──────────────────────────────────────────────────


@router.post("/{incident_id}/resolve", response_model=IncidentOut)
async def resolve_incident(
    incident_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_role(UserRole.FIELD_GUARD))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)
    if incident.guard_id != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the assigned guard may resolve this incident",
        )
    await apply_transition(
        db, incident, IncidentStatus.RESOLVED, current_user, event_type="RESOLVED"
    )
    await db.commit()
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

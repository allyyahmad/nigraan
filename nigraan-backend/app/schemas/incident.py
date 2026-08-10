import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.incident import CrimeClass, IncidentPriority, IncidentStatus

# ── Create ─────────────────────────────────────────────────────────────────────


class IncidentCreate(BaseModel):
    crime_class: CrimeClass
    confidence: float = Field(..., ge=0.0, le=1.0)
    weapon_present: bool = False
    camera_id: str
    detection_time: datetime
    priority: IncidentPriority


# ── Transition bodies ──────────────────────────────────────────────────────────


class DismissBody(BaseModel):
    reason: str = Field(..., min_length=1)


class DispatchBody(BaseModel):
    guard_id: uuid.UUID


# ── Responses ─────────────────────────────────────────────────────────────────


class IncidentEventOut(BaseModel):
    event_id: uuid.UUID
    incident_id: uuid.UUID
    event_type: str
    actor_id: uuid.UUID
    actor_role: str
    ts: datetime
    prev_status: str | None
    new_status: str
    notes: str | None

    model_config = {"from_attributes": True}


class IncidentOut(BaseModel):
    incident_id: uuid.UUID
    crime_class: CrimeClass
    confidence: float
    weapon_present: bool
    camera_id: str
    detection_time: datetime
    priority: IncidentPriority
    status: IncidentStatus
    operator_id: uuid.UUID | None
    guard_id: uuid.UUID | None
    notification_failed: bool
    dismiss_reason: str | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class IncidentDetail(IncidentOut):
    events: list[IncidentEventOut] = []


# ── Paginated list ─────────────────────────────────────────────────────────────


class PaginatedIncidents(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[IncidentOut]

"""Incident request/response shapes.

Realigned alongside migration `003` (plan task 1.4). `IncidentOut` matches
`nigraan-frontend/src/types/index.ts` field for field, minus `person_id`, which
has no column yet — the `persons` table lands with Re-ID in Phase 5 (D24).
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.incident import (
    CrimeClass,
    DismissalReason,
    GuardOutcome,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
)

# ── Create ─────────────────────────────────────────────────────────────────────


class IncidentCreate(BaseModel):
    crime_class: CrimeClass
    # Required, with no default. An incident that cannot say where it came from
    # cannot be reasoned about: `confidence` is meaningless for ZONE_RULE,
    # PANIC and SYSTEM, and BDR-003 turns on telling a rule-raised Intrusion
    # apart from a model detection.
    source: IncidentSource
    confidence: float = Field(..., ge=0.0, le=1.0)
    weapon_signal: bool = False
    camera_id: uuid.UUID
    zone_id: uuid.UUID | None = None
    detection_time: datetime
    event_onset_time: datetime | None = None
    priority: IncidentPriority
    correlation_id: str | None = None


# ── Transition bodies ──────────────────────────────────────────────────────────


class DismissBody(BaseModel):
    # A bounded value, not free text (FR-M07-06). Dismissals feed the
    # active-learning export, and free text cannot be grouped or counted —
    # which is the whole reason the set is bounded.
    reason: DismissalReason


class DispatchBody(BaseModel):
    guard_id: uuid.UUID


class ResolveBody(BaseModel):
    """What the guard found. The only field-sourced ground truth there is."""

    guard_outcome: GuardOutcome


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
    client_action_id: str | None
    correlation_id: str | None
    notes: str | None

    model_config = {"from_attributes": True}


class IncidentOut(BaseModel):
    incident_id: uuid.UUID
    crime_class: CrimeClass
    source: IncidentSource
    confidence: float
    weapon_signal: bool
    camera_id: uuid.UUID
    zone_id: uuid.UUID | None
    detection_time: datetime
    event_onset_time: datetime | None
    priority: IncidentPriority
    status: IncidentStatus

    contributing_sources: list[IncidentSource] | None
    auto_verified: bool
    is_stale: bool
    unassignable: bool

    operator_id: uuid.UUID | None
    guard_id: uuid.UUID | None
    guard_outcome: GuardOutcome | None
    dismissal_reason: DismissalReason | None
    reopened_at: datetime | None

    notification_failed: bool
    correlation_id: str | None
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

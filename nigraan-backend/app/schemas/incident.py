"""Incident request/response shapes.

Realigned alongside migration `003` (plan task 1.4). `IncidentOut` matches
`nigraan-frontend/src/types/index.ts` field for field, minus `person_id`, which
has no column yet — the `persons` table lands with Re-ID in Phase 5 (D24).
"""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models.incident import (
    CrimeClass,
    DismissalReason,
    GuardOutcome,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
    RejectionReason,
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


# ── Transition ─────────────────────────────────────────────────────────────────


class TransitionRequest(BaseModel):
    """Body of `POST /incidents/{id}/transitions` (FR-M06-05).

    One request shape for every state change, because the state machine is
    enforced at exactly one point. The fields that only matter for some targets
    are optional here and required by the endpoint per target — a `DISMISSED`
    without a reason and a `DISPATCHED` without a guard are both rejected.

    **`actor_id` is deliberately absent.** The actor comes from the bearer
    token. Accepting it from the client would let a guard attribute a
    transition to another user on an append-only audit record, and the mobile
    mock contract does exactly that — it is corrected at task 4.9, and ignored
    here regardless of what a client sends.
    """

    to: IncidentStatus

    # Required when `to` is DISMISSED. Bounded, not free text (FR-M07-06):
    # dismissals feed the active-learning export, and free text cannot be
    # grouped, counted or turned into a label.
    reason: DismissalReason | None = None

    # Required when `to` is DISPATCHED.
    guard_id: uuid.UUID | None = None

    # Optional on RESOLVED. The only ground truth the system ever receives from
    # the field, and what M10 measures real precision against.
    guard_outcome: GuardOutcome | None = None

    # Required when a guard declines an assignment (DISPATCHED -> VERIFIED),
    # per FR-M06-17. A separate field from `reason` because the two answer
    # different questions — "why is this not an incident" versus "why can you
    # not attend" — and sharing one field would let a dismissal reason be
    # recorded as a rejection.
    rejection_reason: RejectionReason | None = None

    # One id per logical client action, reused across offline retries
    # (FR-M06-06). Supplying it makes the request idempotent: a replay returns
    # the original result instead of a 409. Optional, because a transition
    # originating in the control room has no offline queue behind it.
    client_action_id: str | None = Field(default=None, max_length=64)

    # Free text. Also carries the **mandatory** reason when reopening a
    # dismissal: FR-M06-13 requires a reason there but, unlike dismissal and
    # rejection, does not bound it — the operator is explaining a judgement
    # reversal, which does not reduce to a fixed list.
    notes: str | None = None


# ── Responses ─────────────────────────────────────────────────────────────────


class IncidentEventOut(BaseModel):
    event_id: uuid.UUID
    incident_id: uuid.UUID
    event_type: str
    # None for system-originated events — routing on creation, timeout
    # escalation. `actor_role` says SYSTEM in that case.
    actor_id: uuid.UUID | None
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

    @field_validator("contributing_sources", mode="before")
    @classmethod
    def _drop_unknown_sources(cls, value: Any) -> Any:
        """Ignore a contributing source this build does not recognise.

        Belt to `events._known_sources`' braces, and not redundant: that stops
        new rows, this one carries the ones already written. The column is JSONB
        and rows outlive deployments, so without this a single historical value
        keeps returning 500 for **every** incident in the estate until somebody
        edits the database by hand.

        Dropping rather than raising matches the ingest rule and FR-M03-18's
        standing: the labels are supplementary, the incident is not.
        """
        if not isinstance(value, list):
            return value
        known = {member.value for member in IncidentSource}
        return [item for item in value if item in known or isinstance(item, IncidentSource)]


class IncidentDetail(IncidentOut):
    events: list[IncidentEventOut] = []


# ── Paginated list ─────────────────────────────────────────────────────────────


class CameraOpenCount(BaseModel):
    """How many incidents in one open status at one camera — the command map's pins."""

    camera_id: uuid.UUID
    status: IncidentStatus
    count: int


class PaginatedIncidents(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[IncidentOut]

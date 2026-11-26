"""Incident and its lifecycle events.

Realigned to the v2.1 ERD by migration `003`, closing **D1–D6, D15, D18, D19**.
"""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
    literal_column,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, enum_values


class CrimeClass(str, enum.Enum):
    """What an incident is about — from three different places.

    The **learned classifier has four classes** (BDR-002/003): Fighting,
    Assault, Robbery, Shooting. The rest are not model outputs and must never
    be treated as such:

    - `INTRUSION` comes from the deterministic zone-and-schedule rule.
    - `UNCLASSIFIED` is what Tier-2 leaves behind when it cannot name a class
      (FR-M03-17). It exists so a failed classification stays an incident
      instead of being silently dropped or mislabelled as a real class.
    - `CAMERA_OFFLINE` is a camera-loss security event (FR-M02-04a) — losing
      sight of a place is a security fact, not a maintenance ticket.

    Read `Incident.source` to tell them apart. The mixed casing is deliberate
    and matches the ERD: the four learned classes and Intrusion carry their
    dataset-facing names, the two system sentinels are upper-case.
    """

    FIGHTING = "Fighting"
    ASSAULT = "Assault"
    ROBBERY = "Robbery"
    SHOOTING = "Shooting"
    INTRUSION = "Intrusion"
    UNCLASSIFIED = "UNCLASSIFIED"
    CAMERA_OFFLINE = "CAMERA_OFFLINE"


class IncidentSource(str, enum.Enum):
    """What raised the incident.

    Without this column nothing can distinguish a rule-raised Intrusion from a
    model detection (BDR-003), and `confidence` is meaningless for three of the
    four values.
    """

    MODEL = "MODEL"
    ZONE_RULE = "ZONE_RULE"
    PANIC = "PANIC"
    SYSTEM = "SYSTEM"


class IncidentPriority(str, enum.Enum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class IncidentStatus(str, enum.Enum):
    DETECTED = "DETECTED"
    PENDING_VERIFICATION = "PENDING_VERIFICATION"
    VERIFIED = "VERIFIED"
    DISPATCHED = "DISPATCHED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    ON_SCENE = "ON_SCENE"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class DismissalReason(str, enum.Enum):
    """Bounded set, per FR-M07-06. Free text is not permitted.

    Not a UI nicety: dismissals feed the active-learning export, and free text
    cannot be grouped, counted or turned into training labels.
    """

    FRIENDS_PLAYFUL = "FRIENDS_PLAYFUL"
    CAMERA_ARTEFACT = "CAMERA_ARTEFACT"
    ANIMAL_VEHICLE = "ANIMAL_VEHICLE"
    LOW_VIDEO_QUALITY = "LOW_VIDEO_QUALITY"
    OTHER = "OTHER"


class RejectionReason(str, enum.Enum):
    """Why a guard declined an assignment (FR-M06-17, FR-M11-05).

    **These values are a proposal, not a transcription.** Both requirements say
    the reason must be "bounded", and no document in the chain enumerates the
    set — so this is the one enum here invented rather than copied, and it wants
    team confirmation before the guard app builds a picker on it.

    It is stored on the `incident_events` row rather than on the incident: the
    ERD has no column for it, and FR-M06-17 asks only that the rejection be
    "recorded in `incident_events`". If analytics later needs to group by
    reason, that is the point to add a column and a migration.
    """

    ALREADY_ENGAGED = "ALREADY_ENGAGED"
    TOO_FAR = "TOO_FAR"
    OFF_DUTY = "OFF_DUTY"
    NEEDS_BACKUP = "NEEDS_BACKUP"
    OTHER = "OTHER"


class GuardOutcome(str, enum.Enum):
    """What the guard actually found.

    The only ground truth the system ever gets from the field, which makes it
    the most valuable column in this table for measuring real precision.
    """

    REAL_INCIDENT = "REAL_INCIDENT"
    NOTHING_FOUND = "NOTHING_FOUND"
    ALREADY_RESOLVED = "ALREADY_RESOLVED"


class Incident(Base):
    __tablename__ = "incidents"

    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    crime_class: Mapped[CrimeClass] = mapped_column(
        Enum(CrimeClass, name="crimeclass", values_callable=enum_values), nullable=False
    )
    # No server default, deliberately: every insert must state where the
    # incident came from rather than inheriting a guess.
    source: Mapped[IncidentSource] = mapped_column(
        Enum(IncidentSource, name="incidentsource", values_callable=enum_values),
        nullable=False,
    )
    # Populated only when several branches fired for one real-world event and
    # were deduplicated into this row (FR-M03-18).
    # `none_as_null=True` for the reason spelled out on
    # `EvidenceRecord.keyframe_urls`: without it a Python `None` is stored as
    # the JSON value `null` and every `IS NOT NULL` filter matches it.
    contributing_sources: Mapped[list | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )

    # Model confidence. Not meaningful when source is ZONE_RULE, PANIC or
    # SYSTEM — those are predicates and facts, not predictions.
    confidence: Mapped[float] = mapped_column(Float, nullable=False)

    # A weapon was detected and not suppressed. Raises this incident's priority
    # by one level and annotates the evidence; it never raises an incident on
    # its own and never sets CRITICAL unaided (BDR-007, FR-M03-11).
    weapon_signal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cameras.camera_id", ondelete="RESTRICT"),
        nullable=False,
    )
    zone_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("zones.zone_id", ondelete="SET NULL"),
        nullable=True,
    )

    #: The ERD's `INCIDENT }|..|| PERSON : "may link"` — M04, migration 015.
    #:
    #: **Set by a deliberate, audited action and by nothing else.** Linking an
    #: incident to an identity is an assertion about a person, so the trail
    #: endpoints are read-only and no automatic path writes this. Today it is
    #: null on every row; FR-M12-03's `trail_summary` reads it and says nothing
    #: about movement until somebody has made the claim.
    #:
    #: `SET NULL` rather than `CASCADE`: FR-M04-09 purges identities after 90
    #: days, and that must not delete the incidents they were linked to.
    person_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("persons.person_id", ondelete="SET NULL"),
        nullable=True,
        # Migration 015 creates `ix_incidents_person_id`; declared here too, or
        # `alembic check` proposes dropping it (found with migration 020).
        index=True,
    )

    detection_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    # First anomalous sample of the escalating run, which is several seconds
    # before detection_time. Evidence windows anchor here, not to the moment
    # this row was written (FR-M03-05a) — a clip centred on row creation can
    # open after the event is over.
    event_onset_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    priority: Mapped[IncidentPriority] = mapped_column(
        Enum(IncidentPriority, name="incidentpriority", values_callable=enum_values),
        nullable=False,
    )
    status: Mapped[IncidentStatus] = mapped_column(
        Enum(IncidentStatus, name="incidentstatus", values_callable=enum_values),
        default=IncidentStatus.DETECTED,
        nullable=False,
    )

    # ── Routing state (BDR-008) ───────────────────────────────────────────────
    # CRITICAL takes a fast path: verified and dispatched without waiting for an
    # operator, with the operator able to recall it (FR-M06-02a/02b).
    auto_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Surfaced from a backlog after a partition or outage. An alert about
    # something that happened an hour ago must not look like a live one
    # (FR-M06-14).
    is_stale: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # No on-duty guard could be assigned (FR-M06-04b). Recorded rather than
    # retried silently, because nobody is coming.
    unassignable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # DISMISSED is not terminal: an incident may be reopened within 24 h
    # (FR-M06-13).
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # **A legal hold on the evidence**: an administrator's decision, with a
    # reason, that nothing of this incident's footage is deleted (neither the
    # unblurred original at 30 days nor the case copies at a year) until the
    # hold is released. Set and cleared only through the audited endpoints in
    # `app/evidence/router.py`.
    evidence_hold_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    evidence_hold_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_hold_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    operator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    guard_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    guard_outcome: Mapped[GuardOutcome | None] = mapped_column(
        Enum(GuardOutcome, name="guardoutcome", values_callable=enum_values), nullable=True
    )
    dismissal_reason: Mapped[DismissalReason | None] = mapped_column(
        Enum(DismissalReason, name="dismissalreason", values_callable=enum_values), nullable=True
    )

    notification_failed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Ties every log line, event and notification for one real-world incident
    # together across processes (NFR-OBS).
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    events: Mapped[list["IncidentEvent"]] = relationship(
        "IncidentEvent", back_populates="incident", order_by="IncidentEvent.ts"
    )

    # SRS_v2 §7.4. The single-column camera_id and status indexes 001 created
    # are prefixes of these composites and were dropped in 003 as redundant.
    __table_args__ = (
        Index("ix_incidents_status_priority", "status", "priority"),
        Index(
            "ix_incidents_camera_detection",
            "camera_id",
            literal_column("detection_time DESC"),
        ),
        Index(
            "ix_incidents_zone_detection",
            "zone_id",
            literal_column("detection_time DESC"),
        ),
    )


class IncidentEvent(Base):
    """Append-only lifecycle trail for one incident."""

    __tablename__ = "incident_events"

    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.incident_id", ondelete="CASCADE"),
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)

    # Nullable, and a real foreign key (D32).
    #
    # NULL means the system did it — routing an incident on creation, or a
    # timeout escalation. Those have no user behind them, and the previous code
    # papered over that with a magic all-zeros UUID that would have violated
    # this constraint the moment the triage consumer started creating incidents
    # without an operator.
    #
    # RESTRICT rather than SET NULL: deleting a user must not be able to erase
    # who did what. Accounts are deactivated, not deleted, so this should never
    # fire — and if it does, the deletion is the thing that is wrong.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="RESTRICT"),
        nullable=True,
    )
    actor_role: Mapped[str] = mapped_column(String(64), nullable=False)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    prev_status: Mapped[str | None] = mapped_column(String(64), nullable=True)
    new_status: Mapped[str] = mapped_column(String(64), nullable=False)

    # One id per logical client action, reused across offline retries
    # (FR-M06-06). The mobile queue has been sending this since before the
    # server stored it; the unique index below is what actually stops a
    # transition whose response was lost from being applied twice on flush.
    client_action_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    correlation_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    incident: Mapped["Incident"] = relationship("Incident", back_populates="events")

    __table_args__ = (
        Index("ix_incident_events_incident_ts", "incident_id", "ts"),
        # Partial, so the many rows with no client_action_id (server-originated
        # transitions) do not collide with each other on NULL.
        Index(
            "uq_incident_events_client_action",
            "incident_id",
            "client_action_id",
            unique=True,
            postgresql_where=text("client_action_id IS NOT NULL"),
        ),
    )

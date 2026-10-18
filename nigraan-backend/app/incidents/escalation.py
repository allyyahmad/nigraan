"""Escalation timers — FR-M06-04, FR-M06-04a, FR-M06-04b.

*"A system whose premise is that humans miss things SHALL NOT rely solely on a
human noticing."* Two deadlines, two different holes:

- **60 s in `PENDING_VERIFICATION`** — nobody has looked at it. Sound the
  operator siren, tell Security Command, record `TIMEOUT_ESCALATED`.
- **90 s in `VERIFIED`** — somebody looked, agreed it is real, and then nobody
  dispatched. BDR-008 is blunt about why this one exists: `SECURITY_COMMAND` is
  *"often off-site"*, and the original design escalated operator inattention
  while leaving dispatcher inattention wide open. At 03:00 an operator could
  verify a real robbery in thirteen seconds and then wait on someone asleep.

**Idempotency comes from the event log, not a column.** A sweep runs every 15
seconds; without a marker it would re-escalate the same incident four times a
minute. The marker is the `TIMEOUT_ESCALATED` row itself — `incident_events` is
append-only and already authoritative about what happened, so asking it "has
this been escalated?" needs no new column, no migration, and no second store
that could disagree with the first.

**These sweeps never move an incident to a state a human could not reach.** The
60-second one changes no status at all — escalation is a notification, not a
transition, and the incident stays `PENDING_VERIFICATION` because it still needs
verifying. The 90-second one moves `VERIFIED → DISPATCHED`, which is an edge the
state machine already permits.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.incidents.duty import DUTY_ROSTER_AVAILABLE, find_nearest_on_duty_guard
from app.incidents.service import _record_event
from app.models.incident import Incident, IncidentEvent, IncidentStatus

log = logging.getLogger(__name__)

TIMEOUT_ESCALATED = "TIMEOUT_ESCALATED"
DISPATCH_TIMEOUT_ESCALATED = "DISPATCH_TIMEOUT_ESCALATED"


def _already_escalated(event_type: str):
    """A correlated EXISTS — "this incident has an event of this type".

    Expressed as a subquery rather than a second round trip so the candidate
    set comes back already filtered; a sweep that fetched every open incident
    and filtered in Python would grow with the backlog rather than with the
    number of things actually due.
    """
    return exists().where(
        and_(
            IncidentEvent.incident_id == Incident.incident_id,
            IncidentEvent.event_type == event_type,
        )
    )


async def find_unattended(db: AsyncSession, now: datetime | None = None) -> list[Incident]:
    """Incidents sitting in `PENDING_VERIFICATION` past the deadline (FR-M06-04)."""
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=settings.ESCALATION_PENDING_SECONDS)

    result = await db.execute(
        select(Incident).where(
            Incident.status == IncidentStatus.PENDING_VERIFICATION,
            Incident.created_at <= cutoff,
            ~_already_escalated(TIMEOUT_ESCALATED),
        )
    )
    return list(result.scalars().all())


async def find_undispatched(db: AsyncSession, now: datetime | None = None) -> list[Incident]:
    """Incidents sitting in `VERIFIED` past the deadline (FR-M06-04a).

    Keyed on `updated_at`, not `created_at`. The clock starts when the incident
    *became* verified — and FR-M06-04a says the same rule applies again after a
    guard declines and returns it to `VERIFIED`, which `created_at` could never
    express.
    """
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(seconds=settings.ESCALATION_VERIFIED_SECONDS)

    result = await db.execute(
        select(Incident).where(
            Incident.status == IncidentStatus.VERIFIED,
            Incident.updated_at <= cutoff,
            ~_already_escalated(DISPATCH_TIMEOUT_ESCALATED),
        )
    )
    return list(result.scalars().all())


# ── The two escalations ───────────────────────────────────────────────────────


async def escalate_unattended(db: AsyncSession, incident: Incident) -> None:
    """FR-M06-04. Nobody has looked at it. Make more noise; change nothing else.

    Status stays `PENDING_VERIFICATION`: the incident still needs a human
    verdict, and moving it would misreport that one had been given.
    """
    await _record_event(
        db,
        incident=incident,
        event_type=TIMEOUT_ESCALATED,
        # No user did this. Attributing an automatic escalation to whoever
        # happened to be on shift misreports who made the decision.
        actor_id=None,
        actor_role="SYSTEM",
        prev_status=IncidentStatus.PENDING_VERIFICATION,
        new_status=IncidentStatus.PENDING_VERIFICATION,
        notes=(
            f"Unattended for more than {settings.ESCALATION_PENDING_SECONDS}s. "
            "Operator siren raised and Security Command notified (FR-M06-04)."
        ),
        correlation_id=incident.correlation_id,
    )
    log.warning(
        "incident %s unattended for >%ss — escalated",
        incident.incident_id,
        settings.ESCALATION_PENDING_SECONDS,
    )


async def escalate_undispatched(db: AsyncSession, incident: Incident) -> uuid.UUID | None:
    """FR-M06-04a / FR-M06-04b. Verified but nobody dispatched.

    Returns the guard assigned, or `None` when there was nobody to assign — in
    which case the incident is flagged `unassignable` rather than retried
    silently, because nobody is coming and the operator needs to know that.
    """
    guard_id = await find_nearest_on_duty_guard(
        db, camera_id=incident.camera_id, zone_id=incident.zone_id
    )

    if guard_id is not None:
        incident.guard_id = guard_id
        incident.unassignable = False
        await _record_event(
            db,
            incident=incident,
            event_type=DISPATCH_TIMEOUT_ESCALATED,
            actor_id=None,
            actor_role="SYSTEM",
            prev_status=IncidentStatus.VERIFIED,
            new_status=IncidentStatus.DISPATCHED,
            notes=(
                f"Undispatched for more than {settings.ESCALATION_VERIFIED_SECONDS}s. "
                f"Auto-assigned to the nearest on-duty guard (FR-M06-04a)."
            ),
            correlation_id=incident.correlation_id,
        )
        incident.status = IncidentStatus.DISPATCHED
        log.warning(
            "incident %s undispatched for >%ss — auto-assigned to guard %s",
            incident.incident_id,
            settings.ESCALATION_VERIFIED_SECONDS,
            guard_id,
        )
        return guard_id

    # FR-M06-04b. Visible, not silent.
    reason = (
        "no guard is currently on duty"
        if DUTY_ROSTER_AVAILABLE
        else "no duty roster exists yet (D33)"
    )
    incident.unassignable = True
    await _record_event(
        db,
        incident=incident,
        event_type=DISPATCH_TIMEOUT_ESCALATED,
        actor_id=None,
        actor_role="SYSTEM",
        # Status is unchanged — it stays VERIFIED, waiting. `UNASSIGNABLE` is a
        # flag on the incident, not a lifecycle state: the state machine in
        # SRS §6 has eight statuses and this is not one of them.
        prev_status=IncidentStatus.VERIFIED,
        new_status=IncidentStatus.VERIFIED,
        notes=(
            f"Undispatched for more than {settings.ESCALATION_VERIFIED_SECONDS}s and "
            f"auto-assignment found nobody: {reason}. Flagged unassignable; ADMIN and "
            "SECURITY_COMMAND notified (FR-M06-04b)."
        ),
        correlation_id=incident.correlation_id,
    )
    log.error(
        "incident %s undispatched for >%ss and UNASSIGNABLE — %s",
        incident.incident_id,
        settings.ESCALATION_VERIFIED_SECONDS,
        reason,
    )
    return None


# ── The sweeps ────────────────────────────────────────────────────────────────


async def sweep_unattended(db: AsyncSession, emitter=None, redis=None) -> list[Incident]:
    """Escalate everything past the 60-second deadline. Returns what it touched."""
    due = await find_unattended(db)
    for incident in due:
        await escalate_unattended(db, incident)
    await db.commit()

    if emitter is not None:
        for incident in due:
            await emitter.incident_escalated(incident)
    return due


async def sweep_undispatched(db: AsyncSession, emitter=None, redis=None) -> list[Incident]:
    """Escalate everything past the 90-second deadline. Returns what it touched.

    **An auto-assigned guard is told, as a dispatched one is.** The sweep moved
    the incident to `DISPATCHED` and told the control room, and for three
    phases nothing told the guard: no notification was queued and their room
    heard no status change, so FR-M06-04a's assignment reached nobody until
    their app happened to refresh (found in F4).
    """
    from app.notifications.service import notify_dispatched

    due = await find_undispatched(db)
    for incident in due:
        await escalate_undispatched(db, incident)
    await db.commit()

    for incident in due:
        if emitter is not None:
            await emitter.incident_escalated(incident)
        if incident.status is IncidentStatus.DISPATCHED:
            if emitter is not None:
                await emitter.incident_status_changed(incident)
            if redis is not None:
                await notify_dispatched(db, redis, incident)
    return due

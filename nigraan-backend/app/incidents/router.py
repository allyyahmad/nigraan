"""
Incident endpoints — /incidents/*
"""

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user, require_role
from app.db.rls import system_scope
from app.db.session import get_db
from app.incidents.service import (
    apply_transition,
    create_incident,
    find_replayed_transition,
    get_incident_with_events,
    get_incidents_paginated,
)
from app.incidents.socketio_emitter import RealtimeEmitter
from app.models.incident import Incident, IncidentPriority, IncidentStatus
from app.models.user import User, UserRole
from app.notifications.service import notify_dispatched, notify_verified
from app.schemas.incident import (
    CameraOpenCount,
    IncidentCreate,
    IncidentDetail,
    IncidentEventOut,
    IncidentOut,
    PaginatedIncidents,
    TransitionRequest,
)
from app.utils.audit import audit_log, client_ip
from app.utils.redis_client import get_redis

# FR-M06-13. A mis-click on a real crime must be recoverable well past the
# 10-second undo, and the reopen record is itself a valuable training label.
REOPEN_WINDOW = timedelta(hours=24)

log = logging.getLogger(__name__)

_realtime: RealtimeEmitter | None = None


def _emitter() -> RealtimeEmitter:
    """Built on first use rather than at import.

    Constructing it eagerly would open a Redis manager in every process that
    merely imports the router — including a test collecting this module with no
    Redis reachable.
    """
    global _realtime
    if _realtime is None:
        _realtime = RealtimeEmitter()
    return _realtime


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
    status: list[IncidentStatus] | None = Query(
        None, description="One or more statuses, repeated: `status=VERIFIED&status=DISPATCHED`."
    ),
    # Typed, not `str` (D32). Both reach typed columns, and as plain strings a
    # malformed value travelled all the way to Postgres and came back as a 500.
    # Declaring the real types makes FastAPI reject bad input with a 422 that
    # names the offending parameter, which is both correct and more useful.
    priority: list[IncidentPriority] | None = Query(
        None,
        description=(
            "One or more priorities, repeated. The operator's queue leaves out LOW, which "
            "D66 logs and never shows."
        ),
    ),
    camera_id: uuid.UUID | None = Query(None),
    notification_failed: bool | None = Query(
        None, description="Only incidents whose notifications all failed (FR-M06-11)."
    ),
    unassignable: bool | None = Query(
        None, description="Only incidents with no on-duty guard to dispatch (FR-M06-04b)."
    ),
    open_only: bool = Query(
        False,
        alias="open",
        description="Leave out resolved and dismissed incidents, for the persistent banners.",
    ),
    q: str | None = Query(
        None,
        max_length=100,
        description="Search every incident by id (from its start), camera name or area, or class (B7).",
    ),
    order: Literal["recent", "priority"] = Query(
        "recent",
        description=(
            "`priority`: the operator's queue order (FR-M07-02), CRITICAL first, "
            "newest first within a priority. `recent`: newest first."
        ),
    ),
):
    total, items = await get_incidents_paginated(
        db,
        page=page,
        page_size=page_size,
        status_filter=status,
        priority_filter=priority,
        camera_id_filter=camera_id,
        notification_failed=notification_failed,
        unassignable=unassignable,
        open_only=open_only,
        order=order,
        search=q,
    )
    return PaginatedIncidents(
        total=total,
        page=page,
        page_size=page_size,
        items=items,
    )


# ── GET /incidents/by-camera ────────────────────────────────────────────────────

_OPEN = (
    IncidentStatus.PENDING_VERIFICATION,
    IncidentStatus.VERIFIED,
    IncidentStatus.DISPATCHED,
    IncidentStatus.ACKNOWLEDGED,
    IncidentStatus.ON_SCENE,
)


@router.get("/by-camera", response_model=list[CameraOpenCount])
async def open_by_camera(
    current_user: Annotated[
        User,
        Depends(require_role(UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> list[CameraOpenCount]:
    """Open incidents per camera and status — the command map's pins (FR-M08-01).

    Counted here, over every open incident, because a page of the queue is not
    the estate: the map once drew pins from the hundred most urgent, where old
    CRITICALs crowded out a HIGH dispatched a minute ago, and its camera showed
    nothing in progress.
    """
    rows = await db.execute(
        select(Incident.camera_id, Incident.status, func.count())
        .where(Incident.status.in_(_OPEN))
        .group_by(Incident.camera_id, Incident.status)
    )
    return [CameraOpenCount(camera_id=c, status=s, count=n) for c, s, n in rows.all()]


# ── GET /incidents/{id} ─────────────────────────────────────────────────────────


@router.get("/{incident_id}", response_model=IncidentDetail)
async def get_incident(
    incident_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    incident = await _get_incident_or_404(incident_id, db)

    # FIELD_GUARD may only access incidents they are assigned to.
    #
    # **Since migration 019 the database gets here first, and the observable
    # status changed from 403 to 404.** RLS hides another guard's row, so
    # `_get_incident_or_404` above finds nothing and raises before this runs.
    # That is a better answer than the one it replaced: a 403 confirms the
    # incident exists, and a guard who can enumerate ids learns which ones are
    # real. 404 is not an existence oracle.
    #
    # **Kept anyway, and not as a formality.** It is the layer that holds if
    # RLS is disabled, if a future query path uses the owner role, or if the
    # actor stamping regresses — and `test_rls.py` mutation-checks exactly
    # those. Two layers is the requirement (FR-M01-02 says the JWT claim *and*
    # Postgres RLS), not a belt on top of braces.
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
    request: Request,
    current_user: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    # Same reasoning as in the transitions handler: read the actor once, as a
    # plain value, rather than off an ORM instance that a later rollback or
    # commit may have expired.
    actor_id = current_user.user_id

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
            "operator_id": actor_id,
        },
    )
    await audit_log(
        db,
        action="INCIDENT_CREATED",
        user_id=actor_id,
        ip_address=client_ip(request),
        details={
            "incident_id": str(incident.incident_id),
            "priority": incident.priority.value,
            "source": incident.source.value,
            # CRITICAL takes the fast path into VERIFIED, so the entry state is
            # worth recording: it is the difference between an incident a human
            # judged and one the system routed past them.
            "entered_at_status": incident.status.value,
            "auto_verified": incident.auto_verified,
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


async def _validate_and_stage(
    incident,
    body: TransitionRequest,
    actor: User,
    db: AsyncSession,
) -> tuple[str, str | None]:
    """Check the request against its target and stage the incident's fields.

    Returns `(event_type, event_notes)`. Raises `HTTPException` on any refusal.

    Separated from the handler so the audit wrapper around it stays legible:
    every refusal raised here is caught in one place and recorded before it
    reaches the caller.
    """
    is_reopen = (
        incident.status is IncidentStatus.DISMISSED
        and body.to is IncidentStatus.PENDING_VERIFICATION
    )
    is_rejection = (
        incident.status is IncidentStatus.DISPATCHED and body.to is IncidentStatus.VERIFIED
    )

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
    if is_rejection and body.rejection_reason is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A bounded rejection_reason is required when declining (FR-M06-17)",
        )

    if is_reopen:
        # FR-M06-13. Mandatory, and not bounded — the operator is explaining a
        # judgement reversal, which does not reduce to a fixed list. The record
        # is itself an active-learning label, so an empty one is worthless.
        if not (body.notes or "").strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="A reason is required when reopening a dismissal (FR-M06-13)",
            )
        # The 24-hour window runs from the dismissal, which is the last thing
        # that touched the row — `updated_at`, not `created_at`. Beyond it the
        # dismissal is final and the answer is 409, because no retry and no
        # other user can change the fact that the window closed.
        dismissed_at = incident.updated_at
        if dismissed_at.tzinfo is None:
            dismissed_at = dismissed_at.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) - dismissed_at > REOPEN_WINDOW:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"The {int(REOPEN_WINDOW.total_seconds() // 3600)}-hour reopen window "
                    f"closed at {(dismissed_at + REOPEN_WINDOW).isoformat()}"
                ),
            )

    # A guard may only act on an incident that is actually theirs. The state
    # machine knows FIELD_GUARD is allowed to make the move; only this knows
    # *which* guard. Rejection is included: a guard cannot decline an
    # assignment that was never made to them.
    if actor.role is UserRole.FIELD_GUARD and incident.guard_id != actor.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A guard may only act on incidents assigned to them",
        )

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

    # Declining an assignment is not a dismissal: the incident is still real,
    # only the assignment failed. Clearing guard_id returns it to the dispatch
    # queue rather than leaving it pinned to someone who cannot attend.
    if is_rejection:
        incident.guard_id = None

    if is_reopen:
        # Marks the incident as recovered, so the queue can show it was
        # dismissed and brought back rather than newly detected. The dismissal
        # reason is cleared: it described a judgement that has been reversed,
        # and leaving it would misreport the incident to the export.
        incident.reopened_at = datetime.now(timezone.utc)
        incident.dismissal_reason = None

    event_type = (
        "INCIDENT_REOPENED"
        if is_reopen
        else "ASSIGNMENT_REJECTED"
        if is_rejection
        else body.to.value
    )
    # FR-M06-17 asks that the rejection be recorded in `incident_events`. There
    # is no column for it on the incident, so the bounded value rides in
    # `notes`; add a column if analytics later needs to group by it.
    event_notes = body.rejection_reason.value if is_rejection else body.notes
    return event_type, event_notes


_evidence_store = None
#: Case copies in flight, held so the event loop does not drop them mid-copy.
_keeping: set[asyncio.Task] = set()


def _keep_evidence_later(incident_id: uuid.UUID, actor_id) -> None:
    """Start keeping a verified incident's evidence, without holding the request.

    **Off the request, like the fan-out beside it.** Copying a clip in object
    storage can take seconds, and the operator's Verify should answer at once.
    The copy uses its own session: the request's closes when the response goes.
    """
    task = asyncio.create_task(
        _keep_evidence(incident_id, actor_id), name=f"keep-evidence-{incident_id}"
    )
    _keeping.add(task)
    task.add_done_callback(_keeping.discard)


def _release_case_later(incident_id: uuid.UUID, actor_id) -> None:
    task = asyncio.create_task(
        _release_case(incident_id, actor_id), name=f"release-case-{incident_id}"
    )
    _keeping.add(task)
    task.add_done_callback(_keeping.discard)


async def _release_case(incident_id: uuid.UUID, actor_id) -> None:
    """A dismissed incident's case copies, back on the ordinary expiry. Audited
    only when there was a case to release."""
    try:
        from app.db.session import SessionLocal
        from app.evidence.preserve import release_case

        async with SessionLocal() as db, system_scope(db):
            released = await release_case(db, incident_id)
            if released:
                await audit_log(
                    db,
                    action="EVIDENCE_CASE_RELEASED",
                    user_id=actor_id,
                    details={
                        "incident_id": str(incident_id),
                        "reason": "dismissed after verification",
                        "records": released,
                    },
                )
            await db.commit()
    except Exception:
        log.exception("incident %s: its case was not released on dismissal", incident_id)


async def _keep_evidence(incident_id: uuid.UUID, actor_id) -> None:
    """A verified incident is a case: keep its evidence beyond the usual expiry.

    Never fails the transition, which is already committed; a miss is logged and
    the evidence stays where it was (the consumer retries for clips still to come).
    """
    global _evidence_store
    try:
        from app.db.session import SessionLocal
        from app.evidence.preserve import keep_for_case
        from app.evidence.storage import ObjectStore

        if _evidence_store is None:
            _evidence_store = ObjectStore()
        # System scope, as the transition's own commit is: the operator's role may
        # read evidence but is not the one that writes it.
        async with SessionLocal() as db, system_scope(db):
            incident = await db.get(Incident, incident_id)
            if incident is None:
                return
            outcome = await keep_for_case(
                db, _evidence_store, await get_redis(), incident, user_id=actor_id
            )
        log.info("incident %s verified: evidence %s", incident_id, outcome)
    except Exception:
        log.exception("incident %s: evidence was not added to the case folder", incident_id)


@router.post("/{incident_id}/transitions", response_model=IncidentOut)
async def transition_incident(
    incident_id: uuid.UUID,
    body: TransitionRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Move an incident to `body.to`.

    Role permission is decided by the state machine per (from, to) pair rather
    than by a decorator, because the same endpoint serves every target and the
    permitted roles differ for each.

    The actor is always `current_user`. Any `actor_id` in the request body is
    ignored — see `TransitionRequest`.

    **Every outcome is audited** — success, replay and refusal alike (D29,
    NFR-SEC-11). The refusals are the entries a security review most wants: "a
    guard tried to dismiss an incident" is worth more than the successes around
    it, and it is exactly the record that disappears when auditing only happens
    on the happy path.
    """
    incident = await _get_incident_or_404(incident_id, db)

    # Captured before anything mutates it: the audit row records what the
    # incident moved *from*, and by the time it is written the field has moved.
    prev_status = incident.status
    ip = client_ip(request)

    # Captured as a plain value, not read from the ORM object later.
    # `db.rollback()` in the refusal path below expires every loaded instance,
    # and touching `current_user.user_id` after that triggers a lazy reload
    # outside the async context — SQLAlchemy raises MissingGreenlet and the
    # refusal becomes a 500, hiding the very 403 it was meant to record.
    actor_id = current_user.user_id

    def detail(**extra) -> dict:
        return {
            "incident_id": str(incident_id),
            "from": prev_status.value,
            "to": body.to.value,
            "client_action_id": body.client_action_id,
            **extra,
        }

    # ── Idempotent replay (FR-M06-06) ─────────────────────────────────────────
    # Checked before validation, not after: a replay of an action that already
    # succeeded must not be rejected for being illegal *now*. The guard sent it
    # when it was legal; the response was lost, not the action.
    if body.client_action_id:
        replayed = await find_replayed_transition(db, incident_id, body.client_action_id)
        if replayed is not None:
            await audit_log(
                db,
                action="INCIDENT_TRANSITION_REPLAYED",
                user_id=actor_id,
                ip_address=ip,
                details=detail(original_event_id=str(replayed.event_id)),
            )
            await db.commit()
            return incident

    try:
        event_type, event_notes = await _validate_and_stage(incident, body, current_user, db)
        await apply_transition(
            db,
            incident,
            body.to,
            current_user,
            event_type=event_type,
            notes=event_notes,
            client_action_id=body.client_action_id,
        )
    except HTTPException as exc:
        # Roll back first: staging may already have set `guard_id` or
        # `reopened_at` before a later check refused, and only the audit row
        # should survive a refusal.
        await db.rollback()
        await audit_log(
            db,
            action="INCIDENT_TRANSITION_DENIED",
            user_id=actor_id,
            ip_address=ip,
            details=detail(status_code=exc.status_code, reason=str(exc.detail)),
        )
        await db.commit()
        raise

    await audit_log(
        db,
        action="INCIDENT_TRANSITION",
        user_id=actor_id,
        ip_address=ip,
        details=detail(event_type=event_type),
    )

    # **Committed and read back as SYSTEM, for the same reason the transition
    # itself is.** A guard declining an assignment nulls their own `guard_id`,
    # so by this line the row they just legitimately acted on is no longer
    # visible to them: `refresh` fails, and the replay path's re-read 404s. The
    # authorisation happened well above this — the handler compared `guard_id`
    # to the caller and answered 403 — and what is left is returning the result
    # of an action the application already permitted.
    async with system_scope(db):
        try:
            await db.commit()
        except IntegrityError:
            # Two identical requests raced past the replay check above and both
            # reached the unique index on (incident_id, client_action_id). One
            # won; this one returns what the winner produced, which is the same
            # answer the caller would have got had it arrived a moment later.
            await db.rollback()
            if body.client_action_id:
                return await _get_incident_or_404(incident_id, db)
            raise

        await db.refresh(incident)

    # **Announce the change — after the commit, never before.**
    #
    # FR-M06-07 and `MODULES_v2.md` §M06 list `incident:status_changed` among
    # the events M06 emits, and `useLiveIncidents` in the operator client
    # listens for it to invalidate its cache. Without this the emitter existed
    # and nothing called it: one operator verifying an incident left every other
    # screen stale until something else happened to trigger a refetch.
    #
    # After the commit for the same reason the triage consumer emits late —
    # announcing a transition that then fails to persist puts a status on the
    # operator's screen that the database does not agree with. And a failed emit
    # must not fail the transition: the change is committed, and a client that
    # missed the event refetches on reconnect.
    try:
        await _emitter().incident_status_changed(incident)
    except Exception:
        log.exception(
            "incident %s transitioned to %s but was not announced",
            incident.incident_id,
            incident.status.value,
        )

    # **Queue the fan-out, after the commit and after the announcement.**
    #
    # FR-M06-09 fans out on `VERIFIED`; FR-M06-12 reaches the assigned guard on
    # `DISPATCHED`. Both only *queue* here — the sending is the worker's job, so
    # an SMS provider taking four seconds cannot hold this request open. And
    # like the emit above, a failure to queue must not fail a transition that is
    # already committed: the drain sweep picks up anything this misses.
    try:
        if incident.status is IncidentStatus.VERIFIED:
            await notify_verified(db, await get_redis(), incident)
        elif incident.status is IncidentStatus.DISPATCHED:
            await notify_dispatched(db, await get_redis(), incident)
    except Exception:
        log.exception("incident %s: notifications were not queued", incident.incident_id)

    # Separately from the fan-out: a notification that failed to queue must not
    # also cost the case its evidence.
    if incident.status is IncidentStatus.VERIFIED:
        _keep_evidence_later(incident.incident_id, actor_id)
    elif incident.status is IncidentStatus.DISMISSED and incident.evidence_hold_at is None:
        # Verified, then found to be nothing: no longer a case, so its copies go
        # back to the ordinary 90 days. A held incident keeps everything.
        _release_case_later(incident.incident_id, actor_id)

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

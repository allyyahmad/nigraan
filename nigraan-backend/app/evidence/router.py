"""Serving evidence, and the audited way past the blur — FR-M05-04/05, 4.5a.

Both requirements were in **no phase table**. Task 4.4 built `ObjectStore` and
the `evidence_records` row; task 4.5 filled in the blurred copy — and nothing
anywhere served either of them, so an operator reviewing an incident had no
route to a clip at all. The storage existed and the door did not.

**Two endpoints, and the difference between them is the privacy story.**

`GET /incidents/{id}/evidence` signs the *blurred* copy and nothing else. If the
record is not blurred there is simply nothing to sign, which is not an error
state to be worked around: it is task 4.4's invariant holding.

`POST /incidents/{id}/evidence/unmask` is the only path to the original. It
requires `SECURITY_COMMAND` or `ADMIN`, requires a reason in words, and
**commits the audit entry before the URL exists**. That ordering is the
requirement and it is also the only ordering that survives a crash: an audit row
for an unmask that failed is a harmless over-record, while a URL handed out
before the audit committed is an unblurred clip with no trace of who asked.

**`ObjectStore.presign` refuses restricted keys unless the caller says
`unmask=True`.** This module is the only place in the system that says it, and
it says it on the line after the commit.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.core.config import settings
from app.db.session import get_db
from app.evidence.preserve import best_record, is_preserved, preserve_case, release_case
from app.evidence.storage import ObjectStore
from app.models.evidence import EvidenceRecord
from app.models.incident import Incident
from app.models.user import User, UserRole
from app.schemas.evidence import EvidenceOut, HoldOut, UnmaskOut, UnmaskRequest
from app.utils.audit import audit_log, client_ip

log = logging.getLogger(__name__)

router = APIRouter(prefix="/incidents", tags=["evidence"])

#: Everyone who reviews an incident may watch the blurred clip. A guard may not:
#: they are dispatched to a place, not shown the footage.
_VIEWERS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)

#: FR-M05-05, and deliberately narrower than `_VIEWERS`.
_UNMASKERS = (UserRole.SECURITY_COMMAND, UserRole.ADMIN)

#: The action string the audit trail is searched on. Fixed by FR-M05-05.
UNMASK_ACTION = "UNMASK_REQUESTED"

#: Who may keep evidence past its retention, or release a case early. Narrower
#: than the unmask: keeping footage of people longer than the policy says is a
#: decision about the estate's records, not about one review.
_KEEPERS = (UserRole.ADMIN,)
HOLD_ACTION = "EVIDENCE_LEGAL_HOLD_PLACED"
HOLD_RELEASE_ACTION = "EVIDENCE_LEGAL_HOLD_RELEASED"
CASE_RELEASE_ACTION = "EVIDENCE_CASE_RELEASED"

#: One store per process; the SDK pools connections. Presigning is a local
#: HMAC, so it needs no network — but `get`/`put` do, hence `to_thread` at the
#: call sites that use them.
_store = ObjectStore()


async def _record_or_404(incident_id: uuid.UUID, db: AsyncSession) -> EvidenceRecord:
    """The evidence row, with the two "missing" cases kept apart.

    An incident that does not exist and an incident whose clip has not been cut
    yet are different answers, and a client polling for the second should not be
    told the first.
    """
    incident = (
        await db.execute(select(Incident.incident_id).where(Incident.incident_id == incident_id))
    ).scalar_one_or_none()
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")

    # An incident has two rows once its clip is cut (the quick stills, then the
    # clip). The newest with something to show wins, so a later empty row cannot
    # hide the stills an operator could have used.
    record = best_record(
        list(
            (
                await db.execute(
                    select(EvidenceRecord).where(EvidenceRecord.incident_id == incident_id)
                )
            )
            .scalars()
            .all()
        )
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            # FR-M05-01b defers the cut by a post-roll, so "not yet" is the
            # normal answer for the first half-minute of an incident's life.
            detail="No evidence for this incident yet",
        )
    return record


def _original_alive(record: EvidenceRecord, *, now: datetime | None = None) -> bool:
    """Whether the unblurred original is still inside its retention window."""
    if record.original_deleted_at is not None:
        return False
    if record.original_clip_url is None and not (record.original_keyframe_urls or []):
        return False
    if record.original_expires_at is None:
        return True
    return record.original_expires_at > (now or datetime.now(timezone.utc))


def _never_had_an_original(record: EvidenceRecord) -> bool:
    """No original was ever produced, as against one that was and is gone.

    **The distinction a reviewer must not be denied.** FR-M05-07 degrades to
    keyframes-only under load, and a buffer that held nothing produces a row
    with no clip at all — both leave a record that, after the retention sweep
    nulls its URLs, looks exactly like one whose footage was destroyed on
    policy. Answering "no longer retained, expired on the 13th" for footage
    that never existed invents a deletion; answering "never existed" for
    footage the system destroyed hides one.

    `original_deleted_at` is set only by the sweep, so its absence alongside
    absent URLs means nothing was ever there.
    """
    return (
        record.original_deleted_at is None
        and record.original_clip_url is None
        and not (record.original_keyframe_urls or [])
    )


@router.get("/{incident_id}/evidence", response_model=EvidenceOut)
async def get_evidence(
    incident_id: uuid.UUID,
    _user: Annotated[User, Depends(require_role(*_VIEWERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> EvidenceOut:
    """The blurred clip and stills, behind pre-signed URLs (FR-M05-04).

    **Nothing is signed unless the record says it was blurred.** Not because
    `presign` would refuse — the public keys are not restricted, so it would
    happily sign them — but because a record that is not blurred has no public
    keys at all. Asserting it here as well makes the guarantee independent of
    that: if a future writer ever puts a public key on an unblurred row, this
    still hands out nothing.
    """
    record = await _record_or_404(incident_id, db)
    incident = await db.get(Incident, incident_id)

    clip_url: str | None = None
    keyframe_urls: list[str] = []
    if record.is_blurred:
        ttl = timedelta(seconds=settings.EVIDENCE_URL_TTL)
        if record.clip_url:
            clip_url = _store.presign(record.clip_url, expires=ttl)
        keyframe_urls = [_store.presign(key, expires=ttl) for key in record.keyframe_urls or []]
    # DEMO ONLY: a scripted incident's evidence is its whole crime video (faces blurred).
    full_video = None
    if settings.DEMO_MODE:
        from app.demo.scripted import scripted_clip

        full_video = await scripted_clip(incident_id)
        if full_video is not None:
            clip_url = _store.presign(
                full_video[0], expires=timedelta(seconds=settings.EVIDENCE_URL_TTL)
            )

    return EvidenceOut(
        evidence_id=record.evidence_id,
        incident_id=record.incident_id,
        clip_url=clip_url,
        keyframe_urls=keyframe_urls,
        is_blurred=record.is_blurred,
        is_partial=record.is_partial,
        # A preview is written without an original; the full clip always has one,
        # and once the sweep has removed it `original_deleted_at` says so.
        clip_is_preview=full_video is None
        and bool(
            record.clip_url
            and record.original_clip_url is None
            and record.original_deleted_at is None
        ),
        event_onset_time=record.event_onset_time,
        uploaded_at=record.uploaded_at,
        original_expires_at=record.original_expires_at,
        original_available=_original_alive(record),
        preserved=is_preserved(record),
        case_expires_at=record.case_expires_at,
        held=incident is not None and incident.evidence_hold_at is not None,
        hold_at=incident.evidence_hold_at if incident else None,
        hold_reason=incident.evidence_hold_reason if incident else None,
    )


async def _incident_or_404(incident_id: uuid.UUID, db: AsyncSession) -> Incident:
    incident = await db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    return incident


def _hold_out(incident: Incident, released: int = 0) -> HoldOut:
    return HoldOut(
        incident_id=incident.incident_id,
        held=incident.evidence_hold_at is not None,
        hold_at=incident.evidence_hold_at,
        hold_reason=incident.evidence_hold_reason,
        released_records=released,
    )


@router.post("/{incident_id}/evidence/hold", response_model=HoldOut)
async def place_hold(
    incident_id: uuid.UUID,
    body: UnmaskRequest,
    request: Request,
    user: Annotated[User, Depends(require_role(*_KEEPERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> HoldOut:
    """Keep everything of this incident's footage until the hold is released.

    The unblurred original is then not deleted at 30 days (FR-M05-04b) and the
    case copies not at a year. **Only with a reason, against a name, in the
    audit log**: keeping faces past the policy is the exception the policy
    exists to make visible. The blurred evidence is copied to the case folder
    at the same time, so the 90-day lifecycle cannot take it either.
    """
    incident = await _incident_or_404(incident_id, db)
    if incident.evidence_hold_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This incident's evidence is already on hold",
        )
    incident.evidence_hold_at = datetime.now(timezone.utc)
    incident.evidence_hold_by = user.user_id
    incident.evidence_hold_reason = body.reason
    await preserve_case(db, _store, incident_id)
    await audit_log(
        db,
        action=HOLD_ACTION,
        user_id=user.user_id,
        ip_address=client_ip(request),
        details={"incident_id": str(incident_id), "reason": body.reason},
    )
    await db.commit()
    log.warning(
        "LEGAL HOLD: %s placed one on incident %s — %r", user.email, incident_id, body.reason
    )
    return _hold_out(incident)


@router.post("/{incident_id}/evidence/hold/release", response_model=HoldOut)
async def release_hold(
    incident_id: uuid.UUID,
    body: UnmaskRequest,
    request: Request,
    user: Annotated[User, Depends(require_role(*_KEEPERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> HoldOut:
    """End a legal hold. Footage past its retention is deleted by the next
    nightly sweep, audited as usual."""
    incident = await _incident_or_404(incident_id, db)
    if incident.evidence_hold_at is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This incident's evidence is not on hold"
        )
    held_since = incident.evidence_hold_at
    incident.evidence_hold_at = None
    incident.evidence_hold_by = None
    incident.evidence_hold_reason = None
    await audit_log(
        db,
        action=HOLD_RELEASE_ACTION,
        user_id=user.user_id,
        ip_address=client_ip(request),
        details={
            "incident_id": str(incident_id),
            "reason": body.reason,
            "held_since": held_since.isoformat(),
        },
    )
    await db.commit()
    return _hold_out(incident)


@router.post("/{incident_id}/evidence/case/release", response_model=HoldOut)
async def release_case_early(
    incident_id: uuid.UUID,
    body: UnmaskRequest,
    request: Request,
    user: Annotated[User, Depends(require_role(*_KEEPERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> HoldOut:
    """Stop keeping a case: its copies go back to the ordinary 90 days from
    upload, or tonight if those have passed. Refused while a hold is on."""
    incident = await _incident_or_404(incident_id, db)
    if incident.evidence_hold_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Release the legal hold before releasing the case",
        )
    released = await release_case(db, incident_id)
    await audit_log(
        db,
        action=CASE_RELEASE_ACTION,
        user_id=user.user_id,
        ip_address=client_ip(request),
        details={"incident_id": str(incident_id), "reason": body.reason, "records": released},
    )
    await db.commit()
    return _hold_out(incident, released)


@router.post("/{incident_id}/evidence/unmask", response_model=UnmaskOut)
async def unmask_evidence(
    incident_id: uuid.UUID,
    body: UnmaskRequest,
    request: Request,
    user: Annotated[User, Depends(require_role(*_UNMASKERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UnmaskOut:
    """The unblurred original, recorded before it is handed over (FR-M05-05).

    Order of operations, and each step is load-bearing:

    1. Role check — `SECURITY_COMMAND` or `ADMIN`, enforced by the dependency.
    2. Reason — enforced by the schema's minimum length, so an empty string
       never reaches the audit log.
    3. **410 if the original is gone**, with the deletion timestamp rather than
       a generic error, so a reviewer learns *when* it expired instead of
       wondering whether they lack permission.
    4. Audit, **committed**.
    5. Only then, the URL.
    """
    record = await _record_or_404(incident_id, db)

    if _never_had_an_original(record):
        # Not 410: nothing was destroyed, so there is no deletion to report.
        # An extraction that degraded to stills, or a buffer that held nothing.
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No unblurred original was produced for this incident",
        )

    if not _original_alive(record):
        # FR-M05-04b removed it. The requirement asks for **the deletion
        # timestamp**, so report when it actually went, falling back to when it
        # was due if the sweep has not caught up yet.
        gone = record.original_deleted_at or record.original_expires_at
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={
                "message": "The unblurred original was deleted under the retention policy",
                "deleted_at": record.original_deleted_at.isoformat()
                if record.original_deleted_at
                else None,
                "expired_at": (
                    record.original_expires_at.isoformat() if record.original_expires_at else None
                ),
                "gone_since": gone.isoformat() if gone else None,
            },
        )

    await audit_log(
        db,
        action=UNMASK_ACTION,
        user_id=user.user_id,
        ip_address=client_ip(request),
        details={
            "incident_id": str(incident_id),
            "evidence_id": str(record.evidence_id),
            "reason": body.reason,
        },
    )
    # **Committed before the URL exists.** `audit_log` only flushes, and a flush
    # that is never committed is a row nobody will ever find — which would make
    # this endpoint hand out unblurred footage with no trace, exactly what
    # FR-M05-05 exists to prevent.
    await db.commit()

    log.warning(
        "UNMASK: %s (%s) revealed the original for incident %s — %r",
        user.email,
        user.role.value,
        incident_id,
        body.reason,
    )

    # `unmask=True` is said here and nowhere else in the system. Presigning is a
    # local HMAC — no network — so it does not need a thread.
    ttl = timedelta(seconds=settings.EVIDENCE_UNMASK_URL_TTL)

    def sign(key: str) -> str:
        return _store.presign(key, expires=ttl, unmask=True)

    return UnmaskOut(
        incident_id=incident_id,
        original_clip_url=sign(record.original_clip_url) if record.original_clip_url else None,
        original_keyframe_urls=[sign(k) for k in record.original_keyframe_urls or []],
        expires_in=settings.EVIDENCE_UNMASK_URL_TTL,
        reason=body.reason,
    )

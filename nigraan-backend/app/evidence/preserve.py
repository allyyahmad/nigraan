"""Keeping a verified incident's evidence — the case folder.

An incident an operator has **verified** is no longer a detection, it is a case: a
guard is on the way, and weeks later somebody may need the footage for a report.
Until now it was kept exactly like every other clip, so the blurred copy expired
after 90 days (the bucket's lifecycle rule on `evidence/`) and the unblurred
original after 30, however serious the incident turned out to be.

**What preserving does, and does not do.**

- The blurred clip and stills are *copied* to `cases/<incident>/…`, a prefix the
  lifecycle rule does not cover, and the row is repointed at the copies. The
  `evidence/` copies are left to expire on their own: nothing here deletes.
- The case copies are kept `EVIDENCE_CASE_RETENTION_DAYS` (a year) from the
  moment they are made, then deleted, and audited, by the nightly sweep
  (`retention.sweep_cases`). An administrator may release a case sooner, and a
  case dismissed after verification is released the same way: back to the
  ordinary 90 days from upload.
- **The unblurred original keeps its 30 days** (FR-M05-04b): being a case does not
  make faces worth keeping longer. Only a legal hold on the incident does, and
  the hold keeps everything, case copies included, until it is released.
- Whether a record is preserved is read from its keys (`cases/…`), so no schema
  change, and nothing to fall out of step.

**Preserving is also triggered from the other side.** An operator verifies within
seconds, long before the full clip exists (the post-roll alone is 20 s). So the
evidence consumer calls `preserve_if_case` after it writes a row, and a clip that
arrives after the verification is kept too.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.evidence import storage
from app.evidence.storage import ObjectStore
from app.models.evidence import EvidenceRecord
from app.models.incident import Incident, IncidentStatus

log = logging.getLogger(__name__)

CASES_PREFIX = "cases"

#: The statuses that mean an operator agreed the incident is real and it has not
#: been dismissed. Reopened and escalated incidents are in these too.
CASE_STATUSES = (
    IncidentStatus.VERIFIED,
    IncidentStatus.DISPATCHED,
    IncidentStatus.ACKNOWLEDGED,
    IncidentStatus.ON_SCENE,
    IncidentStatus.RESOLVED,
)


def case_key(key: str) -> str:
    """`evidence/<incident>/clip.mp4` -> `cases/<incident>/clip.mp4`."""
    head, _, rest = key.partition("/")
    return f"{CASES_PREFIX}/{rest}" if head == storage.PUBLIC_PREFIX and rest else key


def is_preserved(record: EvidenceRecord) -> bool:
    keys = [record.clip_url, *(record.keyframe_urls or [])]
    return any(k and k.startswith(f"{CASES_PREFIX}/") for k in keys)


def has_content(record: EvidenceRecord) -> bool:
    """Something an operator may look at: a blurred clip or blurred stills."""
    return bool(record.is_blurred and (record.clip_url or record.keyframe_urls))


def best_record(records: list[EvidenceRecord]) -> EvidenceRecord | None:
    """Newest record that has something to show, else the newest of all.

    Two requests write two rows per incident (the quick stills, then the clip). The
    newest is usually the best, but not always: a clip request that finds an empty
    buffer writes an empty row, and that must not hide the stills written earlier.
    """
    ordered = sorted(records, key=lambda r: r.uploaded_at, reverse=True)
    # A clip beats stills: the instant preview is a clip, and if the full clip's own
    # row came out stills-only (the system was behind, FR-M05-07) the operator keeps
    # the preview rather than losing the video.
    for record in ordered:
        if has_content(record) and record.clip_url:
            return record
    for record in ordered:
        if has_content(record):
            return record
    return ordered[0] if ordered else None


async def preserve_record(store: ObjectStore, record: EvidenceRecord) -> bool:
    """Copy this record's blurred objects into the case folder. Caller commits.

    Returns whether anything changed. Idempotent: a record already pointing at
    `cases/` is left alone, and a failed copy leaves the row pointing at the
    original keys rather than at objects that are not there.
    """
    if not has_content(record) or is_preserved(record):
        return False

    wanted = [k for k in [record.clip_url, *(record.keyframe_urls or [])] if k]
    copied: dict[str, str] = {}
    for key in wanted:
        target = case_key(key)
        if target == key:
            continue
        try:
            await asyncio.to_thread(store.copy, key, target)
        except Exception:
            log.exception("could not copy %s into the case folder", key)
            return False
        copied[key] = target

    if not copied:
        return False

    record.clip_url = copied.get(record.clip_url, record.clip_url) if record.clip_url else None
    record.keyframe_urls = [copied.get(k, k) for k in (record.keyframe_urls or [])] or None
    record.case_expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.EVIDENCE_CASE_RETENTION_DAYS
    )
    return True


def normal_expiry(record: EvidenceRecord, *, now: datetime | None = None) -> datetime:
    """When a released case's copies go: the ordinary 90 days from upload, or
    tonight's sweep if those have already passed."""
    moment = now or datetime.now(timezone.utc)
    return max(moment, record.uploaded_at + timedelta(days=settings.EVIDENCE_RETENTION_DAYS))


async def release_case(
    db: AsyncSession, incident_id: uuid.UUID, *, now: datetime | None = None
) -> int:
    """Put a case's copies back on the ordinary expiry. Returns rows changed.

    For an administrator's release and for an incident dismissed after it was
    verified. The caller commits and audits; a held incident is the caller's to
    refuse.
    """
    records = (
        (await db.execute(select(EvidenceRecord).where(EvidenceRecord.incident_id == incident_id)))
        .scalars()
        .all()
    )
    changed = 0
    for record in records:
        if record.case_deleted_at is not None or not is_preserved(record):
            continue
        until = normal_expiry(record, now=now)
        if record.case_expires_at is None or record.case_expires_at > until:
            record.case_expires_at = until
            changed += 1
    return changed


async def preserve_case(
    db: AsyncSession, store: ObjectStore, incident_id: uuid.UUID
) -> tuple[bool, bool]:
    """Preserve the best evidence an incident has. Returns `(preserved, had_any_row)`.

    The caller commits. `had_any_row` lets the caller see that nothing has been
    written yet at all, as against a row that holds nothing worth keeping.
    """
    records = list(
        (await db.execute(select(EvidenceRecord).where(EvidenceRecord.incident_id == incident_id)))
        .scalars()
        .all()
    )
    chosen = best_record(records)
    if chosen is None:
        return False, False
    # Every row with content is kept, not just the best: the stills row and the
    # clip row are different objects and either may be the one an operator opens.
    changed = False
    for record in records:
        if await preserve_record(store, record):
            changed = True
    return changed or is_preserved(chosen), True


async def preserve_if_case(db: AsyncSession, store: ObjectStore, record: EvidenceRecord) -> bool:
    """For the evidence consumer: keep a freshly written row if its incident is a
    case, or is under a legal hold (a clip cut after the hold is held too)."""
    row = (
        await db.execute(
            select(Incident.status, Incident.evidence_hold_at).where(
                Incident.incident_id == record.incident_id
            )
        )
    ).one_or_none()
    if row is None:
        return False
    status, held_at = row
    if status not in CASE_STATUSES and held_at is None:
        return False
    return await preserve_record(store, record)


async def keep_for_case(
    db: AsyncSession,
    store: ObjectStore,
    redis,
    incident: Incident,
    *,
    user_id: uuid.UUID | None = None,
) -> str:
    """Run when an operator verifies an incident. Returns what happened, for the log.

    - Evidence exists: copy it into the case folder and audit that.
    - None has been written yet and a request is already in flight (HIGH, MEDIUM,
      CRITICAL are always requested at creation): nothing to do now, the consumer
      keeps it when it arrives.
    - None, and never requested (LOW, which gets no clip by default): ask for one now
      from whatever the camera's buffer still holds. Best effort: the buffer reaches
      back about 75 s, so a LOW verified much later has nothing left to cut.
    """
    from app.evidence.requests import ExtractionRequest, request_extraction
    from app.models.incident import CrimeClass, IncidentPriority
    from app.utils.audit import audit_log

    preserved, had_row = await preserve_case(db, store, incident.incident_id)
    if preserved:
        await audit_log(
            db,
            action="EVIDENCE_PRESERVED",
            user_id=user_id,
            details={"incident_id": str(incident.incident_id)},
        )
        await db.commit()
        return "preserved"

    if had_row:
        return "nothing worth keeping"

    requested_at_creation = incident.priority in (
        IncidentPriority.CRITICAL,
        IncidentPriority.HIGH,
        IncidentPriority.MEDIUM,
    )
    if requested_at_creation or incident.crime_class is CrimeClass.CAMERA_OFFLINE:
        return "waiting for the clip"

    onset = incident.event_onset_time or incident.detection_time
    await request_extraction(
        redis,
        ExtractionRequest(
            incident_id=incident.incident_id,
            camera_id=incident.camera_id,
            onset=onset,
            not_before=datetime.now(timezone.utc),
            onset_is_estimated=incident.event_onset_time is None,
            priority=incident.priority.value,
        ),
    )
    return "requested"

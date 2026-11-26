"""Deleting the unblurred originals, and saying so — FR-M05-04b, task 4.4b.

This requirement was in no phase table. Task 4.4 wrote `original_expires_at` on
every evidence row and **nothing read it**, so the estate accumulated unblurred
footage behind an expiry column that was decoration. The privacy story — *the
original is kept briefly, under audit, and then destroyed* — was two-thirds
implemented, and the missing third is the one that actually protects anybody.

**The object is deleted before the row forgets where it was.** If the row were
cleared first and the delete then failed, the bytes would stay in the bucket
with nothing pointing at them: unreachable through the API, invisible to this
sweep on its next pass, and still there. Deleting first means a failure leaves a
row that will simply be swept again.

**"SHALL be logged" is taken literally.** One audit entry per record, not one
per sweep, because the question an audit answers is *what happened to this
incident's footage* — and a line saying "deleted 143 originals" cannot answer
it. `user_id` is null: the system did this, and inventing an actor would be
worse than admitting none.

**`original_deleted_at` exists so the 410 can tell the truth.** Once the URLs
are nulled, a swept row looks exactly like one whose extraction never produced
an original — FR-M05-07 degrading to keyframes-only does that routinely. The
unmask endpoint owes a reviewer the difference between "deleted on policy, here
is when" and "there never was one".
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.evidence.storage import ObjectStore
from app.models.evidence import EvidenceRecord
from app.models.incident import Incident
from app.utils.audit import audit_log

log = logging.getLogger(__name__)

#: The audit action a deletion is searched on. Distinct from `UNMASK_REQUESTED`
#: — one is somebody looking, the other is the system destroying.
DELETION_ACTION = "EVIDENCE_ORIGINAL_DELETED"
#: The case folder's counterpart: a verified incident's blurred copies, deleted
#: after `EVIDENCE_CASE_RETENTION_DAYS` or once released.
CASE_DELETION_ACTION = "EVIDENCE_CASE_DELETED"


def _not_held():
    """Records whose incident carries no legal hold. A hold stops every deletion."""
    return (
        ~select(Incident.incident_id)
        .where(
            Incident.incident_id == EvidenceRecord.incident_id,
            Incident.evidence_hold_at.is_not(None),
        )
        .exists()
    )


#: How many records one pass handles. The sweep runs daily and a backlog is
#: better drained over several passes than in one transaction that holds locks
#: on the evidence table while it talks to object storage.
SWEEP_BATCH = 200


async def due_originals(
    db: AsyncSession, *, now: datetime | None = None, limit: int = SWEEP_BATCH
) -> list[EvidenceRecord]:
    """Rows whose unblurred original is past its retention and still present.

    `original_deleted_at IS NULL` is what makes this idempotent: a record the
    sweep has already handled is not a candidate again, whatever is left in the
    URL columns.
    """
    moment = now or datetime.now(timezone.utc)
    result = await db.execute(
        select(EvidenceRecord)
        .where(
            EvidenceRecord.original_deleted_at.is_(None),
            EvidenceRecord.original_expires_at.is_not(None),
            EvidenceRecord.original_expires_at <= moment,
            _not_held(),
            # **There must be something to delete.** Not `IS NOT NULL` on the
            # JSONB column: a Python `None` written before migration 008 is
            # stored as the JSON *value* `null`, which satisfies `IS NOT NULL`
            # while reading back as `None`. That matched 10 rows whose
            # extraction produced nothing, and each would have been marked
            # deleted and audited as a destruction that never happened.
            #
            # `jsonb_typeof` is NULL for SQL NULL and `'null'` for JSON null, so
            # requiring `'array'` excludes both, and the length check excludes
            # an empty one.
            or_(
                EvidenceRecord.original_clip_url.is_not(None),
                and_(
                    func.jsonb_typeof(EvidenceRecord.original_keyframe_urls) == "array",
                    func.jsonb_array_length(EvidenceRecord.original_keyframe_urls) > 0,
                ),
            ),
        )
        .order_by(EvidenceRecord.original_expires_at)
        .limit(limit)
    )
    return list(result.scalars().all())


def keys_of(record: EvidenceRecord) -> list[str]:
    """Every restricted object this record points at."""
    keys = [record.original_clip_url] if record.original_clip_url else []
    keys.extend(record.original_keyframe_urls or [])
    return keys


async def purge_record(
    db: AsyncSession,
    store: ObjectStore,
    record: EvidenceRecord,
    *,
    now: datetime | None = None,
) -> int:
    """Delete one record's originals, clear the row, and log it.

    Returns how many objects were removed.

    **A key that is already gone is not a failure** — `remove_object` is
    idempotent, so a half-finished earlier pass completes cleanly rather than
    sticking. A real failure (network, credentials) *does* propagate, and
    deliberately: the caller rolls back, the row keeps its URLs, and the record
    is due again tomorrow. Swallowing it would clear the row while the bytes
    stayed in the bucket with nothing pointing at them.
    """
    moment = now or datetime.now(timezone.utc)
    keys = keys_of(record)
    if not keys:
        # **Belt and braces over the query above.** A record with nothing stored
        # is not a deletion, and marking it would make the unmask endpoint
        # report "deleted under the retention policy" for footage that was never
        # produced. Better to leave it alone entirely: it is excluded by the
        # query, and if it ever reaches here the honest response is to do
        # nothing rather than to invent a destruction.
        log.warning(
            "evidence %s came up for retention with nothing stored; leaving it untouched",
            record.evidence_id,
        )
        return 0

    removed = 0
    for key in keys:
        try:
            store.remove(key)
            removed += 1
        except Exception:
            # Logged, not raised, and the row is *not* cleared — the record
            # stays a candidate and the next pass tries again.
            log.exception("could not delete %s for evidence %s", key, record.evidence_id)
            raise

    record.original_clip_url = None
    record.original_keyframe_urls = None
    record.original_deleted_at = moment

    await audit_log(
        db,
        action=DELETION_ACTION,
        # No user: the retention policy did this, and naming an actor who did
        # not act is worse than recording none.
        user_id=None,
        details={
            "evidence_id": str(record.evidence_id),
            "incident_id": str(record.incident_id),
            "keys": keys,
            "expired_at": record.original_expires_at.isoformat()
            if record.original_expires_at
            else None,
        },
    )
    return removed


async def sweep(
    db: AsyncSession,
    store: ObjectStore,
    *,
    now: datetime | None = None,
    limit: int = SWEEP_BATCH,
) -> tuple[int, int]:
    """One pass. Returns `(records swept, objects deleted)`.

    **Each record is committed on its own.** A single transaction over two
    hundred records would be faster and would also mean that one storage failure
    at record 199 rolls back 198 deletions that already happened in the bucket —
    leaving rows pointing at objects that are gone, which is the one state this
    module must never produce.
    """
    records = await due_originals(db, now=now, limit=limit)
    if not records:
        return 0, 0

    swept = objects = 0
    for record in records:
        try:
            objects += await purge_record(db, store, record, now=now)
            await db.commit()
            swept += 1
        except Exception:
            await db.rollback()
            log.exception("retention sweep failed on evidence %s; it stays due", record.evidence_id)

    log.info("retention: %d original(s) deleted across %d record(s) (FR-M05-04b)", objects, swept)

    if len(records) == limit:
        # **A full batch means there is probably more.** The counterpart to
        # deliberately *not* putting a bucket lifecycle on the restricted prefix
        # (see `ObjectStore.ensure_lifecycle`): nothing else deletes unblurred
        # footage, so a sweep that silently falls behind is unblurred footage
        # accumulating past its retention with no sign of it anywhere. Said at
        # WARNING because one such line a night is a backlog; one ever is a busy
        # day.
        log.warning(
            "retention: the batch of %d was full — more originals are past their retention "
            "than one pass removes",
            limit,
        )

    if swept < len(records):
        log.error(
            "retention: %d of %d record(s) could not be swept and remain due",
            len(records) - swept,
            len(records),
        )

    return swept, objects


# ── the case folder ─────────────────────────────────────────────────────────


async def due_cases(
    db: AsyncSession, *, now: datetime | None = None, limit: int = SWEEP_BATCH
) -> list[EvidenceRecord]:
    """Case records past their date, not yet deleted, on incidents with no hold."""
    moment = now or datetime.now(timezone.utc)
    result = await db.execute(
        select(EvidenceRecord)
        .where(
            EvidenceRecord.case_deleted_at.is_(None),
            EvidenceRecord.case_expires_at.is_not(None),
            EvidenceRecord.case_expires_at <= moment,
            _not_held(),
        )
        .order_by(EvidenceRecord.case_expires_at)
        .limit(limit)
    )
    return list(result.scalars().all())


def case_keys_of(record: EvidenceRecord) -> list[str]:
    """Every object this record holds in the case folder."""
    keys = [record.clip_url] if record.clip_url else []
    keys.extend(record.keyframe_urls or [])
    return [k for k in keys if k.startswith("cases/")]


async def purge_case(
    db: AsyncSession,
    store: ObjectStore,
    record: EvidenceRecord,
    *,
    now: datetime | None = None,
) -> int:
    """Delete one record's case copies, clear the row, and log it.

    The same order as `purge_record`, for the same reason: the objects go first,
    so a failed delete leaves a row that is due again rather than bytes nothing
    points at.
    """
    moment = now or datetime.now(timezone.utc)
    keys = case_keys_of(record)
    for key in keys:
        store.remove(key)
    record.clip_url = None if record.clip_url in keys else record.clip_url
    record.keyframe_urls = [k for k in (record.keyframe_urls or []) if k not in keys] or None
    record.case_deleted_at = moment
    await audit_log(
        db,
        action=CASE_DELETION_ACTION,
        user_id=None,
        details={
            "evidence_id": str(record.evidence_id),
            "incident_id": str(record.incident_id),
            "keys": keys,
            "expired_at": record.case_expires_at.isoformat() if record.case_expires_at else None,
        },
    )
    return len(keys)


async def sweep_cases(
    db: AsyncSession,
    store: ObjectStore,
    *,
    now: datetime | None = None,
    limit: int = SWEEP_BATCH,
) -> tuple[int, int]:
    """One pass over the case folder. Returns `(records swept, objects deleted)`."""
    records = await due_cases(db, now=now, limit=limit)
    swept = objects = 0
    for record in records:
        try:
            objects += await purge_case(db, store, record, now=now)
            await db.commit()
            swept += 1
        except Exception:
            await db.rollback()
            log.exception("case sweep failed on evidence %s; it stays due", record.evidence_id)
    if swept:
        log.info("retention: %d case object(s) deleted across %d record(s)", objects, swept)
    return swept, objects

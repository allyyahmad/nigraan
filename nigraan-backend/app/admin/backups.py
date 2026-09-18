"""`GET /admin/backups` — is the nightly backup actually running? FR-M13-08.

**A backup nobody can see is a backup nobody checks.** The scheduled task logs
its summary and raises on failure, which is correct and is also invisible: on
this deployment the evidence that backups work lives in a Celery result backend
and a container's stdout, and neither is somewhere an administrator looks. The
one number that matters is *how old the newest snapshot is* — "backups are
configured" is not the useful fact, "the last one was 31 hours ago" is.

**Read-only, and the volume is mounted `:ro` behind it.** The nightly task is
the only thing that should ever create or delete a snapshot; a backup an API
request can remove is not a backup. Two independent locks on the same door,
because this one is cheap.

ADMIN only: the snapshot list is a map of what exists to steal.
"""

from __future__ import annotations

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.deps import require_role
from app.backup.service import KEEP_DAILY, KEEP_WEEKLY, age_of_newest, snapshots
from app.core.config import settings
from app.models.user import User, UserRole
from app.schemas.backup import BackupStatusOut

router = APIRouter(prefix="/admin/backups", tags=["admin"])

#: Past this, the newest snapshot is stale enough to act on. A nightly job that
#: has not produced anything in 36 hours has missed a run, not merely started
#: late — 24 would flag every morning before 04:00.
STALE_AFTER_HOURS = 36


@router.get("", response_model=BackupStatusOut)
async def backup_status(
    _admin: Annotated[User, Depends(require_role(UserRole.ADMIN))],
) -> BackupStatusOut:
    """What is on the secondary disk, and whether it is fresh enough to trust.

    **Off the event loop, for the reason `/admin/exports` records.** `snapshots`
    and `age_of_newest` both walk a directory; the linter cannot see that
    through a function call, so this one was blocking the loop silently until
    the export endpoint made the same mistake visibly.
    """
    found, age = await asyncio.to_thread(lambda: (snapshots(), age_of_newest()))
    hours = round(age.total_seconds() / 3600, 1) if age is not None else None

    return BackupStatusOut(
        snapshots=found,
        newest=found[0] if found else None,
        age_hours=hours,
        stale=hours is None or hours > STALE_AFTER_HOURS,
        evidence_included=settings.BACKUP_EVIDENCE,
        keep_daily=KEEP_DAILY,
        keep_weekly=KEEP_WEEKLY,
        root=settings.BACKUP_ROOT,
    )

"""Celery task for the nightly backup — FR-M13-08 and FR-M13-08a, task 6.7.

**Synchronous, unlike every other task in this package.** The others open an
async session because they query; this one shells out to `pg_dump` and copies
files, and wrapping blocking subprocess and filesystem work in `asyncio.run`
would add a loop that never awaits anything. The database is read by `pg_dump`
over its own connection, not by SQLAlchemy — which is the point of using it
rather than serialising the ORM's view of the world.

**04:00 Asia/Karachi, and the half-hour after the retention sweep is not a
coincidence.** `purge-expired-originals` runs at 03:30 and destroys unblurred
originals past FR-M05-04b's window. Backing up first would copy footage that is
about to be lawfully destroyed and then hold it for up to another 28 days on a
disk built to be carried off-site. Running after — with a mirror that propagates
deletions — means the estate and its backup agree about what no longer exists.
"""

from __future__ import annotations

import logging

from app.backup.service import run_backup
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


@celery_app.task(name="nigraan.nightly_backup")
def nightly_backup_task() -> dict[str, object]:
    """FR-M13-08 — dump, export, mirror, prune.

    Returns the summary rather than logging only, so a night that produced a
    0-byte dump is visible in the result backend. **A failed backup must fail
    loudly**: it is the one scheduled job whose breakage is invisible until the
    day it is needed, so an unsuccessful run raises after recording what it did
    manage, and Celery marks the task FAILURE instead of filing a green tick
    over an empty directory.
    """
    result = run_backup()
    summary = result.summary()

    if not result.ok:
        log.error("nightly backup incomplete: %s", summary)
        raise RuntimeError(f"nightly backup failed: {'; '.join(result.errors) or 'empty dump'}")

    log.info("nightly backup complete: %s", summary)
    return summary

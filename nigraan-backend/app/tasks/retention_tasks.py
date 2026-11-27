"""Celery task for the evidence retention sweep — FR-M05-04b, task 4.4b.

**On `beat`, beside the escalation sweeps, for the reason `celery_app` states.**
Deleting evidence is deferred work: it must never run on the path a detection
event travels, and it touches object storage, which is slow and can fail.

**Daily, not every fifteen seconds.** The escalation sweeps chase a sixty-second
deadline; this one chases a thirty-*day* one. Running it hourly would mean
twenty-four scans a day to find, on all but one of them, nothing — and the cost
is not the scan but the noise it puts in the log around the one pass that
matters.

`asyncio.run` per task with a fresh `NullPool` engine, for the same reason the
escalation tasks do it: a Celery child is not a long-lived event loop, and a
pooled connection that outlives its loop is the bug.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.evidence.retention import sweep, sweep_cases
from app.evidence.storage import ObjectStore
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


async def _run() -> tuple[int, int]:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    store = ObjectStore()
    try:
        async with factory() as db:
            swept, objects = await sweep(db, store)
            # The case folder in the same pass: one nightly window for every
            # deletion, before the 04:00 backup mirrors what is left.
            cases, case_objects = await sweep_cases(db, store)
            return swept + cases, objects + case_objects
    finally:
        await engine.dispose()


@celery_app.task(name="nigraan.purge_expired_originals")
def purge_expired_originals_task() -> dict[str, int]:
    """FR-M05-04b — destroy unblurred originals past their retention window.

    Returns the counts rather than logging only, so a failing sweep is visible
    in the Celery result backend and not merely in a container's stdout.
    """
    swept, objects = asyncio.run(_run())
    if swept:
        log.warning("retention: deleted %d unblurred object(s) across %d record(s)", objects, swept)
    return {"records": swept, "objects": objects}

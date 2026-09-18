"""Celery task for the active-learning export — FR-M10-09b, task 5.11.

**03:00, between the retention purge and the backup, and the ordering is the
same argument FR-M13-08's task makes.** `purge-expired-originals` runs at 03:30
and destroys unblurred originals past their window; the export reads only the
blurred public copies, so it is indifferent to that — but the **backup** at
04:00 mirrors whatever is on disk, and an export written after it would wait a
full day to be backed up. Writing first costs nothing and means a training set
is never a day behind the estate that produced it.

**A biased export is a failure, not a skipped run.** `BiasedExportError` is
allowed to propagate: Celery records FAILURE, and the next night tries again.
Swallowing it would turn FR-M10-09's prohibition into a silent no-op — the
export would simply stop being produced, and the first anyone knew would be a
retraining run with no data.
"""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.export.service import BiasedExportError, build_export, total_bytes
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


async def _run() -> dict[str, object]:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with factory() as db:
            result = await build_export(db)
        return {
            "directory": str(result.directory),
            "counts": result.counts,
            "total": result.total,
            "bytes": result.bytes_written,
            "pruned": len(result.pruned),
            "export_bytes_total": total_bytes(),
        }
    finally:
        await engine.dispose()


@celery_app.task(name="nigraan.build_active_learning_export")
def build_active_learning_export_task() -> dict[str, object]:
    """FR-M10-09 — package the three label sources for retraining.

    Returns the counts so a reviewer can see the mix without opening the file.
    **The counts are the interesting part**: an export that is 99% dismissals
    passes the guard and is still a poor training set, and the only way anybody
    notices is by seeing the numbers.
    """
    try:
        summary = _run_sync()
    except BiasedExportError:
        # Logged and re-raised. See the module note: swallowing this turns a
        # prohibition into a silent no-op.
        log.exception("active-learning export refused: it would contain only dismissals")
        raise

    log.info("active-learning export: %s", summary)
    return summary


def _run_sync() -> dict[str, object]:
    return asyncio.run(_run())

"""Celery tasks for the escalation sweeps — plan task 2.9.

**Celery, not the triage consumer.** The consumer's loop is the alert path and
must stay on it; a sweep that took a second under load would delay every
detection behind it. `celery_app`'s own docstring draws that line — Celery
carries deferred work and must never become the path a detection event travels.
A periodic sweep is exactly deferred work.

**`asyncio.run` per task, and a fresh engine with it.** Celery tasks are
synchronous, the data layer is not, and a Celery child process is not a
long-lived event loop. Reusing the module-level `SessionLocal` would hand the
second task connections belonging to the first task's closed loop — the same
`InterfaceError: another operation is in progress` that the triage consumer's
injected session factory exists to avoid. `NullPool` because a pool that
outlives its loop is the bug, not a saving.
"""

from __future__ import annotations

import asyncio
import logging

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.incidents.escalation import sweep_unattended, sweep_undispatched
from app.incidents.socketio_emitter import RealtimeEmitter
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


async def _run(sweep) -> int:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    redis = aioredis.from_url(settings.REDIS_URL)
    try:
        async with factory() as db:
            touched = await sweep(db, emitter=RealtimeEmitter(), redis=redis)
            return len(touched)
    finally:
        await redis.aclose()
        await engine.dispose()


@celery_app.task(name="nigraan.escalate_unattended")
def escalate_unattended_task() -> int:
    """FR-M06-04 — incidents nobody has looked at."""
    count = asyncio.run(_run(sweep_unattended))
    if count:
        log.warning("escalated %d unattended incident(s)", count)
    return count


@celery_app.task(name="nigraan.escalate_undispatched")
def escalate_undispatched_task() -> int:
    """FR-M06-04a / FR-M06-04b — verified incidents nobody dispatched."""
    count = asyncio.run(_run(sweep_undispatched))
    if count:
        log.warning("escalated %d undispatched incident(s)", count)
    return count

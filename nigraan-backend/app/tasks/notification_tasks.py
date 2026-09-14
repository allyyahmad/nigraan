"""Celery tasks for the notification fan-out — FR-M06-09, FR-M06-10.

**The drain runs on Beat every 30 seconds**, which is what makes FR-M06-10's
"replay automatically within 60 seconds of reconnection" true without anything
having to notice the reconnection. A sweep that asks "what is still owed?" needs
no partition detector, no health probe and no edge case for the moment the link
comes back — the backlog simply drains on the next pass. Thirty gives two
chances inside the sixty the requirement allows.

`asyncio.run` per task with a fresh `NullPool` engine, for the same reason the
escalation and retention tasks do it: a Celery child is not a long-lived event
loop, and a pooled connection that outlives its loop is the bug.
"""

from __future__ import annotations

import asyncio
import logging

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.notifications.service import drain
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


async def _run() -> tuple[int, int]:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    redis = aioredis.from_url(settings.REDIS_URL)
    try:
        async with factory() as db:
            return await drain(db, redis)
    finally:
        await redis.aclose()
        await engine.dispose()


@celery_app.task(name="nigraan.drain_notifications")
def drain_notifications_task() -> dict[str, int]:
    """Send everything owed — first attempts and replays alike.

    **One path for both**, deliberately: a replay route only exercised after an
    outage is a replay route nobody has tested, and the first time it runs will
    be the worst possible time to discover it does not work.
    """
    attempted, sent = asyncio.run(_run())
    if attempted:
        log.info("notification drain: %d attempted, %d sent", attempted, sent)
    return {"attempted": attempted, "sent": sent}

"""The partition signal's probe, on Beat's schedule (B12, `app/system/uplink.py`).

One Beat process schedules it, so exactly one probe runs per interval however
many API processes there are. A state change is broadcast to every connected
socket through the same write-only Redis manager the escalation sweeps use.
"""

from __future__ import annotations

import asyncio
import logging

import redis.asyncio as aioredis

from app.core.config import settings
from app.incidents.socketio_emitter import RealtimeEmitter
from app.system import uplink
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)


async def _check() -> uplink.Uplink:
    redis = aioredis.from_url(settings.REDIS_URL)
    emitter = RealtimeEmitter()

    async def announce(state: uplink.Uplink) -> None:
        log.warning("internet link is %s", state.state)
        await emitter.broadcast(uplink.EVENT, state.public())

    try:
        return await uplink.check(redis, announce)
    finally:
        await redis.aclose()


@celery_app.task(name="nigraan.check_uplink")
def check_uplink_task() -> str:
    """FR-M07-11 / NFR-PART-3 — is the internet link up?"""
    return asyncio.run(_check()).state

"""FR-M07-12: tell the consoles a camera's clip is with Tier-2.

Tier-2 takes about two seconds on this CPU (D62). Without a signal the
operator sees a camera the pipeline is already worried about as a quiet,
healthy tile, and then an alert appears out of nowhere. The pipeline holds no
sockets, so it publishes the way the triage consumer does
(`app/incidents/socketio_emitter.py`): write-only, through the Redis channel
the API's Socket.IO server listens on.

**To the consoles, not to everyone.** The same two rooms that receive a HIGH
alert: a guard's phone has no camera wall, and a verification that ends in
nothing must not reach anyone who could act on it.
"""

from __future__ import annotations

import logging
import uuid

import socketio

from app.core.config import settings
from app.incidents.priority import COMMAND_ROOM, OPERATOR_ROOM

log = logging.getLogger(__name__)

EVENT = "camera:verifying"

_manager: socketio.AsyncRedisManager | None = None


def _get_manager() -> socketio.AsyncRedisManager:
    # Built on first use, so importing the runner opens no connection.
    global _manager
    if _manager is None:
        _manager = socketio.AsyncRedisManager(settings.REDIS_URL, write_only=True)
    return _manager


async def announce(camera_id: uuid.UUID, verifying: bool) -> None:
    """Emit `camera:verifying` with `{camera_id, verifying}` to both consoles."""
    body = {"camera_id": str(camera_id), "verifying": verifying}
    manager = _get_manager()
    for room in (OPERATOR_ROOM, COMMAND_ROOM):
        await manager.emit(EVENT, body, room=room, namespace="/")

"""The Socket.IO server — FR-M01-08, FR-M01-14, D12.

**Redis-backed, and that is not an optimisation.** The client manager is
`AsyncRedisManager`, so an emit issued in *any* process reaches every socket
held by *every* process. The Triage consumer runs as its own process by
BDR-004; without the Redis manager its `incident:created` would be delivered to
the zero sockets that process happens to hold, and the alert would never arrive.
The manager is what makes the separate-process decision survivable.

**Room membership is derived, never accumulated.** `socket_auth.rooms_for()`
returns the complete set a socket is entitled to, and both the handshake and
the re-authorisation sweep reconcile against it in both directions. A user
demoted from `SECURITY_COMMAND` leaves that room on the next sweep — which is
FR-M01-14's entire point, and the reason room membership is not simply computed
once at connect and forgotten.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import socketio

from app.auth.socket_auth import (
    HandshakeRejected,
    SocketIdentity,
    authenticate,
    reconcile_rooms,
    rooms_for,
)
from app.core.config import settings
from app.db.session import SessionLocal

log = logging.getLogger(__name__)

# FR-M01-14: "at least every 5 minutes".
REAUTH_INTERVAL_SECONDS = 300

# Session keys. Namespaced so a future feature storing per-socket state cannot
# collide with the identity the authorisation decisions are made from.
_SESSION_IDENTITY = "identity"
_SESSION_TOKEN = "token"  # noqa: S105 — a session dict key, not a credential
_SESSION_ROOMS = "rooms"


sio = socketio.AsyncServer(
    async_mode="asgi",
    # Cross-process delivery. See the module docstring — this is load-bearing.
    client_manager=socketio.AsyncRedisManager(settings.REDIS_URL),
    # The socket handshake is an HTTP request first, so it is subject to CORS.
    # Mirrors the REST allow-list rather than defining a second, laxer one:
    # `cors_allowed_origins="*"` here would quietly undo the restriction the
    # FastAPI middleware applies four lines away in `main.py`.
    cors_allowed_origins=settings.ALLOWED_ORIGINS,
    logger=False,
    engineio_logger=False,
)

# Mounted by `main.py`. `socketio_path=""` because the mount point already
# supplies the `/socket.io` prefix and the inner app therefore sees "/".
socket_asgi_app = socketio.ASGIApp(sio, socketio_path="")


# ── Handshake ─────────────────────────────────────────────────────────────────


@sio.event
async def connect(sid: str, environ: dict[str, Any], auth: Any = None) -> None:
    """Authenticate, then join exactly the rooms the identity is entitled to.

    Raising `ConnectionRefusedError` is python-socketio's contract for refusing
    a handshake; it closes the connection immediately, which is what FR-M01-08
    requires and what the M01 NFR means by "rejected connections closed
    immediately".
    """
    async with SessionLocal() as db:
        try:
            identity = await authenticate(auth, db)
        except HandshakeRejected as rejected:
            # Logged with the reason, refused without it. The client learns that
            # it may not connect, not which part of its credentials was wrong.
            log.info("socket handshake refused (%s)", rejected.reason)
            raise ConnectionRefusedError("authentication failed") from rejected

    rooms = rooms_for(identity)
    for room in rooms:
        await sio.enter_room(sid, room)

    await sio.save_session(
        sid,
        {
            _SESSION_IDENTITY: identity,
            # Retained so the sweep can re-validate without a round trip to the
            # client. It is the same token the client already holds, kept in
            # server memory for at most its own 15-minute lifetime.
            _SESSION_TOKEN: auth.get("token") if isinstance(auth, dict) else None,
            _SESSION_ROOMS: set(rooms),
        },
    )
    log.info("socket %s connected as %s %s", sid, identity.role.value, identity.user_id)


@sio.event
async def disconnect(sid: str) -> None:
    log.info("socket %s disconnected", sid)


# ── FR-M01-14 — periodic re-authorisation ─────────────────────────────────────


async def reauthorise(sid: str) -> bool:
    """Re-validate one socket and reconcile its rooms. False if it was closed.

    Separated from the sweep loop so the behaviour is testable without waiting
    five minutes or running a timer.
    """
    try:
        session = await sio.get_session(sid)
    except KeyError:
        return False  # already gone

    token = session.get(_SESSION_TOKEN)

    async with SessionLocal() as db:
        try:
            identity = await authenticate({"token": token}, db)
        except HandshakeRejected as rejected:
            log.info("socket %s re-authorisation failed (%s); closing", sid, rejected.reason)
            await sio.disconnect(sid)
            return False

    wanted = set(rooms_for(identity))
    held = set(session.get(_SESSION_ROOMS) or ())

    to_leave, to_join = reconcile_rooms(held, wanted)
    for room in to_leave:
        await sio.leave_room(sid, room)
    for room in to_join:
        await sio.enter_room(sid, room)

    if held != wanted:
        log.info("socket %s rooms re-derived: %s -> %s", sid, sorted(held), sorted(wanted))

    session[_SESSION_IDENTITY] = identity
    session[_SESSION_ROOMS] = wanted
    await sio.save_session(sid, session)
    return True


async def _reauth_sweep() -> None:
    """Walk every connected socket every `REAUTH_INTERVAL_SECONDS`."""
    while True:
        await asyncio.sleep(REAUTH_INTERVAL_SECONDS)
        try:
            # Snapshot first: `reauthorise` can disconnect, which mutates the
            # manager's room bookkeeping mid-iteration.
            sids = [sid for sid, _ in list(sio.manager.get_participants("/", None))]
            for sid in sids:
                await reauthorise(sid)
        except asyncio.CancelledError:
            raise
        except Exception:
            # A sweep that dies takes FR-M01-14 with it, silently, for the life
            # of the process. Log and keep the loop alive.
            log.exception("socket re-authorisation sweep failed; continuing")


_sweep_task: asyncio.Task[None] | None = None


def start_reauth_sweep() -> None:
    global _sweep_task
    if _sweep_task is None or _sweep_task.done():
        _sweep_task = asyncio.create_task(_reauth_sweep())


async def stop_reauth_sweep() -> None:
    global _sweep_task
    if _sweep_task is not None:
        _sweep_task.cancel()
        try:
            await _sweep_task
        except asyncio.CancelledError:
            pass
        _sweep_task = None


__all__ = [
    "REAUTH_INTERVAL_SECONDS",
    "SocketIdentity",
    "reauthorise",
    "sio",
    "socket_asgi_app",
    "start_reauth_sweep",
    "stop_reauth_sweep",
]

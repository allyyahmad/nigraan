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
import uuid
from typing import Any

import socketio

from app.auth.socket_auth import (
    HandshakeRejected,
    SocketIdentity,
    authenticate,
    handshake_auth,
    reconcile_rooms,
    rooms_for,
)
from app.core.config import allowed_origins, settings
from app.db.session import SessionLocal
from app.models.user import UserRole
from app.notifications import outbox
from app.pipeline import live_frames
from app.utils.redis_client import get_redis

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
    cors_allowed_origins=allowed_origins(settings),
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
    # The payload for the mobile app, the access cookie for the web console.
    auth = handshake_auth(auth, environ)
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


# ── Delivery — FR-M06-09b ─────────────────────────────────────────────────────


@sio.on("notification:ack")
async def notification_ack(sid: str, body: Any) -> dict[str, Any]:
    """The guard's phone saying a dispatch reached it.

    Emitting to the guard's room is all the server can do by itself, so the
    LAN socket records `SENT`; this is what turns it into `DELIVERED`. The
    recipient is the socket's own identity, never the payload's, so a phone
    can acknowledge only what was sent to it.
    """
    session = await sio.get_session(sid)
    identity = session.get(_SESSION_IDENTITY)
    if identity is None or identity.role is not UserRole.FIELD_GUARD:
        return {"ok": False}
    try:
        incident_id = uuid.UUID(str((body or {}).get("incident_id")))
    except (AttributeError, ValueError):
        return {"ok": False}
    async with SessionLocal() as db:
        row = await outbox.acknowledge(db, incident_id=incident_id, recipient=str(identity.user_id))
    return {"ok": row is not None}


# ── The console grid's frames — FR-M07-01, M07-R1 (`app/pipeline/live_frames.py`)

_LIVE_ROLES = {UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN}
_SESSION_LIVE = "live_rooms"
#: A grid of 4×4 at most.
_LIVE_MAX = 16


@sio.on("live:watch")
async def live_watch(sid: str, camera_ids: Any) -> dict[str, Any]:
    """The cameras this page's grid shows now; renewed every five seconds.

    Joins the socket to each camera's frame room and leaves the ones it no
    longer shows, and marks each camera watched so the pipeline sends its
    frames. Console roles only: a guard's socket gets no video.
    """
    session = await sio.get_session(sid)
    identity = session.get(_SESSION_IDENTITY)
    if identity is None or identity.role not in _LIVE_ROLES:
        return {"ok": False}
    wanted: set[str] = set()
    for raw in camera_ids if isinstance(camera_ids, list) else []:
        try:
            wanted.add(str(uuid.UUID(str(raw))))
        except ValueError:
            continue
        if len(wanted) >= _LIVE_MAX:
            break
    held: set[str] = session.get(_SESSION_LIVE, set())
    for camera_id in held - wanted:
        await sio.leave_room(sid, f"live:{camera_id}")
    for camera_id in wanted - held:
        await sio.enter_room(sid, f"live:{camera_id}")
    session[_SESSION_LIVE] = wanted
    await sio.save_session(sid, session)
    redis = await get_redis()
    pipe = redis.pipeline()
    for camera_id in wanted:
        pipe.set(live_frames.watch_key(camera_id), "1", ex=live_frames.WATCH_TTL_SECONDS)
    await pipe.execute()
    return {"ok": True, "watching": len(wanted)}


async def _live_listener() -> None:
    """Forward each camera's frames to the sockets watching it, on this server.

    `ignore_queue`: every API process runs this listener and forwards to its
    own sockets only, so a frame reaches each page once however many
    processes there are.
    """
    import redis.asyncio as aioredis

    backoff = 1.0
    while True:
        redis = aioredis.from_url(settings.REDIS_URL)
        pubsub = redis.pubsub(ignore_subscribe_messages=True)
        try:
            await pubsub.psubscribe("live:*")
            backoff = 1.0
            async for message in pubsub.listen():
                name = message.get("channel")
                name = name.decode() if isinstance(name, bytes) else str(name)
                camera_id = name.removeprefix("live:")
                await sio.emit(
                    "live:frame",
                    {"camera_id": camera_id, "jpeg": message.get("data")},
                    room=f"live:{camera_id}",
                    ignore_queue=True,
                )
        except asyncio.CancelledError:
            raise
        except Exception as err:
            log.warning("live frame listener lost Redis (%s); retrying in %.0fs", err, backoff)
        finally:
            try:
                await pubsub.aclose()
                await redis.aclose()
            except Exception as close_err:  # noqa: BLE001 — already failing
                log.debug("could not close the live frame pubsub: %s", close_err)
        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30.0)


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


# ── FR-M01-13 — immediate revocation ──────────────────────────────────────────


async def disconnect_user(user_id) -> int:
    """Close every socket this process holds for one user. Returns how many.

    Uses the `user:{id}` room rather than walking all sockets: at eight cameras
    that difference is nothing, but the room also makes the operation the same
    shape for every role, where a scan would have to know that guards are found
    one way and operators another.

    The participant list is snapshotted first — disconnecting mutates the
    manager's room bookkeeping, and iterating it while it changes silently skips
    connections. A revocation that closes three of four sockets is worse than
    one that fails, because it reports success.
    """
    room = f"user:{user_id}"
    sids = [sid for sid, _ in list(sio.manager.get_participants("/", room))]
    for sid in sids:
        await sio.disconnect(sid)
    if sids:
        log.warning("closed %d socket(s) for revoked user %s", len(sids), user_id)
    return len(sids)


async def _revocation_listener() -> None:
    """Disconnect on a revocation published by any process.

    Pub/sub, not a stream: the message is worthless if stale — a process that
    was not running has no sockets to close — so "delivered to whoever is
    listening now" is exactly the right semantics, and the same reasoning
    BDR-004 uses to keep config hot-reload on pub/sub while detections went to a
    stream.
    """
    import redis.asyncio as aioredis

    from app.auth.revocation import REVOKE_CHANNEL

    # Retry rather than die. A listener that exits on the first connection
    # error takes FR-M01-13 with it for the life of the process, silently —
    # revocation would still blacklist tokens and still look successful, while
    # every open socket stayed open. The backoff is capped so a Redis outage
    # does not become a busy loop.
    backoff = 1.0
    while True:
        redis = aioredis.from_url(settings.REDIS_URL)
        pubsub = redis.pubsub(ignore_subscribe_messages=True)
        try:
            # Inside the try: with Redis unreachable this raises, and it used to
            # do so outside any handler — which broke `TestClient(app)` in an
            # environment with no Redis, i.e. CI.
            await pubsub.subscribe(REVOKE_CHANNEL)
            log.info("listening for session revocations on %s", REVOKE_CHANNEL)
            backoff = 1.0
            async for message in pubsub.listen():
                raw = message.get("data")
                user_id = raw.decode() if isinstance(raw, bytes) else raw
                if user_id:
                    await disconnect_user(user_id)
        except asyncio.CancelledError:
            raise
        except Exception as err:
            log.warning("revocation listener lost Redis (%s); retrying in %.0fs", err, backoff)
        finally:
            try:
                await pubsub.aclose()
                await redis.aclose()
            except Exception as close_err:  # noqa: BLE001 — already failing
                log.debug("could not close the revocation pubsub: %s", close_err)

        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30.0)


_sweep_task: asyncio.Task[None] | None = None
_revocation_task: asyncio.Task[None] | None = None
_live_task: asyncio.Task[None] | None = None


def start_reauth_sweep() -> None:
    global _sweep_task, _revocation_task, _live_task
    if _sweep_task is None or _sweep_task.done():
        _sweep_task = asyncio.create_task(_reauth_sweep())
    if _revocation_task is None or _revocation_task.done():
        _revocation_task = asyncio.create_task(_revocation_listener())
    if _live_task is None or _live_task.done():
        _live_task = asyncio.create_task(_live_listener())


async def stop_reauth_sweep() -> None:
    global _sweep_task, _revocation_task, _live_task
    for name in ("_sweep_task", "_revocation_task", "_live_task"):
        task = globals()[name]
        if task is not None:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            globals()[name] = None


__all__ = [
    "REAUTH_INTERVAL_SECONDS",
    "SocketIdentity",
    "disconnect_user",
    "reauthorise",
    "sio",
    "socket_asgi_app",
    "start_reauth_sweep",
    "stop_reauth_sweep",
]

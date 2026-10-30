"""Socket.IO handshake authentication and room assignment — M01, FR-M01-08.

**The real-time channel must not be a way around the REST authorisation model**
(NFR-SEC-5, and M01-R4 names it as a risk). A socket that connects without a
token, or that joins a room its role does not entitle it to, would deliver
incidents to whoever asked — no endpoint required.

So the rules here are the same ones `deps.get_current_user` applies to HTTP:
the token must verify, the subject must resolve to a real user, and that user
must still be active. A deactivated account cannot hold a socket open any more
than it can call an endpoint.

**No `socketio` import in this module, deliberately.** Validation and room
derivation are pure functions of a token and a user row, so they are testable
without a server, an event loop or a client. `app/realtime/server.py` is the
only place that knows about sockets, and it calls into here.

**Rooms** are exactly what `MODULES_v2.md` §M01 specifies:

    role:{ROLE}          every authenticated socket
    user:{user_id}       every authenticated socket — see below
    guard:{user_id}      additionally, for FIELD_GUARD only

`user:{user_id}` carries no events. It exists so FR-M01-13 can find and close a
specific person's connections in five seconds without walking every socket in
the process, and so revocation works the same way for an operator as for a
guard. Nothing emits to it.

The guard room is the load-bearing one. FR-M01-08 requires that a guard receive
incident events **only for incidents assigned to that guard** — so dispatches
are emitted to `guard:{user_id}`, never to `role:FIELD_GUARD`, and one guard's
assignment is therefore unreachable from another guard's socket.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from http.cookies import SimpleCookie
from typing import Any

from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.cookies import ACCESS_COOKIE
from app.auth.service import verify_access_token
from app.models.user import User, UserRole


class HandshakeRejected(Exception):
    """Raised when a socket may not connect.

    The `reason` is for the server log and the audit row. It is deliberately
    **not** returned to the client in detail: "which of my credentials was
    wrong" is a probing oracle, and the client can do nothing with the answer
    except retry differently.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class SocketIdentity:
    """Who is on the other end of a socket, as established at handshake."""

    user_id: uuid.UUID
    role: UserRole

    @property
    def is_guard(self) -> bool:
        return self.role is UserRole.FIELD_GUARD


def handshake_auth(auth: Any, environ: dict[str, Any]) -> Any:
    """The credential a handshake presented, from one of exactly two carriers.

    1. **The auth payload**, `io(url, {auth: {token}})`, as `MODULES_v2.md`
       §M01 specifies. The mobile app's way in.
    2. **The `nigraan_access` cookie**, which the browser attaches to the
       handshake by itself. The web console's way in since F1: its JWT is
       `HttpOnly` (NFR-SEC-4), so script cannot read it to put it in a payload,
       and a cookie the page cannot read is the point.

    The payload wins when both are present. Nothing else is accepted: no
    `Authorization` header and no query parameter, which would land the token
    in access logs and browser history.

    A cookie on a WebSocket opens the door to cross-site WebSocket hijacking,
    and two things close it: `SameSite=Strict` keeps the cookie off any
    handshake a cross-site page starts, and the server's
    `cors_allowed_origins` refuses a handshake from any origin not allowed.
    """
    if isinstance(auth, dict) and auth.get("token"):
        return auth
    cookies = SimpleCookie(environ.get("HTTP_COOKIE", ""))
    morsel = cookies.get(ACCESS_COOKIE)
    return {"token": morsel.value} if morsel is not None else auth


def extract_token(auth: Any) -> str:
    """Pull the JWT out of the handshake auth payload (see `handshake_auth`)."""
    if not isinstance(auth, dict):
        raise HandshakeRejected("no auth payload")

    token = auth.get("token")
    if not isinstance(token, str) or not token.strip():
        raise HandshakeRejected("no token in auth payload")

    # Tolerate a client that sends the whole header value, since "Bearer x" is
    # a near-universal habit and rejecting it produces a confusing silent
    # failure rather than a useful one.
    if token.startswith("Bearer "):
        token = token[len("Bearer ") :]

    return token.strip()


async def authenticate(auth: Any, db: AsyncSession) -> SocketIdentity:
    """Validate a handshake and return who is connecting.

    Raises `HandshakeRejected` for every failure mode. The caller refuses the
    connection; python-socketio closes it immediately, which is what FR-M01-08
    means by "closed on token expiry" — an expired token fails `verify_access_token`
    here, both at first connect and on every reconnect.
    """
    token = extract_token(auth)

    try:
        payload = verify_access_token(token)
    except JWTError as err:
        raise HandshakeRejected("invalid or expired token") from err

    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise HandshakeRejected("token missing subject claim")
    try:
        user_id = uuid.UUID(subject)
    except ValueError as err:
        raise HandshakeRejected("token subject is not a uuid") from err

    # FR-M01-13. The HTTP path checks this in `deps.get_current_user`; the
    # handshake has to check it too, or revocation closes the socket a user
    # holds and lets them open a new one two seconds later with the same token.
    # Imported here rather than at module scope: `revocation` reaches into
    # `app.realtime` to close sockets, and importing it at the top would make
    # this module — deliberately socket-free — pull the server in with it.
    from app.auth.revocation import is_token_revoked
    from app.utils.redis_client import get_redis

    redis = await get_redis()
    if await is_token_revoked(redis, payload):
        raise HandshakeRejected("session has been revoked")

    # FR-M01-16/17, as `deps.py` holds every request to it: the session behind
    # the token must be live, so the re-authorisation sweep (FR-M01-14) closes a
    # socket whose session reached its limit.
    from app.auth import sessions

    sid = payload.get("sid")
    if sid is not None:
        session = await sessions.load(redis, sid)
        if session is None or session.ended():
            raise HandshakeRejected("session ended")

    user = (await db.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
    if user is None:
        raise HandshakeRejected("user not found")
    if not user.is_active:
        raise HandshakeRejected("account is disabled")
    # FR-M01-19, as `deps.get_current_user` refuses it over HTTP: a person who
    # must still change their password gets no live feed either.
    if user.must_change_password:
        raise HandshakeRejected("password change required")

    # The role comes from the **database row**, not from the token's role claim.
    # A token minted before a demotion still carries the old role for up to its
    # 15-minute lifetime; reading the row means a demotion takes effect on the
    # next handshake or the next re-authorisation sweep, whichever comes first,
    # rather than whenever the token happens to expire (FR-M01-14).
    return SocketIdentity(user_id=user.user_id, role=user.role)


def rooms_for(identity: SocketIdentity) -> tuple[str, ...]:
    """The rooms this identity is entitled to, and no others.

    Returned as a tuple because room membership is derived, never accumulated:
    the re-authorisation sweep compares this against what the socket currently
    holds and reconciles both directions. A role change that only ever *added*
    rooms would leave a demoted user in their old one.
    """
    rooms = [f"role:{identity.role.value}", f"user:{identity.user_id}"]
    if identity.is_guard:
        rooms.append(f"guard:{identity.user_id}")
    return tuple(rooms)


def reconcile_rooms(held: set[str], wanted: set[str]) -> tuple[set[str], set[str]]:
    """(rooms to leave, rooms to join) — FR-M01-14.

    Trivial set arithmetic, extracted for one reason: the **leave** half is the
    half that gets forgotten. An implementation that only ever joins passes
    every test about receiving events and still leaves a demoted
    `SECURITY_COMMAND` receiving command-tier traffic until they reconnect,
    which is the precise staleness FR-M01-14 exists to close. Naming it and
    testing it is how it stays.
    """
    return held - wanted, wanted - held

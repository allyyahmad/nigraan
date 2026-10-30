"""Sessions and their limits — FR-M01-16, FR-M01-17 (SRS v2.6); B18, B19.

A **session** is what one password sign-in starts: every access token and every
refresh token it leads to carries its id (`sid`), however many times they
rotate. It lives in Redis as `session:{sid}`, a hash of who it belongs to, when
it began and when the person last touched the page, and it expires on its own
at its twelve-hour limit.

- **The twelve-hour limit** (FR-M01-16): `started_at + SESSION_MAX_HOURS`.
  Refreshing does not move it, so an open page cannot renew itself past a
  shift; before this, rotation renewed a session indefinitely.
- **The idle limit** (FR-M01-17): for a web session of an administrator,
  security command or society manager, `last_active + SESSION_IDLE_MINUTES`.
  Operators are exempt, because an operator watches without touching and a
  console signed out for being quiet stops delivering alerts; the guard app
  has its own app lock (FR-M01-11). `last_active` moves only when the page
  reports that the person did something (`POST /auth/session/activity`), never
  because a request arrived: a dashboard polling on its own is not a person.

**The server enforces both, on every request.** `deps.py` reads the session
behind each access token and refuses one that has ended, so a page that
ignores its own timer still loses access at the limit, within one request.
"""

from __future__ import annotations

import secrets
import time
import uuid
from dataclasses import dataclass

from app.core.config import settings
from app.models.user import UserRole

#: The roles whose web sessions end when idle (FR-M01-17).
DESK_ROLES = frozenset({UserRole.ADMIN, UserRole.SECURITY_COMMAND, UserRole.SOCIETY_MANAGER})

#: What a refusal says, so the page can tell the person which limit it was.
ENDED_LIMIT = "Session reached its time limit"
ENDED_IDLE = "Session ended after inactivity"
ENDED = "Session ended"


def _key(sid: str) -> str:
    return f"session:{sid}"


@dataclass(frozen=True, slots=True)
class Session:
    sid: str
    user_id: uuid.UUID
    started_at: float
    last_active: float
    idle_limited: bool

    @property
    def ends_at(self) -> float:
        return self.started_at + settings.SESSION_MAX_HOURS * 3600

    @property
    def idle_expires_at(self) -> float | None:
        if not self.idle_limited:
            return None
        return self.last_active + settings.SESSION_IDLE_MINUTES * 60

    def ended(self, now: float | None = None) -> str | None:
        """Why the session is over, or None while it is live."""
        now = time.time() if now is None else now
        if now >= self.ends_at:
            return ENDED_LIMIT
        idle = self.idle_expires_at
        if idle is not None and now >= idle:
            return ENDED_IDLE
        return None


async def start(
    redis, user_id: uuid.UUID, role: UserRole, client: str, *, started_at: float | None = None
) -> Session:
    """A new session for a password sign-in (and its second factor).

    `started_at` carries an earlier session's start into its replacement (a
    password change), so the twelve hours still count from the first sign-in.
    """
    now = time.time()
    session = Session(
        sid=secrets.token_urlsafe(16),
        user_id=user_id,
        started_at=now if started_at is None else started_at,
        last_active=now,
        idle_limited=client == "web" and role in DESK_ROLES,
    )
    await redis.hset(
        _key(session.sid),
        mapping={
            "user_id": str(user_id),
            "started_at": repr(session.started_at),
            "last_active": repr(now),
            "idle_limited": "1" if session.idle_limited else "0",
        },
    )
    await redis.expireat(_key(session.sid), int(session.ends_at) + 1)
    return session


def _text(value: bytes | str) -> str:
    return value.decode() if isinstance(value, bytes) else value


async def load(redis, sid: str) -> Session | None:
    raw = await redis.hgetall(_key(sid))
    if not raw:
        return None
    fields = {_text(k): _text(v) for k, v in raw.items()}
    return Session(
        sid=sid,
        user_id=uuid.UUID(fields["user_id"]),
        started_at=float(fields["started_at"]),
        last_active=float(fields["last_active"]),
        idle_limited=fields.get("idle_limited") == "1",
    )


async def touch(redis, session: Session) -> Session:
    """The person did something on the page: the idle clock starts again."""
    now = time.time()
    await redis.hset(_key(session.sid), "last_active", repr(now))
    return Session(
        sid=session.sid,
        user_id=session.user_id,
        started_at=session.started_at,
        last_active=now,
        idle_limited=session.idle_limited,
    )


async def end(redis, sid: str | None) -> None:
    if sid:
        await redis.delete(_key(sid))

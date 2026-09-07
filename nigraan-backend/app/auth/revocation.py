"""Immediate session revocation — FR-M01-13, FR-M01-15, D20.

Before this, "revoked" meant *"will stop working within fifteen minutes, and
the live feed stays open indefinitely."* Deactivating an account flipped
`is_active` and nothing else: the account's access token stayed valid until it
expired, and its Socket.IO connection was never told. A dismissed guard kept
receiving live incident traffic on their phone.

Three mechanisms, because there are three ways in:

1. **Access tokens — a revocation epoch, not a blacklist of tokens.** There is
   no `jti` claim and no record of which tokens exist, so "blacklist all of that
   user's outstanding tokens" cannot be done by enumerating them. Instead
   `revoked:{user_id}` holds a timestamp, and any token whose `iat` predates it
   is refused. One key per revoked user, O(1) to check, and it **expires by
   itself** after the access-token lifetime — by which point every token it
   could refuse has expired anyway. A growing blacklist that nothing prunes is
   the usual alternative and it is a slow leak.

2. **Refresh tokens — deleted outright.** They are opaque and Redis-backed, so
   revocation is a delete. This needs a reverse index (`user_refresh:{user_id}`)
   because the forward mapping is token → user and scanning every key to find
   one user's tokens is O(all sessions) on a hot path.

3. **Sockets — a pub/sub signal, then a disconnect.** The FR-M01-14 sweep would
   eventually notice, but "eventually" is up to five minutes and FR-M01-13 says
   **five seconds**. Publishing on a channel every API process listens to is
   immediate, and it is the same control-plane pattern BDR-004 keeps for config
   hot-reload: a signal that is worthless if stale, so pub/sub's "drop it if
   nobody is listening" is correct here in a way it is not for detections.

**`SESSION_REVOKED` is audited with the count of connections actually closed**
(FR-M01-15), because *"we revoked their access"* should be a verifiable claim
rather than an assurance.
"""

from __future__ import annotations

import logging
import math
import time
import uuid
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.utils.audit import audit_log

log = logging.getLogger(__name__)

# Every API process subscribes; each disconnects whichever of that user's
# sockets it happens to be holding.
REVOKE_CHANNEL = "session:revoked"


def _epoch_key(user_id: uuid.UUID) -> str:
    return f"revoked:{user_id}"


def _refresh_index_key(user_id: uuid.UUID) -> str:
    return f"user_refresh:{user_id}"


# ── Access tokens ─────────────────────────────────────────────────────────────


async def mark_revoked(redis: aioredis.Redis, user_id: uuid.UUID) -> int:
    """Refuse every access token this user already holds. Returns the epoch.

    TTL is the access-token lifetime plus a minute of slack for clock skew
    between the signer and the verifier. Past that, every token predating the
    epoch has expired on its own and the key would only be refusing tokens
    nothing would accept anyway.
    """
    # **`ceil`, not `int`, and this is a security boundary rather than a
    # rounding preference.** JWT `iat` is whole seconds, so a token minted at
    # 10.7 s carries `iat = 10`. Truncating the epoch to 10 as well makes
    # `iat < epoch` false, and that token survives revocation for its full
    # fifteen minutes — which, when the revocation was triggered by an attacker
    # tripping the lockout, may be the attacker's own session.
    #
    # Rounding up revokes everything issued during the current second. The cost
    # is that a legitimate re-login inside the same second is also refused; the
    # client retries and succeeds under a second later. Over-revoking briefly is
    # the safe direction, leaving a live token behind is not.
    epoch = math.ceil(time.time())
    ttl = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60 + 60
    await redis.set(_epoch_key(user_id), epoch, ex=ttl)
    return epoch


async def is_token_revoked(redis: aioredis.Redis, payload: dict[str, Any]) -> bool:
    """True if this token was issued before its subject was revoked.

    A token with **no `iat`** is treated as revoked whenever an epoch exists.
    Trusting an undated token would make the check trivially bypassable by
    anything able to mint one, and every token this system issues carries `iat`.
    """
    subject = payload.get("sub")
    if not subject:
        return False

    raw = await redis.get(_epoch_key(subject))
    if raw is None:
        return False

    epoch = int(raw)
    issued_at = payload.get("iat")
    if issued_at is None:
        return True
    return int(issued_at) < epoch


# ── Refresh tokens ────────────────────────────────────────────────────────────


async def index_refresh_token(redis: aioredis.Redis, user_id: uuid.UUID, token: str) -> None:
    """Record that this refresh token belongs to this user.

    The forward mapping is `refresh:{token}` → user. Revoking a *user* needs the
    other direction, and scanning every refresh key to build it would be O(all
    active sessions) at exactly the moment somebody is being locked out.
    """
    key = _refresh_index_key(user_id)
    await redis.sadd(key, token)
    # Outlive the tokens it indexes, so the set never points at nothing while a
    # token is still live, and never lingers forever after they all expire.
    await redis.expire(key, settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400 + 3600)


async def unindex_refresh_token(redis: aioredis.Redis, user_id: uuid.UUID, token: str) -> None:
    await redis.srem(_refresh_index_key(user_id), token)


async def revoke_refresh_tokens(redis: aioredis.Redis, user_id: uuid.UUID) -> int:
    """Delete every refresh token this user holds. Returns how many."""
    key = _refresh_index_key(user_id)
    tokens = await redis.smembers(key)
    if not tokens:
        return 0

    pipe = redis.pipeline()
    for token in tokens:
        name = token.decode() if isinstance(token, bytes) else token
        pipe.delete(f"refresh:{name}")
    pipe.delete(key)
    await pipe.execute()
    return len(tokens)


# ── The whole operation ───────────────────────────────────────────────────────


async def revoke_sessions(
    db: AsyncSession,
    redis: aioredis.Redis,
    *,
    target_user_id: uuid.UUID,
    reason: str,
    actor_id: uuid.UUID | None = None,
    ip_address: str | None = None,
) -> dict[str, Any]:
    """Revoke everything, tell every process, and audit it (FR-M01-13/15).

    Does **not** commit — the caller owns the transaction, because revocation is
    almost always half of a larger change (deactivating an account, editing a
    role) and the audit row must land or roll back with it. Committing here
    would leave an audit of a revocation that the surrounding change abandoned.
    """
    epoch = await mark_revoked(redis, target_user_id)
    refresh_count = await revoke_refresh_tokens(redis, target_user_id)

    # Local first, so the returned count is real, then broadcast for any other
    # process holding sockets for this user.
    closed = await _disconnect_local_sockets(target_user_id)
    await redis.publish(REVOKE_CHANNEL, str(target_user_id))

    await audit_log(
        db,
        action="SESSION_REVOKED",
        user_id=actor_id,
        ip_address=ip_address,
        details={
            "target_user_id": str(target_user_id),
            "actor_id": str(actor_id) if actor_id else None,
            "reason": reason,
            "connections_closed": closed,
            "refresh_tokens_revoked": refresh_count,
            "revoked_at": epoch,
        },
    )
    log.warning(
        "sessions revoked for %s (%s): %d socket(s), %d refresh token(s)",
        target_user_id,
        reason,
        closed,
        refresh_count,
    )
    return {
        "connections_closed": closed,
        "refresh_tokens_revoked": refresh_count,
        "revoked_at": epoch,
    }


async def _disconnect_local_sockets(user_id: uuid.UUID) -> int:
    """Close this process's sockets for a user. Imported late, deliberately.

    `app.realtime` builds a Socket.IO server at import, and this module is
    imported by the auth router. A module-level import would drag the whole
    real-time stack into every process that merely wants to hash a password.
    """
    from app.realtime.server import disconnect_user

    return await disconnect_user(user_id)

"""
Auth service: password hashing, JWT creation/verification, Redis refresh tokens.
"""

import secrets
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt

from app.auth.keys import private_key_pem, public_key_pem
from app.core.config import settings

# --------------------------------------------------------------------------- #
# Password hashing — bcrypt cost ≥ 12 (NFR-SEC-1)                             #
# --------------------------------------------------------------------------- #
#
# `bcrypt` directly, not through passlib.
#
# passlib 1.7.4 is its last release (2020) and is incompatible with bcrypt 4.1+:
# it reads `bcrypt.__about__`, which no longer exists, and it probes the backend
# at import with a deliberately over-long password to detect a historical wrap
# bug. bcrypt 5.x raises on that instead of truncating, so **every call to
# hash_password raised ValueError** — login, user creation and the seed script
# were all non-functional. Pinning bcrypt below 4.1 would have restored it while
# tying the project to an unmaintained library and an EOL pin; using the pyca
# library directly removes both problems and is a dozen lines.

# bcrypt hashes at most the first 72 bytes of a password and ignores the rest.
_MAX_PASSWORD_BYTES = 72


def hash_password(plain: str) -> str:
    """Return a bcrypt hash of a plain-text password.

    Raises `ValueError` for a password over 72 bytes rather than silently
    hashing only its first 72. Truncating quietly would mean two different
    passwords sharing a hash, and the user would never know which prefix was
    actually protecting the account.
    """
    raw = plain.encode("utf-8")
    if len(raw) > _MAX_PASSWORD_BYTES:
        raise ValueError(
            f"password must be at most {_MAX_PASSWORD_BYTES} bytes; bcrypt ignores the remainder"
        )
    return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Return True if `plain` matches `hashed`.

    Never raises. A malformed or empty stored hash is a failed verification,
    not a 500 — an attacker must not be able to tell a corrupted record from a
    wrong password by the response they get.
    """
    raw = plain.encode("utf-8")
    if len(raw) > _MAX_PASSWORD_BYTES:
        # Nothing was ever hashed from a password this long, so it cannot match.
        return False
    try:
        return bcrypt.checkpw(raw, hashed.encode("utf-8"))
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------- #
# JWT access token                                                              #
# --------------------------------------------------------------------------- #


def create_access_token(
    user_id: uuid.UUID, role: str, *, not_before: int | None = None, sid: str | None = None
) -> str:
    """Create a short-lived RS256 JWT containing sub and role.

    Signed with the private key, which only this service holds (D14, M01-R1).

    `not_before` is a revocation epoch the token must survive: a session issued
    straight after its owner's others were revoked (a password change) would
    otherwise carry an `iat` inside the revoked second and be refused at once,
    since the epoch is rounded up (`revocation.mark_revoked`). Its `iat` becomes
    that epoch, never more than a second ahead.

    `sid` names the session the token belongs to (`app/auth/sessions.py`), so
    every request can be held to that session's limits (FR-M01-16/17).
    """
    issued = datetime.now(timezone.utc)
    if not_before is not None:
        issued = max(issued, datetime.fromtimestamp(not_before, tz=timezone.utc))
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": issued,
        "exp": issued + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    if sid is not None:
        payload["sid"] = sid
    return jwt.encode(payload, private_key_pem(), algorithm=settings.JWT_ALGORITHM)


def verify_access_token(token: str) -> dict:
    """
    Decode and validate an access token.

    Raises jose.JWTError (caught upstream → HTTP 401) on failure.
    Returns the raw payload dict on success.

    `algorithms` is pinned to the single configured algorithm on purpose. Passing
    a list that includes `none`, or letting the token's own header choose, is the
    classic JWT forgery: an attacker re-signs a payload with `alg: none` or with
    HS256 using the *public* key as the HMAC secret, and a permissive verifier
    accepts it.
    """
    payload = jwt.decode(
        token,
        public_key_pem(),
        algorithms=[settings.JWT_ALGORITHM],
    )
    # A half-finished sign-in's token is signed with the same key; it must never
    # pass for an access token (FR-M01-12).
    if payload.get("typ") is not None:
        raise JWTError("not an access token")
    return payload


# --------------------------------------------------------------------------- #
# The half-finished sign-in — FR-M01-12                                        #
# --------------------------------------------------------------------------- #


def create_pending_token(user_id: uuid.UUID, step: str) -> str:
    """Proof that the password was right, for the few minutes until the second
    factor is given. `typ` keeps it from ever passing for an access token."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "typ": "pending",
        "step": step,
        "iat": now,
        "exp": now + timedelta(minutes=settings.SIGN_IN_PENDING_MINUTES),
    }
    return jwt.encode(payload, private_key_pem(), algorithm=settings.JWT_ALGORITHM)


def verify_pending_token(token: str) -> tuple[uuid.UUID, str]:
    """The user and step a pending token names; raises `JWTError` otherwise."""
    payload = jwt.decode(token, public_key_pem(), algorithms=[settings.JWT_ALGORITHM])
    if payload.get("typ") != "pending":
        raise JWTError("not a pending sign-in")
    return uuid.UUID(payload["sub"]), str(payload["step"])


# --------------------------------------------------------------------------- #
# Opaque refresh token (stored in Redis)                                       #
# --------------------------------------------------------------------------- #


def generate_refresh_token() -> str:
    """Return a cryptographically random 64-char hex string."""
    return secrets.token_hex(32)


async def store_refresh_token(
    redis_client, user_id: uuid.UUID, token: str, sid: str | None = None
) -> None:
    """Persist refresh_token → user_id in Redis with 7-day TTL.

    Also records the reverse mapping. Revoking a *user* (FR-M01-13) needs to
    find that user's tokens, and the forward key alone would require scanning
    every refresh key in Redis to do it.

    `sid` is the session the token continues (FR-M01-16): kept beside it, and
    handed on to its successor at each rotation.
    """
    key = f"refresh:{token}"
    ttl_seconds = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86_400
    await redis_client.setex(key, ttl_seconds, str(user_id))
    if sid is not None:
        await redis_client.setex(f"refresh_sid:{token}", ttl_seconds, sid)

    from app.auth.revocation import index_refresh_token

    await index_refresh_token(redis_client, user_id, token)


async def refresh_session_id(redis_client, token: str) -> str | None:
    """The session a refresh token continues; None for one issued before sessions."""
    raw = await redis_client.get(f"refresh_sid:{token}")
    return None if raw is None else (raw.decode() if isinstance(raw, bytes) else raw)


async def validate_refresh_token(redis_client, token: str) -> uuid.UUID | None:
    """
    Look up refresh token in Redis.

    Returns the associated user_id UUID, or None if not found / expired.
    """
    key = f"refresh:{token}"
    value = await redis_client.get(key)
    if value is None:
        return None
    return uuid.UUID(value.decode() if isinstance(value, bytes) else value)


async def revoke_refresh_token(redis_client, token: str) -> None:
    """Delete refresh token from Redis (logout / rotation).

    Clears the reverse index too, so a user's token set does not accumulate
    names of tokens that no longer exist — a rotating client would otherwise
    leave one dead entry behind per refresh, forever.
    """
    user_id = await validate_refresh_token(redis_client, token)
    await redis_client.delete(f"refresh:{token}")
    if user_id is not None:
        from app.auth.revocation import unindex_refresh_token

        await unindex_refresh_token(redis_client, user_id, token)


# --------------------------------------------------------------------------- #
# Rotation — FR-M01-07                                                          #
# --------------------------------------------------------------------------- #
#
# **Until F1 this rotated by revoking and never issuing.** `/auth/refresh`
# deleted the presented token and returned an access token alone, so the client
# kept a refresh token that no longer existed: the second refresh failed and the
# operator was signed out about thirty minutes into an eight-hour shift. A
# rotation hands back a successor; that is what the word means.


@dataclass(frozen=True, slots=True)
class Superseded:
    """A refresh token that was valid once and has already been rotated.

    `successor` is the token it was rotated into, kept so that a client whose
    answer was lost can be given the same successor again inside the grace
    window (B17). None for a record written before it was kept.
    """

    user_id: uuid.UUID
    seconds_ago: float
    successor: str | None = None


def _superseded_key(token: str) -> str:
    return f"refresh_superseded:{token}"


async def claim_refresh_token(redis_client, token: str) -> uuid.UUID | Superseded | None:
    """Take a refresh token out of circulation, atomically.

    `GETDEL`, not a read then a delete: two requests presenting the same token at
    once must not both succeed, or one parent issues two live successors and a
    replay can never be detected. Exactly one caller gets the owner; the other
    finds the token gone and falls through to the superseded record.

    Returns the owner for a live token, a `Superseded` for one already rotated,
    and None for anything else: expired, signed out, or never issued.
    """
    raw = await redis_client.getdel(f"refresh:{token}")
    if raw is not None:
        user_id = uuid.UUID(raw.decode() if isinstance(raw, bytes) else raw)
        from app.auth.revocation import unindex_refresh_token

        await unindex_refresh_token(redis_client, user_id, token)
        return user_id

    seen = await redis_client.get(_superseded_key(token))
    if seen is None:
        return None
    owner, rotated_at, *rest = (seen.decode() if isinstance(seen, bytes) else seen).split("|")
    return Superseded(
        user_id=uuid.UUID(owner),
        seconds_ago=time.time() - float(rotated_at),
        successor=rest[0] if rest and rest[0] else None,
    )


async def rotate_refresh_token(
    redis_client, user_id: uuid.UUID, old_token: str, sid: str | None = None
) -> str:
    """Record `old_token` as superseded and issue its successor.

    The record is FR-M01-07's blacklist entry. It keeps the owner and the moment
    of rotation for as long as the token could otherwise have lived, so a replay
    days later is still recognised as a replay rather than dismissed as garbage.
    It keeps the successor too, for the grace window's resend (B17). That is no
    new exposure: the successor already sits in Redis under its own key, as
    every live refresh token does.
    """
    ttl = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86_400
    new_token = generate_refresh_token()
    await redis_client.setex(
        _superseded_key(old_token), ttl, f"{user_id}|{time.time()}|{new_token}"
    )
    await store_refresh_token(redis_client, user_id, new_token, sid)
    return new_token

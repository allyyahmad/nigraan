"""
Auth service: password hashing, JWT creation/verification, Redis refresh tokens.
"""
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# --------------------------------------------------------------------------- #
# Password hashing — bcrypt cost ≥ 12 (NFR-SEC-1)                             #
# --------------------------------------------------------------------------- #

_pwd_context = CryptContext(
    schemes=["bcrypt"],
    deprecated="auto",
    bcrypt__rounds=settings.BCRYPT_ROUNDS,
)


def hash_password(plain: str) -> str:
    """Return bcrypt hash of plain-text password."""
    return _pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    """Return True if plain matches the bcrypt hash."""
    return _pwd_context.verify(plain, hashed)


# --------------------------------------------------------------------------- #
# JWT access token                                                              #
# --------------------------------------------------------------------------- #

def create_access_token(user_id: uuid.UUID, role: str) -> str:
    """Create a short-lived HS256 JWT containing sub and role."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_access_token(token: str) -> dict:
    """
    Decode and validate an access token.

    Raises jose.JWTError (caught upstream → HTTP 401) on failure.
    Returns the raw payload dict on success.
    """
    return jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
    )


# --------------------------------------------------------------------------- #
# Opaque refresh token (stored in Redis)                                       #
# --------------------------------------------------------------------------- #

def generate_refresh_token() -> str:
    """Return a cryptographically random 64-char hex string."""
    return secrets.token_hex(32)


async def store_refresh_token(redis_client, user_id: uuid.UUID, token: str) -> None:
    """Persist refresh_token → user_id in Redis with 7-day TTL."""
    key = f"refresh:{token}"
    ttl_seconds = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86_400
    await redis_client.setex(key, ttl_seconds, str(user_id))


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
    """Delete refresh token from Redis (logout / rotation)."""
    await redis_client.delete(f"refresh:{token}")

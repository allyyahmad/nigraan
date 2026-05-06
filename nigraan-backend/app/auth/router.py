"""
Auth endpoints — /auth/*
"""
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.auth.service import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    revoke_refresh_token,
    store_refresh_token,
    validate_refresh_token,
    verify_password,
)
from app.core.config import settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    AccessTokenResponse,
    LoginRequest,
    RefreshRequest,
    TokenPair,
    UserOut,
)
from app.utils.audit import audit_log
from app.utils.redis_client import get_redis

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


# --------------------------------------------------------------------------- #
# POST /auth/login                                                             #
# --------------------------------------------------------------------------- #

@router.post("/login", response_model=TokenPair)
async def login(
    body: LoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    ip = _client_ip(request)

    result = await db.execute(select(User).where(User.email == body.email))
    user: User | None = result.scalar_one_or_none()

    # --- account not found: generic error to avoid user enumeration
    if user is None:
        await audit_log(
            db,
            action="LOGIN_FAILED",
            ip_address=ip,
            details={"email": body.email, "reason": "user_not_found"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    # --- account locked
    if user.locked_until and user.locked_until > datetime.now(timezone.utc):
        await audit_log(
            db,
            action="LOGIN_LOCKED",
            user_id=user.user_id,
            ip_address=ip,
            details={"locked_until": user.locked_until.isoformat()},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account locked until {user.locked_until.isoformat()}",
        )

    # --- wrong password
    if not verify_password(body.password, user.password_hash):
        user.failed_attempts += 1

        # Lock if threshold reached
        if user.failed_attempts >= settings.MAX_FAILED_ATTEMPTS:
            user.locked_until = datetime.now(timezone.utc) + timedelta(
                minutes=settings.LOCKOUT_MINUTES
            )

        await audit_log(
            db,
            action="LOGIN_FAILED",
            user_id=user.user_id,
            ip_address=ip,
            details={
                "reason": "bad_password",
                "failed_attempts": user.failed_attempts,
            },
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    # --- inactive account
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    # --- success: reset failure counter, update last_login
    user.failed_attempts = 0
    user.locked_until = None
    user.last_login = datetime.now(timezone.utc)

    access_token = create_access_token(user.user_id, user.role.value)
    refresh_token = generate_refresh_token()
    await store_refresh_token(redis, user.user_id, refresh_token)

    await audit_log(
        db,
        action="LOGIN",
        user_id=user.user_id,
        ip_address=ip,
        details={"email": user.email},
    )
    await db.commit()

    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
    )


# --------------------------------------------------------------------------- #
# POST /auth/refresh                                                           #
# --------------------------------------------------------------------------- #

@router.post("/refresh", response_model=AccessTokenResponse)
async def refresh(
    body: RefreshRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    user_id = await validate_refresh_token(redis, body.refresh_token)
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    result = await db.execute(select(User).where(User.user_id == user_id))
    user: User | None = result.scalar_one_or_none()

    if user is None or not user.is_active:
        await revoke_refresh_token(redis, body.refresh_token)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )

    # Rotate: revoke old, issue new
    await revoke_refresh_token(redis, body.refresh_token)
    new_access = create_access_token(user.user_id, user.role.value)

    return AccessTokenResponse(access_token=new_access)


# --------------------------------------------------------------------------- #
# POST /auth/logout                                                            #
# --------------------------------------------------------------------------- #

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: RefreshRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    await revoke_refresh_token(redis, body.refresh_token)
    ip = _client_ip(request)
    await audit_log(
        db,
        action="LOGOUT",
        user_id=current_user.user_id,
        ip_address=ip,
    )
    await db.commit()


# --------------------------------------------------------------------------- #
# GET /auth/me                                                                 #
# --------------------------------------------------------------------------- #

@router.get("/me", response_model=UserOut)
async def me(
    current_user: Annotated[User, Depends(get_current_user)],
):
    return current_user

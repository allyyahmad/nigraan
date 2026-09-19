"""
Auth endpoints — /auth/*
"""

from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.auth.ratelimit import (
    clear_failed_logins,
    enforce_ip_rate_limit,
    progressive_delay_seconds,
    record_failed_login,
)
from app.auth.revocation import revoke_sessions
from app.auth.service import (
    create_access_token,
    generate_refresh_token,
    revoke_refresh_token,
    store_refresh_token,
    validate_refresh_token,
    verify_password,
)
from app.core.config import settings
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.auth import (
    AccessTokenResponse,
    LoginRequest,
    RefreshRequest,
    TokenPair,
    UserOut,
)
from app.utils.audit import audit_log, client_ip
from app.utils.redis_client import get_redis


async def _rate_limit(request: Request, redis=Depends(get_redis)) -> None:
    """Per-IP budget, applied to **every** `/auth/*` route (FR-M01-04).

    A router-level dependency rather than a call inside each handler: the
    requirement covers all of `/auth/*`, and a new endpoint added later would
    otherwise be unprotected until somebody remembered. Dependencies run before
    the handler body, so this still fires before any per-account consideration —
    which is the ordering the requirement is really about.
    """
    await enforce_ip_rate_limit(redis, client_ip(request))


router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(_rate_limit)])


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
    ip = client_ip(request)

    # The per-IP budget has already been charged by the router-level
    # `_rate_limit` dependency, before this handler was entered and before the
    # account below is looked up. That ordering is FR-M01-04's actual
    # requirement: counting failures per account and locking it is not a
    # brute-force defence, it hands the attacker a way to disable the control
    # room (M01-R3).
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
        # The count lives in Redis so the ten-minute window can actually expire;
        # the column is kept in step because the ERD declares it.
        attempts = await record_failed_login(redis, user.user_id)
        user.failed_attempts = attempts

        if user.role is UserRole.OPERATOR:
            # Progressive delay, never a lock. An operator who cannot sign in is
            # indistinguishable from an attack on the night shift (M01-R3), so
            # the one role that must stay reachable is the one that is never
            # locked out.
            delay = progressive_delay_seconds(attempts)
            penalty = "delay" if delay else "none"
            if delay:
                user.locked_until = datetime.now(timezone.utc) + timedelta(seconds=delay)
        else:
            delay = 0
            penalty = "none"
            if attempts >= settings.MAX_FAILED_ATTEMPTS:
                user.locked_until = datetime.now(timezone.utc) + timedelta(
                    minutes=settings.LOCKOUT_MINUTES
                )
                penalty = "lockout"
                # FR-M01-13 lists "locked" alongside deactivated and deleted.
                # A lock that leaves the account's existing token working for
                # another fifteen minutes, and its live feed open indefinitely,
                # is not a lock — and if the lock was triggered by an attacker
                # guessing passwords, the session it leaves open may be theirs.
                await revoke_sessions(
                    db,
                    redis,
                    target_user_id=user.user_id,
                    reason="account_locked_after_failed_attempts",
                    ip_address=ip,
                )

        await audit_log(
            db,
            action="LOGIN_FAILED",
            user_id=user.user_id,
            ip_address=ip,
            details={
                "reason": "bad_password",
                "failed_attempts": attempts,
                "role": user.role.value,
                "penalty": penalty,
                "delay_seconds": delay,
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
    await clear_failed_logins(redis, user.user_id)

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
    request: Request,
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

    # **FR-M01-03 counts a refresh as an event worth recording**, and it was
    # the one of the four that was missing: login, logout and revocation all
    # wrote a row and this did not. A refresh is how a session outlives its
    # 15-minute token, so a stolen refresh token shows up here as a chain of
    # refreshes from an address the user never used — invisible if nothing is
    # written. Recorded as **O-24**, found by walking M01 requirement by
    # requirement in the 2026-09-16 audit.
    await audit_log(
        db,
        action="TOKEN_REFRESHED",
        user_id=user.user_id,
        ip_address=client_ip(request),
    )
    await db.commit()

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
    ip = client_ip(request)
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

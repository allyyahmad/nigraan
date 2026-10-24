"""
Auth endpoints — /auth/*

Two clients, two credential carriers (NFR-SEC-4):

- **The web console** uses `/auth/session`: sign-in, refresh and sign-out set
  and clear `HttpOnly` cookies (`app/auth/cookies.py`), and the body carries
  the user, the CSRF token and the access expiry, never a token.
- **The mobile app** uses `/auth/login`, `/auth/refresh` and `/auth/logout`:
  bearer tokens in the body, kept on the phone in `expo-secure-store`.

Both share one credential check and one rotation, below, so a defence added to
either reaches both.

**Sessions** (FR-M01-16/17, `app/auth/sessions.py`): each password sign-in
starts one, and every token it leads to carries its id. A refresh past the
session's twelve hours, or past a desk role's fifteen idle minutes, is refused.

**The second factor** (FR-M01-12): administrators and security command give an
authenticator code after their password. On the web the password answers with
the step to take (`SecondFactorStep`) and a short-lived `nigraan_pending`
cookie; `/auth/session/code` or the two enrolment routes finish the sign-in.
The bearer client sends the code with the password (`totp_code`).
"""

import asyncio
import functools
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import sessions, totp
from app.auth.cookies import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    REFRESH_COOKIE,
    REFRESH_COOKIE_PATH,
    access_expiry,
    clear_session_cookies,
    csrf_ok,
    new_csrf_token,
    set_csrf_cookie,
    set_session_cookies,
)
from app.auth.deps import get_current_user_allowing_password_change
from app.auth.password_policy import password_problem
from app.auth.ratelimit import (
    clear_failed_logins,
    enforce_ip_rate_limit,
    progressive_delay_seconds,
    record_failed_login,
)
from app.auth.revocation import revoke_sessions
from app.auth.service import (
    Superseded,
    claim_refresh_token,
    create_access_token,
    create_pending_token,
    generate_refresh_token,
    hash_password,
    refresh_session_id,
    revoke_refresh_token,
    rotate_refresh_token,
    store_refresh_token,
    validate_refresh_token,
    verify_access_token,
    verify_password,
    verify_pending_token,
)
from app.core.config import settings
from app.core.crypto import decrypt_url, encrypt_url
from app.db.session import get_db
from app.models.user import User, UserRole
from app.schemas.auth import (
    EnrolmentDone,
    EnrolmentStart,
    LoginRequest,
    PasswordChange,
    RefreshRequest,
    SecondFactorCode,
    SecondFactorStep,
    SessionActivity,
    SessionOut,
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


def _unauthorised(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=detail)


@functools.cache
def _stand_in_hash() -> str:
    """A bcrypt hash at the configured cost that no typed password will match.

    Checked against when no account has the email, so that refusal costs what a
    wrong password costs (O-29). Made once, on the first unknown email.
    """
    return hash_password(secrets.token_urlsafe(32))


# --------------------------------------------------------------------------- #
# The shared credential check                                                  #
# --------------------------------------------------------------------------- #


async def _check_credentials(body: LoginRequest, ip: str, db: AsyncSession, redis) -> User:
    """Email and password to a user, or the refusal; every failure is audited.

    The per-IP budget has already been charged by the router-level
    `_rate_limit` dependency, before this runs and before the account below is
    looked up. That ordering is FR-M01-04's actual requirement: counting
    failures per account and locking it is not a brute-force defence, it hands
    the attacker a way to disable the control room (M01-R3).
    """
    # Stored in lower case since accounts are created on screen (B2), so an
    # address typed with capitals is still the same account.
    result = await db.execute(select(User).where(User.email == body.email.lower()))
    user: User | None = result.scalar_one_or_none()

    # --- account not found: the same refusal as a wrong password, at the same
    # cost. It used to return at once, so the message hid which emails have
    # accounts and the response time told anyone who measured it (O-29).
    if user is None:
        await asyncio.to_thread(lambda: verify_password(body.password, _stand_in_hash()))
        await audit_log(
            db,
            action="LOGIN_FAILED",
            ip_address=ip,
            details={"email": body.email, "reason": "user_not_found"},
        )
        await db.commit()
        raise _unauthorised("Invalid credentials")

    # --- locked: by repeated wrong passwords, or by an administrator (B2).
    # Refused with the wrong-password answer, at its cost, and without checking
    # the password. A distinct "locked" answer told anyone who typed an email
    # that it has an account (unknown emails never lock), and answering it at
    # once told the same to anyone timing it. Checking the password during a
    # lock would be worse: "locked" for a right guess and "incorrect" for a
    # wrong one keeps guessing open through the very lock meant to end it. The
    # person locked out is told the rule on the sign-in page instead, and the
    # administrator sees the lock on the account (O-29, FR-M01-04).
    timed_lock = bool(user.locked_until and user.locked_until > datetime.now(timezone.utc))
    if timed_lock or user.locked_by_admin_at is not None:
        await asyncio.to_thread(lambda: verify_password(body.password, _stand_in_hash()))
        await audit_log(
            db,
            action="LOGIN_LOCKED",
            user_id=user.user_id,
            ip_address=ip,
            details=(
                {"locked_until": user.locked_until.isoformat()}
                if timed_lock and user.locked_until
                else {"locked_by": "administrator"}
            ),
        )
        await db.commit()
        raise _unauthorised("Invalid credentials")

    # --- wrong password
    # In a worker thread: bcrypt at cost 12 holds the thread for a quarter of a
    # second at best and over a second on a loaded box, and on the event loop
    # that stalled every request and every console's live alerts for as long.
    if not await asyncio.to_thread(verify_password, body.password, user.password_hash):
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
        raise _unauthorised("Invalid credentials")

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
    return user


async def _issue(
    user: User, ip: str, client: str, db: AsyncSession, redis
) -> tuple[str, str, sessions.Session]:
    """A new session, and its first access and refresh token, for a user who
    just proved who they are (FR-M01-16)."""
    session = await sessions.start(redis, user.user_id, user.role, client)
    access_token = create_access_token(user.user_id, user.role.value, sid=session.sid)
    refresh_token = generate_refresh_token()
    await store_refresh_token(redis, user.user_id, refresh_token, session.sid)
    await audit_log(
        db,
        action="LOGIN",
        user_id=user.user_id,
        ip_address=ip,
        details={"email": user.email, "client": client},
    )
    await db.commit()
    return access_token, refresh_token, session


# --------------------------------------------------------------------------- #
# The second factor — FR-M01-12                                                #
# --------------------------------------------------------------------------- #

#: The roles that must give an authenticator code. Others MAY enrol.
SECOND_FACTOR_ROLES = frozenset({UserRole.ADMIN, UserRole.SECURITY_COMMAND})
PENDING_COOKIE = "nigraan_pending"


def _needs_second_factor(user: User) -> bool:
    return user.role in SECOND_FACTOR_ROLES or user.totp_enabled


def _fail_key(user_id: object) -> str:
    return f"totp_fail:{user_id}"


#: A code that matched nothing. The clock is named because it is the usual
#: cause: a phone set by hand drifts out of the 30-second window.
WRONG_CODE = (
    "That code didn't work. Use the newest code, and check your phone's time is set automatically."
)
#: Sent with the last few refusals before codes pause, for the page to say how
#: many tries are left. Only near the end: earlier it would be noise. The
#: password is already proven at this step, so the count tells an attacker
#: nothing they could not count themselves.
TRIES_LEFT_HEADER = "X-Code-Tries-Left"
TRIES_LEFT_SHOWN_FROM = 2


async def _check_code(user: User, code: str, ip: str, db: AsyncSession, redis) -> int | None:
    """Accept a current authenticator code or an unused recovery code.

    Returns how many recovery codes remain when one was used, else None.
    Refuses a wrong code, a code used before (RFC 6238 §5.2), and every code
    once an account has given `TOTP_MAX_FAILURES` wrong ones inside the window:
    a six-digit code is guessable in a million tries, and the per-address
    budget alone would allow thousands a day from a changing address.
    """
    failures = int(await redis.get(_fail_key(user.user_id)) or 0)
    if failures >= settings.TOTP_MAX_FAILURES:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Too many wrong codes. Wait {settings.TOTP_FAILURE_WINDOW_MINUTES} minutes, "
                "or ask an administrator to reset the authenticator."
            ),
        )

    left: int | None = None
    accepted = False
    reason = "wrong_code"
    if totp.looks_like_recovery_code(code):
        hashed = totp.recovery_hash(code)
        remaining = [h for h in user.totp_recovery_hashes if h != hashed]
        if len(remaining) < len(user.totp_recovery_hashes):
            user.totp_recovery_hashes = remaining
            left = len(remaining)
            accepted = True
            await audit_log(
                db,
                action="TOTP_RECOVERY_CODE_USED",
                user_id=user.user_id,
                ip_address=ip,
                details={"left": left},
            )
    elif user.totp_secret_encrypted:
        counter = totp.match(decrypt_url(user.totp_secret_encrypted), code)
        if counter is not None:
            if await totp.spend(redis, user.user_id, counter):
                accepted = True
            else:
                reason = "code_reused"

    if accepted:
        await redis.delete(_fail_key(user.user_id))
        return left

    # A reused code is refused but not counted: it is a code the person really
    # had, given twice, not a guess, and counting it would let a second tab
    # signing in at the same moment use up the account's attempts.
    headers: dict[str, str] = {}
    if reason == "wrong_code":
        window = settings.TOTP_FAILURE_WINDOW_MINUTES * 60
        pipe = redis.pipeline()
        pipe.incr(_fail_key(user.user_id))
        pipe.expire(_fail_key(user.user_id), window, nx=True)
        failures_now, _ = await pipe.execute()
        tries_left = max(settings.TOTP_MAX_FAILURES - int(failures_now), 0)
        if tries_left <= TRIES_LEFT_SHOWN_FROM:
            headers[TRIES_LEFT_HEADER] = str(tries_left)
    await audit_log(
        db, action="TOTP_FAILED", user_id=user.user_id, ip_address=ip, details={"reason": reason}
    )
    await db.commit()
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=(
            "That code was already used. Wait for the next one."
            if reason == "code_reused"
            else WRONG_CODE
        ),
        headers=headers or None,
    )


def _set_pending(response: Response, user: User, step: str) -> None:
    response.set_cookie(
        PENDING_COOKIE,
        create_pending_token(user.user_id, step),
        max_age=settings.SIGN_IN_PENDING_MINUTES * 60,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.COOKIE_SECURE,
    )


def _clear_pending(response: Response) -> None:
    response.delete_cookie(
        PENDING_COOKIE,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        samesite="strict",
        secure=settings.COOKIE_SECURE,
    )


async def _pending_user(request: Request, step: str, db: AsyncSession) -> User:
    """Who is halfway through signing in, at this step; 401 if nobody is."""
    token = request.cookies.get(PENDING_COOKIE)
    try:
        user_id, at = verify_pending_token(token) if token else (None, None)
    except JWTError:
        user_id, at = None, None
    if user_id is None or at != step:
        raise _unauthorised("Sign in again")
    user = (await db.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
    # The account may have been locked or deactivated in the minutes between.
    if user is None or not user.is_active or user.locked_by_admin_at is not None:
        raise _unauthorised("Sign in again")
    return user


# --------------------------------------------------------------------------- #
# The shared rotation — FR-M01-07                                              #
# --------------------------------------------------------------------------- #


async def _rotate(
    token: str | None, ip: str, client: str, db: AsyncSession, redis
) -> tuple[User, str, str, sessions.Session]:
    """Spend a refresh token on a new access token and its own successor.

    **A replayed token is an alarm, not just a refusal** (OAuth 2.0 Security
    BCP §4.14.2). Rotation means a legitimate client never presents the same
    refresh token twice, so a token that comes back after it was rotated is in
    two hands, and nothing tells which hand is the owner's. Every session for
    that user is revoked; the owner signs in again, the thief does not.

    The exception is a token back within `REFRESH_REUSE_GRACE_SECONDS`: two
    tabs refreshing in the same second, or a client whose answer never arrived
    (a reload or a dropped connection mid-refresh, B17). If its successor is
    still unspent, the same successor is sent again with a fresh access token;
    otherwise it is refused, and nothing is revoked either way. A thief inside
    those twenty seconds gets the successor too, but the two holders then race
    to spend it, and the loser's later attempt is a replay like any other.

    **A session past its limit is not renewed** (FR-M01-16/17): the token is
    spent and refused, and the person signs in again.
    """
    claimed = await claim_refresh_token(redis, token) if token else None

    if isinstance(claimed, Superseded):
        if claimed.seconds_ago <= settings.REFRESH_REUSE_GRACE_SECONDS:
            resent = await _resend_successor(claimed, ip, client, db, redis)
            if resent is not None:
                return resent
        else:
            await revoke_sessions(
                db,
                redis,
                target_user_id=claimed.user_id,
                reason="refresh_token_reuse",
                ip_address=ip,
            )
            await audit_log(
                db,
                action="REFRESH_TOKEN_REUSE",
                user_id=claimed.user_id,
                ip_address=ip,
                details={"seconds_after_rotation": round(claimed.seconds_ago), "client": client},
            )
            await db.commit()
        raise _unauthorised("Refresh token already used")

    if claimed is None:
        raise _unauthorised("Invalid or expired refresh token")

    user = (await db.execute(select(User).where(User.user_id == claimed))).scalar_one_or_none()
    if user is None or not user.is_active:
        # The token was already taken out of circulation by the claim.
        raise _unauthorised("User not found or inactive")

    sid = await refresh_session_id(redis, token) if token else None
    if sid is None:
        # Issued before sessions existed: its session begins now.
        session = await sessions.start(redis, user.user_id, user.role, client)
    else:
        loaded = await sessions.load(redis, sid)
        ended = sessions.ENDED if loaded is None else loaded.ended()
        if ended or loaded is None:
            await audit_log(
                db,
                action="SESSION_ENDED",
                user_id=user.user_id,
                ip_address=ip,
                details={"reason": ended, "client": client},
            )
            await db.commit()
            raise _unauthorised(ended or sessions.ENDED)
        session = loaded

    new_refresh = await rotate_refresh_token(redis, user.user_id, token, session.sid)
    new_access = create_access_token(user.user_id, user.role.value, sid=session.sid)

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
        ip_address=ip,
        details={"client": client},
    )
    await db.commit()
    return user, new_access, new_refresh, session


async def _resend_successor(
    claimed: Superseded, ip: str, client: str, db: AsyncSession, redis
) -> tuple[User, str, str, sessions.Session] | None:
    """The successor a token was rotated into, sent again while it is unspent.

    B17: a page reloaded, or a connection dropped, while a refresh was in
    flight. The server had rotated the token and the browser never stored the
    successor, so it presented the old one again and was signed out. Inside the
    grace window, the same answer again is the answer it lost.
    """
    if claimed.successor is None:
        return None
    if await validate_refresh_token(redis, claimed.successor) != claimed.user_id:
        return None  # already spent, or revoked: the old token is just refused
    user = (
        await db.execute(select(User).where(User.user_id == claimed.user_id))
    ).scalar_one_or_none()
    if user is None or not user.is_active:
        return None
    sid = await refresh_session_id(redis, claimed.successor)
    session = await sessions.load(redis, sid) if sid else None
    if session is None or session.ended():
        return None
    await audit_log(
        db,
        action="TOKEN_REFRESHED",
        user_id=user.user_id,
        ip_address=ip,
        details={"client": client, "resent_within_grace": True},
    )
    await db.commit()
    access = create_access_token(user.user_id, user.role.value, sid=session.sid)
    return user, access, claimed.successor, session


# --------------------------------------------------------------------------- #
# Bearer clients: POST /auth/login, /auth/refresh, /auth/logout                #
# --------------------------------------------------------------------------- #


@router.post("/login", response_model=TokenPair)
async def login(
    body: LoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    ip = client_ip(request)
    user = await _check_credentials(body, ip, db, redis)
    if _needs_second_factor(user):
        if not user.totp_enabled:
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Set up the authenticator by signing in on the web console first.",
            )
        if not body.totp_code:
            await db.commit()
            raise _unauthorised("Second factor required")
        await _check_code(user, body.totp_code, ip, db, redis)
    access_token, refresh_token, _ = await _issue(user, ip, "bearer", db, redis)
    return TokenPair(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    body: RefreshRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    _, access_token, refresh_token, _ = await _rotate(
        body.refresh_token, client_ip(request), "bearer", db, redis
    )
    return TokenPair(access_token=access_token, refresh_token=refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    body: RefreshRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user_allowing_password_change)],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    await sessions.end(redis, await refresh_session_id(redis, body.refresh_token))
    await revoke_refresh_token(redis, body.refresh_token)
    await audit_log(
        db,
        action="LOGOUT",
        user_id=current_user.user_id,
        ip_address=client_ip(request),
        details={"client": "bearer"},
    )
    await db.commit()


# --------------------------------------------------------------------------- #
# The web session: /auth/session                                               #
# --------------------------------------------------------------------------- #


def _when(timestamp: float | None) -> datetime | None:
    return None if timestamp is None else datetime.fromtimestamp(timestamp, tz=timezone.utc)


def _session(
    user: User,
    csrf_token: str,
    expires_at: datetime,
    session: sessions.Session | None = None,
    recovery_codes_left: int | None = None,
) -> SessionOut:
    return SessionOut(
        user=UserOut.model_validate(user),
        csrf_token=csrf_token,
        access_expires_at=expires_at,
        session_ends_at=_when(session.ends_at) if session else None,
        idle_expires_at=_when(session.idle_expires_at) if session else None,
        idle_minutes=settings.SESSION_IDLE_MINUTES if session and session.idle_limited else None,
        recovery_codes_left=recovery_codes_left,
    )


async def _begin_web_session(
    user: User,
    request: Request,
    response: Response,
    db: AsyncSession,
    redis,
    recovery_codes_left: int | None = None,
) -> SessionOut:
    """Set the cookies of a new web session, once the person has proved who
    they are. A refresh cookie left over from an earlier session on this
    browser is revoked first, so signing in as somebody else on a shared
    control-room PC does not leave the previous person's session alive."""
    ip = client_ip(request)
    previous = request.cookies.get(REFRESH_COOKIE)
    if previous:
        await sessions.end(redis, await refresh_session_id(redis, previous))
        await revoke_refresh_token(redis, previous)
    access_token, refresh_token, session = await _issue(user, ip, "web", db, redis)
    csrf_token = new_csrf_token()
    set_session_cookies(
        response, access_token=access_token, refresh_token=refresh_token, csrf_token=csrf_token
    )
    _clear_pending(response)
    return _session(user, csrf_token, access_expiry(), session, recovery_codes_left)


@router.post("/session", response_model=SessionOut | SecondFactorStep)
async def sign_in(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    """Sign in to the web console; the tokens go into `HttpOnly` cookies.

    For an account with a second factor (FR-M01-12) the right password answers
    with the step still to take instead, and the session begins when it is.
    """
    ip = client_ip(request)
    user = await _check_credentials(body, ip, db, redis)
    if _needs_second_factor(user):
        step = "code" if user.totp_enabled else "enrol"
        _set_pending(response, user, step)
        await audit_log(
            db,
            action="SIGN_IN_SECOND_FACTOR",
            user_id=user.user_id,
            ip_address=ip,
            details={"step": step},
        )
        await db.commit()
        return SecondFactorStep(step=step, full_name=user.full_name)
    return await _begin_web_session(user, request, response, db, redis)


@router.post("/session/code", response_model=SessionOut)
async def sign_in_code(
    body: SecondFactorCode,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    """The second factor (FR-M01-12): an authenticator code or a recovery code."""
    user = await _pending_user(request, "code", db)
    left = await _check_code(user, body.code, client_ip(request), db, redis)
    return await _begin_web_session(user, request, response, db, redis, left)


@router.post("/session/enrol", response_model=EnrolmentStart)
async def enrol_start(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    """A new authenticator secret for an account that has none (FR-M01-12).

    Held in Redis, not on the account, until a code from it confirms the phone
    really has it: an enrolment abandoned halfway must not lock the person out.
    """
    user = await _pending_user(request, "enrol", db)
    secret = totp.new_secret()
    await redis.setex(f"totp_enrol:{user.user_id}", settings.SIGN_IN_PENDING_MINUTES * 60, secret)
    return EnrolmentStart(
        secret=secret, otpauth_uri=totp.provisioning_uri(secret, user.email), account=user.email
    )


@router.post("/session/enrol/confirm", response_model=EnrolmentDone)
async def enrol_confirm(
    body: SecondFactorCode,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    """The first code from the new authenticator: enrolment is kept, the
    recovery codes are shown this once, and the session begins."""
    user = await _pending_user(request, "enrol", db)
    ip = client_ip(request)
    raw = await redis.get(f"totp_enrol:{user.user_id}")
    if raw is None:
        raise _unauthorised("Sign in again")
    secret = raw.decode() if isinstance(raw, bytes) else raw
    counter = totp.match(secret, body.code)
    if counter is None or not await totp.spend(redis, user.user_id, counter):
        await audit_log(
            db,
            action="TOTP_FAILED",
            user_id=user.user_id,
            ip_address=ip,
            details={"reason": "enrolment_code_wrong"},
        )
        await db.commit()
        raise _unauthorised(WRONG_CODE)
    codes = totp.new_recovery_codes()
    user.totp_secret_encrypted = encrypt_url(secret)
    user.totp_enabled_at = datetime.now(timezone.utc)
    user.totp_recovery_hashes = [totp.recovery_hash(c) for c in codes]
    await redis.delete(f"totp_enrol:{user.user_id}")
    await audit_log(db, action="TOTP_ENROLLED", user_id=user.user_id, ip_address=ip)
    session = await _begin_web_session(user, request, response, db, redis)
    return EnrolmentDone(session=session, recovery_codes=codes)


@router.get("/session", response_model=SessionOut)
async def current_session(
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user_allowing_password_change)],
):
    """The signed-in user, for a page that has just loaded.

    401 when there is no live access cookie; the page then tries
    `POST /auth/session/refresh`, and signs in if that fails too.
    """
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        # Authenticated by a bearer header: a valid caller, but not a web session.
        raise _unauthorised("No web session")
    expires_at = datetime.fromtimestamp(verify_access_token(token)["exp"], tz=timezone.utc)
    csrf_token = request.cookies.get(CSRF_COOKIE)
    if not csrf_token:
        csrf_token = new_csrf_token()
        set_csrf_cookie(response, csrf_token)
    return _session(current_user, csrf_token, expires_at, getattr(request.state, "session", None))


@router.post("/session/activity", response_model=SessionActivity)
async def session_activity(
    request: Request,
    current_user: Annotated[User, Depends(get_current_user_allowing_password_change)],
    redis=Depends(get_redis),
):
    """The person did something on the page (FR-M01-17): the idle clock starts
    again. The page calls this at most once a minute, and only after a key
    press, click, touch or scroll; requests the page makes on its own never
    count. Answers with the session's limits as they now stand."""
    session: sessions.Session | None = getattr(request.state, "session", None)
    if session is None or not request.cookies.get(ACCESS_COOKIE):
        raise _unauthorised("No web session")
    session = await sessions.touch(redis, session)
    return SessionActivity(
        session_ends_at=_when(session.ends_at), idle_expires_at=_when(session.idle_expires_at)
    )


@router.post("/session/refresh", response_model=SessionOut)
async def refresh_session(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    """Rotate the web session's refresh cookie and renew its access cookie.

    State-changing, so it needs the CSRF token like any other (FR-M01-09). The
    refresh cookie's path already keeps it off every other request, and
    `SameSite=Strict` keeps it off cross-site ones; the token is the third
    lock, for when one of the others is missing.
    """
    if not csrf_ok(request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing or invalid"
        )
    user, access_token, refresh_token, session = await _rotate(
        request.cookies.get(REFRESH_COOKIE), client_ip(request), "web", db, redis
    )
    csrf_token = request.cookies.get(CSRF_COOKIE, "")
    set_session_cookies(
        response, access_token=access_token, refresh_token=refresh_token, csrf_token=csrf_token
    )
    return _session(user, csrf_token, access_expiry(), session)


@router.delete("/session", status_code=status.HTTP_204_NO_CONTENT)
async def sign_out(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    """Sign out of the web console: revoke the refresh token, clear the cookies.

    Works with an expired access cookie, because an operator walking away at the
    end of a shift must be able to sign out of a session that has gone idle.
    Signing out with no session at all is a no-op rather than an error.
    """
    refresh_token = request.cookies.get(REFRESH_COOKIE)
    if not refresh_token and not request.cookies.get(ACCESS_COOKIE):
        clear_session_cookies(response)
        return
    if not csrf_ok(request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing or invalid"
        )

    user_id = await validate_refresh_token(redis, refresh_token) if refresh_token else None
    if refresh_token:
        await sessions.end(redis, await refresh_session_id(redis, refresh_token))
        await revoke_refresh_token(redis, refresh_token)
    await audit_log(
        db,
        action="LOGOUT",
        user_id=user_id,
        ip_address=client_ip(request),
        details={"client": "web"},
    )
    await db.commit()
    clear_session_cookies(response)


@router.post("/session/password", response_model=SessionOut)
async def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    current_user: Annotated[User, Depends(get_current_user_allowing_password_change)],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
):
    """Choose a new password (FR-M01-19, FR-M01-18).

    The way out of a password an administrator set, and open to anyone signed
    in. It ends every other session the person has, since a password change is
    what someone does when they suspect theirs is known, and starts a fresh one
    here. The guard app's equivalent arrives with it in F3.
    """
    if not request.cookies.get(ACCESS_COOKIE):
        raise _unauthorised("No web session")
    ip = client_ip(request)
    if not await asyncio.to_thread(
        verify_password, body.current_password, current_user.password_hash
    ):
        await audit_log(
            db,
            action="PASSWORD_CHANGE_REFUSED",
            user_id=current_user.user_id,
            ip_address=ip,
            details={"reason": "current_password_wrong"},
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="The current password is incorrect."
        )
    problem = password_problem(body.new_password)
    if problem is None and body.new_password == body.current_password:
        problem = "Choose a password different from the current one."
    if problem is not None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem)

    current_user.password_hash = await asyncio.to_thread(hash_password, body.new_password)
    current_user.must_change_password = False
    revoked = await revoke_sessions(
        db,
        redis,
        target_user_id=current_user.user_id,
        reason="password_changed",
        actor_id=current_user.user_id,
        ip_address=ip,
    )
    # The new session keeps the old one's start: proving the password again on
    # this page does not buy another twelve hours (FR-M01-16).
    old = getattr(request.state, "session", None)
    await sessions.end(redis, old.sid if old else None)
    session = await sessions.start(
        redis,
        current_user.user_id,
        current_user.role,
        "web",
        started_at=old.started_at if old else None,
    )
    access_token = create_access_token(
        current_user.user_id,
        current_user.role.value,
        not_before=revoked["revoked_at"],
        sid=session.sid,
    )
    refresh_token = generate_refresh_token()
    await store_refresh_token(redis, current_user.user_id, refresh_token, session.sid)
    await audit_log(db, action="PASSWORD_CHANGED", user_id=current_user.user_id, ip_address=ip)
    await db.commit()
    csrf_token = new_csrf_token()
    set_session_cookies(
        response, access_token=access_token, refresh_token=refresh_token, csrf_token=csrf_token
    )
    return _session(current_user, csrf_token, access_expiry(), session)


# --------------------------------------------------------------------------- #
# GET /auth/me                                                                 #
# --------------------------------------------------------------------------- #


@router.get("/me", response_model=UserOut)
async def me(
    current_user: Annotated[User, Depends(get_current_user_allowing_password_change)],
):
    return current_user

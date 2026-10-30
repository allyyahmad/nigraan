"""
FastAPI dependencies for JWT authentication and role-based access control.
"""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import sessions
from app.auth.cookies import ACCESS_COOKIE, SAFE_METHODS, csrf_ok
from app.auth.revocation import is_token_revoked
from app.auth.service import verify_access_token
from app.db.rls import Actor, adopt
from app.db.session import get_db
from app.models.user import User, UserRole
from app.utils.audit import audit_log, client_ip
from app.utils.redis_client import get_redis

# `auto_error=False` so a **missing** credential is our 401 rather than
# FastAPI's 403.
#
# RFC 7235 is explicit: 401 means "you have not authenticated", 403 means
# "you have, and you still may not". FastAPI's `HTTPBearer` returns 403 for an
# absent header, which inverts them — and the two are not interchangeable to a
# client. The operator dashboard refreshes its token on 401 and routes to login
# on a failed refresh; a 403 for "no session" would send somebody who is merely
# signed out to a "you lack permission" screen, and would make a genuine
# role refusal indistinguishable from an expired token.
_bearer = HTTPBearer(auto_error=False)


async def get_current_user_allowing_password_change(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """
    Validate the request's JWT, letting through a person who must still change
    their password (FR-M01-19). Only the few routes that person needs use this
    directly: restoring the session, signing out, and changing the password.
    Everything else uses `get_current_user`. Raises 401 on a missing or invalid token, 403
    if the account is inactive or a cookie request fails the CSRF check.

    **Two ways in (NFR-SEC-4).** A bearer header is the mobile app's; the
    `nigraan_access` cookie is the web session's. The header wins when both
    are present, since it is the explicit one.

    **Every cookie request that changes state must carry the CSRF token**
    (FR-M01-09). Checked here, in the one dependency every protected route
    already runs, so a new state-changing route is covered the moment it
    requires a user, rather than when somebody remembers. Bearer requests are
    exempt: a cross-site page cannot make a browser attach a header, which is
    precisely why bearer tokens are immune to CSRF and cookies are not.
    """
    from_cookie = credentials is None
    token = (
        credentials.credentials if credentials is not None else request.cookies.get(ACCESS_COOKIE)
    )
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = verify_access_token(token)
    except JWTError as err:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from err

    # FR-M01-13. A valid signature is not enough: the account may have been
    # deactivated, locked or re-roled since this token was minted, and the whole
    # point of revocation is that it does not wait for expiry.
    redis = await get_redis()
    if await is_token_revoked(redis, payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # FR-M01-16/17: the session behind the token must still be live. Checked on
    # every request, so the limits hold even for a page that ignores its own
    # timer. A token without `sid` predates sessions and is held to its own
    # fifteen minutes alone.
    sid = payload.get("sid")
    if sid is not None:
        session = await sessions.load(redis, sid)
        ended = sessions.ENDED if session is None else session.ended()
        if ended:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=ended,
                headers={"WWW-Authenticate": "Bearer"},
            )
        request.state.session = session

    user_id_raw: str | None = payload.get("sub")
    if user_id_raw is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token missing subject claim",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = uuid.UUID(user_id_raw)
    except ValueError as err:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token subject claim is invalid",
            headers={"WWW-Authenticate": "Bearer"},
        ) from err

    result = await db.execute(select(User).where(User.user_id == user_id))
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled",
        )

    # After the token is known good, so the refusal can say whose session it
    # was: a CSRF failure on a real session is somebody else's page trying to
    # act as this user, which is exactly what the audit log is for (FR-M01-03).
    if from_cookie and request.method not in SAFE_METHODS and not csrf_ok(request):
        await audit_log(
            db,
            action="CSRF_REJECTED",
            user_id=user.user_id,
            ip_address=client_ip(request),
            details={
                "path": request.url.path,
                "method": request.method,
                "origin": request.headers.get("origin"),
            },
        )
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing or invalid",
        )

    # **FR-M01-02: tell the database who this is.** Until this line the request
    # carries `ANONYMOUS`, which migration 019's policies grant nothing — so
    # every `incidents` read before authentication returns zero rows and every
    # insert is refused by the policy rather than by a code review.
    #
    # Set here rather than in `get_db`, because `get_db` runs *first*: it
    # produces the session this function then uses to look the user up, so the
    # identity does not exist yet at that point. Here it does, and `after_begin`
    # re-stamps on every subsequent transaction, so the upgrade applies to the
    # handler's own queries and not merely to this one.
    #
    # Deliberately after the `is_active` and revocation checks. A deactivated
    # account or a revoked session must not acquire its role for even one
    # statement.
    #
    # `adopt` rather than `set_actor`: a transaction is already open — this
    # function just used it to look the user up — and `after_begin` fires only
    # at transaction start, so the handler would reuse a transaction still
    # stamped `ANONYMOUS`. Measured: an operator's `GET /incidents` returned 0
    # of 2,901 incidents, with a 200.
    await adopt(db, Actor(role=user.role.value, user_id=user.user_id))

    return user


async def get_current_user(
    user: Annotated[User, Depends(get_current_user_allowing_password_change)],
) -> User:
    """The signed-in user, refused while they must change their password.

    FR-M01-19: an administrator who set or reset a password knows it, so until
    the person chooses their own, their session can restore itself, sign out and
    change the password, and nothing else. Enforced here, in the dependency
    every other protected route runs, so a page that skipped its own redirect
    still gets nothing.
    """
    if user.must_change_password:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Password change required",
        )
    return user


def require_role(*roles: UserRole):
    """
    Returns a FastAPI dependency that enforces one of the specified roles.

    Usage:
        @router.get("/admin", dependencies=[Depends(require_role(UserRole.ADMIN))])
    Or as a function parameter:
        current: User = Depends(require_role(UserRole.OPERATOR, UserRole.ADMIN))
    """

    async def _check_role(
        request: Request,
        current_user: Annotated[User, Depends(get_current_user)],
        db: Annotated[AsyncSession, Depends(get_db)],
    ) -> User:
        if current_user.role not in roles:
            # **FR-M01-03: "every … permission denial".** Until this, denials
            # were audited only for incident transitions
            # (`INCIDENT_TRANSITION_DENIED`); a guard probing `/admin/backups`
            # or an operator reaching for another role's surface left no trace
            # at all. A denial is the most interesting thing an account does —
            # it is somebody trying a door they have not been given a key to.
            #
            # Committed on its own rather than left to the request: the request
            # is about to be abandoned with a 403, so nothing else will commit
            # this session and the row would be discarded.
            await audit_log(
                db,
                action="PERMISSION_DENIED",
                user_id=current_user.user_id,
                ip_address=client_ip(request),
                details={
                    "path": request.url.path,
                    "method": request.method,
                    "held": current_user.role.value,
                    "required": [r.value for r in roles],
                },
            )
            await db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Required role(s): {[r.value for r in roles]}",
            )
        return current_user

    return _check_role

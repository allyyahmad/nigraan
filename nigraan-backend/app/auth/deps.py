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

from app.auth.revocation import is_token_revoked
from app.auth.service import verify_access_token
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


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """
    Extract and validate Bearer JWT.  Raises 401 on invalid token,
    403 if the user account is inactive.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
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
    if await is_token_revoked(await get_redis(), payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked",
            headers={"WWW-Authenticate": "Bearer"},
        )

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

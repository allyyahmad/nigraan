"""Forgotten passwords and invitations by email: `/auth/forgot-password`,
`/auth/link` and `/auth/reset-password` (MODULES_v2 §M01).

- **Nobody can learn who has an account.** Forgot-password answers the same
  words for every address, and the email goes out after the answer, so how
  long the answer takes says nothing either.
- **Limited twice over**: the per-address budget every `/auth/*` route has
  (FR-M01-04), and three reset emails an hour for any one account, so the form
  cannot be used to fill someone's inbox.
- **A reset sets a password, nothing more.** An authenticator, where the role
  has one (FR-M01-12), is still asked for at the next sign-in, and every
  session the account had is ended, since a forgotten password may be a
  stolen one. The automatic pause after wrong passwords is lifted, as it is
  when an administrator unlocks; an administrator's lock is not (no link works
  for a locked or deactivated account).
- **Everything is audited**: each request, whether or not an email went, and
  each password set from a link.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import account_links
from app.auth.password_policy import password_problem
from app.auth.ratelimit import clear_failed_logins, enforce_ip_rate_limit
from app.auth.revocation import revoke_sessions
from app.auth.service import hash_password
from app.db.session import get_db
from app.mail import messages, sender
from app.models.account_link import LinkPurpose
from app.models.user import User
from app.schemas.auth import (
    ForgotPassword,
    ForgotPasswordAccepted,
    LinkInfo,
    LinkToken,
    PasswordFromLink,
    PasswordFromLinkDone,
)
from app.utils.audit import audit_log, client_ip
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)


async def _rate_limit(request: Request, redis=Depends(get_redis)) -> None:
    """The per-address budget every `/auth/*` route has (FR-M01-04)."""
    await enforce_ip_rate_limit(redis, client_ip(request))


router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(_rate_limit)])

Db = Annotated[AsyncSession, Depends(get_db)]

#: Reset emails one account may be sent in an hour.
RESETS_PER_HOUR = 3

ACCEPTED = (
    "If an account uses that address, an email with a link to choose a new password "
    "is on its way. Check your inbox and spam folder."
)

GONE = "This link has expired or was already used. Ask for a new one."


async def deliver(email: sender.Email) -> None:
    """Send after the answer has gone. A failure is logged: the person asking
    is not told whether an account exists, so not whether its email went."""
    try:
        await sender.send(email)
    except sender.MailError as err:
        log.warning("could not send %r to %s: %s", email.subject, email.to, err)


async def _reset_budget(redis, user_id) -> bool:
    key = f"resetmail:{user_id}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, 3600)
    return int(count) <= RESETS_PER_HOUR


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def forgot_password(
    body: ForgotPassword,
    request: Request,
    background: BackgroundTasks,
    db: Db,
    redis=Depends(get_redis),
) -> ForgotPasswordAccepted:
    """Email a link to choose a new password, if an account uses the address."""
    ip = client_ip(request)
    address = body.email.lower()
    user = (await db.execute(select(User).where(User.email == address))).scalar_one_or_none()

    if user is None:
        reason = "no_account"
    elif not user.is_active:
        reason = "deactivated"
    elif user.locked_by_admin_at is not None:
        reason = "locked_by_admin"
    elif not sender.configured():
        reason = "email_not_set_up"
    elif not await _reset_budget(redis, user.user_id):
        reason = "too_many_requests"
    else:
        reason = None

    if user is not None and reason is None:
        token, _ = await account_links.issue(db, user, LinkPurpose.RESET)
        background.add_task(
            deliver, messages.password_reset(to=user.email, name=user.full_name, token=token)
        )
    await audit_log(
        db,
        action="PASSWORD_RESET_REQUESTED",
        user_id=user.user_id if user else None,
        ip_address=ip,
        details={"email": address, "sent": reason is None, "reason": reason},
    )
    await db.commit()
    return ForgotPasswordAccepted(detail=ACCEPTED)


@router.post("/link", response_model=LinkInfo)
async def check_link(body: LinkToken, db: Db) -> LinkInfo:
    """Whether an emailed link still works, and whose it is."""
    found = await account_links.find(db, body.token)
    if found is None:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=GONE)
    link, user = found
    return LinkInfo(
        purpose=link.purpose,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        expires_at=link.expires_at,
    )


@router.post("/reset-password", response_model=PasswordFromLinkDone)
async def password_from_link(
    body: PasswordFromLink,
    request: Request,
    background: BackgroundTasks,
    db: Db,
    redis=Depends(get_redis),
) -> PasswordFromLinkDone:
    """Choose a password from an invitation or a reset link. Ends every session
    the account had; the person then signs in with the new password."""
    ip = client_ip(request)
    found = await account_links.find(db, body.token)
    if found is None:
        await audit_log(
            db, action="PASSWORD_LINK_REFUSED", ip_address=ip, details={"reason": "not_working"}
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_410_GONE, detail=GONE)
    link, user = found
    problem = password_problem(body.new_password)
    if problem is not None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=problem)

    user.password_hash = await asyncio.to_thread(hash_password, body.new_password)
    user.must_change_password = False
    user.locked_until = None
    user.failed_attempts = 0
    await clear_failed_logins(redis, user.user_id)
    account_links.mark_used(link)
    invited = link.purpose == LinkPurpose.INVITE.value
    await revoke_sessions(
        db,
        redis,
        target_user_id=user.user_id,
        reason="invitation_accepted" if invited else "password_reset_by_email",
        actor_id=user.user_id,
        ip_address=ip,
    )
    await audit_log(
        db,
        action="INVITATION_ACCEPTED" if invited else "PASSWORD_RESET_BY_EMAIL",
        user_id=user.user_id,
        ip_address=ip,
        details={"link_id": str(link.link_id)},
    )
    await db.commit()
    if not invited:
        background.add_task(
            deliver,
            messages.password_changed(
                to=user.email, name=user.full_name, when=datetime.now(timezone.utc)
            ),
        )
    return PasswordFromLinkDone(purpose=link.purpose, email=user.email, role=user.role)

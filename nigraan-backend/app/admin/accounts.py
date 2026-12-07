"""The administrator's accounts — B2, FR-M13-02 (SRS v2.7), F2 scene 2.

Create, change, lock and unlock, deactivate and reactivate, and set a new
password; each one audited with the administrator as the actor and the account
as the target (FR-M01-03).

- **Deactivated, never deleted** (FR-M13-02 as amended): the audit log names who
  did what, and deleting an account would leave its rows naming nobody.
- **A password an administrator sets must be replaced** at the person's next
  sign-in (FR-M01-19), and meets the password rules (FR-M01-18).
- **A role change, a lock, a deactivation or a new password ends that person's
  sessions** within five seconds, open sockets included (FR-M01-13).
- **The badge number is the server's** (FR-M13-02a): the next staff number,
  `NG-0007`, given at creation and never changed or reused, so it can serve as
  the person's ID everywhere. The screen shows the likely next one beforehand.
- **Or invited by email** instead of handed a first password: the person gets
  a link that works once, for `INVITATION_HOURS`, and chooses their own
  password with it (`app/auth/links_router.py`). An invitation that could not
  be sent says why, and can be sent again until the person has signed in.
- **An administrator cannot lock, deactivate, demote or reset their own
  account**: each is how a control room locks itself out, and the console
  unlock (FR-M01-05) is for the night that happens anyway, not for every day.
  It also keeps the estate from losing its last administrator, since whoever
  makes a change is an administrator who can sign in and is not its target.
"""

from __future__ import annotations

import asyncio
import secrets
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import account_links
from app.auth.deps import require_role
from app.auth.password_policy import password_problem
from app.auth.ratelimit import clear_failed_logins
from app.auth.revocation import revoke_sessions
from app.auth.service import hash_password
from app.db.session import get_db
from app.mail import messages, sender
from app.models.account_link import LinkPurpose
from app.models.user import User, UserRole
from app.schemas.accounts import (
    AccountCreate,
    AccountCreated,
    AccountOut,
    AccountUpdate,
    InvitationSent,
    NextBadge,
    PasswordSet,
)
from app.utils.audit import audit_log, client_ip
from app.utils.redis_client import get_redis

router = APIRouter(prefix="/admin/users", tags=["admin"])

Admin = Annotated[User, Depends(require_role(UserRole.ADMIN))]
Db = Annotated[AsyncSession, Depends(get_db)]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _refuse(detail: str, code: int = status.HTTP_409_CONFLICT) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


async def _account(db: AsyncSession, user_id: uuid.UUID) -> User:
    user = (await db.execute(select(User).where(User.user_id == user_id))).scalar_one_or_none()
    if user is None:
        raise _refuse("No such account.", status.HTTP_404_NOT_FOUND)
    return user


def _not_yourself(target: User, admin: User, doing: str) -> None:
    if target.user_id == admin.user_id:
        raise _refuse(f"You can't {doing} your own account.")


async def _record(
    db: AsyncSession, request: Request, admin: User, action: str, target: User, **details
) -> None:
    await audit_log(
        db,
        action=action,
        user_id=admin.user_id,
        ip_address=client_ip(request),
        details={"target_user_id": str(target.user_id), "email": target.email, **details},
    )


async def _end_sessions(
    db: AsyncSession, redis, request: Request, admin: User, target: User, reason: str
) -> None:
    await revoke_sessions(
        db,
        redis,
        target_user_id=target.user_id,
        reason=reason,
        actor_id=admin.user_id,
        ip_address=client_ip(request),
    )


def staff_number(n: int) -> str:
    """`NG-0007`: as `next_staff_number()` in migration 021 formats it."""
    return f"NG-{n:04d}"


def _checked(password: str) -> str:
    problem = password_problem(password)
    if problem is not None:
        raise _refuse(problem, status.HTTP_422_UNPROCESSABLE_ENTITY)
    return password


@router.get("", response_model=list[AccountOut])
async def list_accounts(admin: Admin, db: Db) -> list[AccountOut]:
    """Every account, administrators first, then by role and name."""
    users = (await db.execute(select(User).order_by(User.role, User.full_name))).scalars().all()
    invited = await account_links.invitation_states(db)
    now = _now()
    return sorted(
        (
            AccountOut.of(u, now, invited.get(u.user_id) if u.last_login is None else None)
            for u in users
        ),
        key=lambda a: (a.role is not UserRole.ADMIN, a.role.value, a.full_name.lower()),
    )


@router.get("/next-badge", response_model=NextBadge)
async def next_badge(admin: Admin, db: Db) -> NextBadge:
    """The staff number the next account will get, for the form to show.

    Read without taking it: the sequence moves only when an account is made.
    """
    last, called = (
        await db.execute(text("SELECT last_value, is_called FROM staff_number_seq"))
    ).one()
    return NextBadge(badge_number=staff_number(last + 1 if called else last))


async def _invite(
    db: AsyncSession, request: Request, admin: User, user: User
) -> tuple[bool, str | None]:
    """Make a new invitation link, commit it, then email it. Returns whether it went."""
    token, _ = await account_links.issue(db, user, LinkPurpose.INVITE, created_by=admin.user_id)
    await db.commit()
    email = messages.invitation(
        to=user.email,
        name=user.full_name,
        role=user.role.value,
        inviter=admin.full_name,
        token=token,
    )
    try:
        await sender.send(email)
        sent, problem = True, None
    except sender.MailError as err:
        sent, problem = False, str(err)
    await _record(db, request, admin, "INVITATION_SENT", user, sent=sent, problem=problem)
    await db.commit()
    return sent, problem


@router.post("", response_model=AccountCreated, status_code=status.HTTP_201_CREATED)
async def create_account(
    body: AccountCreate, request: Request, admin: Admin, db: Db
) -> AccountCreated:
    email = body.email.lower()
    if await db.scalar(
        select(func.count()).select_from(User).where(func.lower(User.email) == email)
    ):
        raise _refuse("An account with this email already exists.")
    if body.invite:
        if not sender.configured():
            raise _refuse("Email is not set up on this server. Set a first password instead.")
        # Nobody knows this one, and nobody needs to: the person chooses their
        # own with the invitation, and until then the account cannot sign in.
        password = secrets.token_urlsafe(32)
    elif body.password:
        password = _checked(body.password)
    else:
        raise _refuse(
            "Set a first password, or send an invitation by email.",
            status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    user = User(
        email=email,
        full_name=body.full_name,
        role=body.role,
        # Taken here rather than left to the column default, so the number is
        # known without reading the row back.
        badge_number=await db.scalar(text("SELECT next_staff_number()")),
        language=body.language,
        password_hash=await asyncio.to_thread(hash_password, password),
        must_change_password=not body.invite,
    )
    db.add(user)
    await db.flush()
    await _record(
        db, request, admin, "USER_CREATED", user, role=user.role.value, invited=body.invite
    )
    await db.commit()
    if not body.invite:
        return AccountCreated(**AccountOut.of(user, _now()).model_dump())
    sent, problem = await _invite(db, request, admin, user)
    state = (await account_links.invitation_states(db)).get(user.user_id)
    return AccountCreated(
        **AccountOut.of(user, _now(), state).model_dump(),
        invitation_sent=sent,
        invitation_problem=problem,
    )


@router.post("/{user_id}/invitation", response_model=InvitationSent)
async def send_invitation(
    user_id: uuid.UUID, request: Request, admin: Admin, db: Db
) -> InvitationSent:
    """A new invitation for someone who has not signed in yet, replacing any
    earlier link. For anyone else, Forgot password on the sign-in page, or a
    new first password, is the way back in."""
    user = await _account(db, user_id)
    _not_yourself(user, admin, "invite")
    if user.last_login is not None:
        raise _refuse(
            "They have already signed in. They can use Forgot password on the sign-in page, "
            "or you can set a new password."
        )
    if not user.is_active or user.locked_by_admin_at is not None:
        raise _refuse("Reactivate or unlock the account first.")
    if not sender.configured():
        raise _refuse("Email is not set up on this server. Set a first password instead.")
    sent, problem = await _invite(db, request, admin, user)
    state = (await account_links.invitation_states(db)).get(user.user_id)
    return InvitationSent(account=AccountOut.of(user, _now(), state), sent=sent, problem=problem)


@router.patch("/{user_id}", response_model=AccountOut)
async def update_account(
    user_id: uuid.UUID,
    body: AccountUpdate,
    request: Request,
    admin: Admin,
    db: Db,
    redis=Depends(get_redis),
) -> AccountOut:
    """Name, role and language; only the fields sent are changed. The badge
    number is not among them (FR-M13-02a)."""
    user = await _account(db, user_id)
    sent = body.model_fields_set
    changes: dict[str, object] = {}
    if "role" in sent and body.role is not None and body.role is not user.role:
        _not_yourself(user, admin, "change the role of")
        changes["role"] = {"from": user.role.value, "to": body.role.value}
        user.role = body.role
        await _end_sessions(db, redis, request, admin, user, "role_changed")
    if "full_name" in sent and body.full_name is not None and body.full_name != user.full_name:
        changes["full_name"] = True
        user.full_name = body.full_name
    if "language" in sent and body.language is not None and body.language is not user.language:
        changes["language"] = body.language.value
        user.language = body.language
    if changes:
        await _record(db, request, admin, "USER_UPDATED", user, changes=changes)
        await db.commit()
    return AccountOut.of(user, _now())


@router.post("/{user_id}/lock", response_model=AccountOut)
async def lock_account(
    user_id: uuid.UUID, request: Request, admin: Admin, db: Db, redis=Depends(get_redis)
) -> AccountOut:
    """Lock until an administrator unlocks it; ends the person's sessions."""
    user = await _account(db, user_id)
    _not_yourself(user, admin, "lock")
    if user.locked_by_admin_at is None:
        user.locked_by_admin_at = _now()
        await _end_sessions(db, redis, request, admin, user, "locked_by_admin")
        await _record(db, request, admin, "USER_LOCKED", user)
        await db.commit()
    return AccountOut.of(user, _now())


@router.post("/{user_id}/unlock", response_model=AccountOut)
async def unlock_account(
    user_id: uuid.UUID, request: Request, admin: Admin, db: Db, redis=Depends(get_redis)
) -> AccountOut:
    """Lift an administrator's lock and any automatic pause after wrong passwords.

    The failure counter in Redis is cleared too, as the console unlock does, so
    the next typo does not re-lock the account at once.
    """
    user = await _account(db, user_id)
    was = {
        "locked_by_admin": user.locked_by_admin_at is not None,
        "paused": user.locked_until is not None,
    }
    user.locked_by_admin_at = None
    user.locked_until = None
    user.failed_attempts = 0
    await clear_failed_logins(redis, user.user_id)
    await _record(db, request, admin, "USER_UNLOCKED", user, was=was)
    await db.commit()
    return AccountOut.of(user, _now())


@router.post("/{user_id}/deactivate", response_model=AccountOut)
async def deactivate_account(
    user_id: uuid.UUID, request: Request, admin: Admin, db: Db, redis=Depends(get_redis)
) -> AccountOut:
    """The account can no longer sign in; its history stays. Ends its sessions."""
    user = await _account(db, user_id)
    _not_yourself(user, admin, "deactivate")
    if user.is_active:
        user.is_active = False
        await _end_sessions(db, redis, request, admin, user, "deactivated")
        await _record(db, request, admin, "USER_DEACTIVATED", user)
        await db.commit()
    return AccountOut.of(user, _now())


@router.post("/{user_id}/reactivate", response_model=AccountOut)
async def reactivate_account(
    user_id: uuid.UUID, request: Request, admin: Admin, db: Db
) -> AccountOut:
    user = await _account(db, user_id)
    if not user.is_active:
        user.is_active = True
        await _record(db, request, admin, "USER_REACTIVATED", user)
        await db.commit()
    return AccountOut.of(user, _now())


@router.post("/{user_id}/totp/reset", response_model=AccountOut)
async def reset_authenticator(
    user_id: uuid.UUID, request: Request, admin: Admin, db: Db, redis=Depends(get_redis)
) -> AccountOut:
    """Forget a person's authenticator, for a lost or replaced phone (FR-M01-12).

    They set a new one up at their next sign-in. Ends their sessions, since
    whoever has the phone may have the account. Not for the administrator's
    own: that is the console's (`make reset-totp`), so a stolen session cannot
    strip its owner's second factor.
    """
    user = await _account(db, user_id)
    _not_yourself(user, admin, "reset the authenticator of")
    user.totp_secret_encrypted = None
    user.totp_enabled_at = None
    user.totp_recovery_hashes = []
    await _end_sessions(db, redis, request, admin, user, "authenticator_reset")
    await _record(db, request, admin, "TOTP_RESET_BY_ADMIN", user)
    await db.commit()
    return AccountOut.of(user, _now())


@router.post("/{user_id}/password", response_model=AccountOut)
async def set_password(
    user_id: uuid.UUID,
    body: PasswordSet,
    request: Request,
    admin: Admin,
    db: Db,
    redis=Depends(get_redis),
) -> AccountOut:
    """A new first password, which the person must replace at their next sign-in.
    Ends their sessions, since the old password may be the reason for the reset."""
    user = await _account(db, user_id)
    _not_yourself(user, admin, "reset the password of")
    password = _checked(body.password)
    user.password_hash = await asyncio.to_thread(hash_password, password)
    user.must_change_password = True
    # An emailed link still lying in an inbox would undo this one.
    await account_links.revoke_unused(db, user)
    await _end_sessions(db, redis, request, admin, user, "password_reset")
    await _record(db, request, admin, "PASSWORD_RESET_BY_ADMIN", user)
    await db.commit()
    return AccountOut.of(user, _now())

"""Single-use links to choose a password: invitations and resets.

- **One live link per person.** A new one replaces any earlier unused link,
  invitation or reset alike, so an old email lying in an inbox stops working
  the moment a newer one is sent.
- **Used once.** Setting a password marks the link used, inside the same
  transaction as the new password.
- **Only for an account that can sign in.** A deactivated account, or one an
  administrator locked, gets no working link: the reset must not become a
  way round the lock.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.account_link import AccountLink, LinkPurpose
from app.models.user import User


def _now() -> datetime:
    return datetime.now(timezone.utc)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def lifetime(purpose: LinkPurpose) -> timedelta:
    if purpose is LinkPurpose.INVITE:
        return timedelta(hours=settings.INVITATION_HOURS)
    return timedelta(minutes=settings.PASSWORD_RESET_MINUTES)


async def issue(
    db: AsyncSession,
    user: User,
    purpose: LinkPurpose,
    *,
    created_by: uuid.UUID | None = None,
) -> tuple[str, AccountLink]:
    """A new link for this person, replacing any unused one. Returns the token,
    which exists only in the email from here on, and the stored row."""
    now = _now()
    await revoke_unused(db, user, now)
    token = secrets.token_urlsafe(32)
    row = AccountLink(
        user_id=user.user_id,
        purpose=purpose.value,
        token_hash=digest(token),
        created_at=now,
        expires_at=now + lifetime(purpose),
        created_by=created_by,
    )
    db.add(row)
    await db.flush()
    return token, row


async def revoke_unused(db: AsyncSession, user: User, now: datetime | None = None) -> None:
    """Stop every unused link of this person's from working: a newer link was
    sent, or an administrator set a password, which is the newer word."""
    await db.execute(
        update(AccountLink)
        .where(
            AccountLink.user_id == user.user_id,
            AccountLink.used_at.is_(None),
            AccountLink.revoked_at.is_(None),
        )
        .values(revoked_at=now or _now())
    )


async def find(db: AsyncSession, token: str) -> tuple[AccountLink, User] | None:
    """The link and its account, if the link still works."""
    if not token or len(token) > 128:
        return None
    found = (
        await db.execute(
            select(AccountLink, User)
            .join(User, User.user_id == AccountLink.user_id)
            .where(AccountLink.token_hash == digest(token))
        )
    ).one_or_none()
    if found is None:
        return None
    link, user = found
    if link.used_at is not None or link.revoked_at is not None or link.expires_at <= _now():
        return None
    if not user.is_active or user.locked_by_admin_at is not None:
        return None
    return link, user


def mark_used(link: AccountLink) -> None:
    link.used_at = _now()


async def invitation_states(db: AsyncSession) -> dict[uuid.UUID, tuple[str, datetime]]:
    """Each invited person who has not yet accepted: `pending` with its expiry,
    or `expired`. Someone whose invitation was used is not in the map."""
    rows = (
        await db.execute(select(AccountLink).where(AccountLink.purpose == LinkPurpose.INVITE.value))
    ).scalars()
    now = _now()
    accepted: set[uuid.UUID] = set()
    latest: dict[uuid.UUID, AccountLink] = {}
    for link in rows:
        if link.used_at is not None:
            accepted.add(link.user_id)
            continue
        if link.revoked_at is not None:
            continue
        current = latest.get(link.user_id)
        if current is None or link.expires_at > current.expires_at:
            latest[link.user_id] = link
    out: dict[uuid.UUID, tuple[str, datetime]] = {}
    for user_id, link in latest.items():
        if user_id in accepted:
            continue
        out[user_id] = ("pending" if link.expires_at > now else "expired", link.expires_at)
    return out

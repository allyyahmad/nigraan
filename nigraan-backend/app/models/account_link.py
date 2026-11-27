"""A single-use link that lets a person choose a password: an invitation or a
password reset (migration 028, `app/auth/account_links.py`).

**Only the SHA-256 of the token is stored.** The token itself is in the email
and nowhere else, so a copy of the database, a backup or the read-only role
cannot be used to take over an account. A token is 32 random bytes, so a plain
hash is enough: there is nothing to guess, which is what a slow hash defends.
"""

from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LinkPurpose(str, enum.Enum):
    INVITE = "INVITE"
    RESET = "RESET"


class AccountLink(Base):
    __tablename__ = "account_links"

    link_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # A string rather than a Postgres enum: a third purpose later is a code
    # change, not a migration that has to alter a type.
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    #: When it was used to set a password. A used link never works again.
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: When a newer link for the same person replaced it, unused.
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: The administrator who sent an invitation; empty for a reset the person asked for.
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

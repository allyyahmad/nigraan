"""The administrator's accounts screen — B2, FR-M13-02, SRS v2.7.

Accounts are deactivated, never deleted (FR-M13-02 as amended): the audit log
names who did what, and a deleted account would leave its rows pointing at
nobody. The badge number is the server's to assign and nobody's to change
(FR-M13-02a), so neither the create nor the update body carries one.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models.user import Language, User, UserRole


class AccountOut(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    #: The staff number, `NG-0007`: the person's ID across the system (FR-M13-02a).
    badge_number: str
    language: Language
    is_active: bool
    #: Locked by an administrator, until one unlocks it.
    locked_by_admin: bool
    #: The automatic pause after repeated wrong passwords (FR-M01-04), if one is running.
    paused_until: datetime | None
    must_change_password: bool
    #: An authenticator is set up (FR-M01-12); administrators and security
    #: command without one enrol at their next sign-in.
    totp_enabled: bool
    last_login: datetime | None
    created_at: datetime

    @classmethod
    def of(cls, user: User, now: datetime) -> AccountOut:
        return cls(
            user_id=user.user_id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            badge_number=user.badge_number,
            language=user.language,
            is_active=user.is_active,
            locked_by_admin=user.locked_by_admin_at is not None,
            paused_until=user.locked_until
            if user.locked_until and user.locked_until > now
            else None,
            must_change_password=user.must_change_password,
            totp_enabled=user.totp_enabled,
            last_login=user.last_login,
            created_at=user.created_at,
        )


class AccountCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)
    role: UserRole
    language: Language = Language.EN
    #: The first password, which the person must replace at their first sign-in (FR-M01-19).
    password: str = Field(..., min_length=1)

    @field_validator("full_name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("A name is needed.")
        return value


class AccountUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=255)
    role: UserRole | None = None
    language: Language | None = None

    @field_validator("full_name")
    @classmethod
    def _name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("A name is needed.")
        return value


class NextBadge(BaseModel):
    #: The number the next account will most likely get. Another administrator
    #: creating one first takes it; the created account's own number is final.
    badge_number: str


class PasswordSet(BaseModel):
    #: A new first password, which the person must replace at their next sign-in.
    password: str = Field(..., min_length=1)

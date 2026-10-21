"""The administrator's accounts screen — B2, FR-M13-02, SRS v2.7.

Accounts are deactivated, never deleted (FR-M13-02 as amended): the audit log
names who did what, and a deleted account would leave its rows pointing at
nobody.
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
    badge_number: str | None
    language: Language
    is_active: bool
    #: Locked by an administrator, until one unlocks it.
    locked_by_admin: bool
    #: The automatic pause after repeated wrong passwords (FR-M01-04), if one is running.
    paused_until: datetime | None
    must_change_password: bool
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
            last_login=user.last_login,
            created_at=user.created_at,
        )


def _trimmed(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


class AccountCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(..., min_length=1, max_length=255)
    role: UserRole
    badge_number: str | None = Field(None, max_length=64)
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

    @field_validator("badge_number")
    @classmethod
    def _badge(cls, value: str | None) -> str | None:
        return _trimmed(value)


class AccountUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=255)
    role: UserRole | None = None
    badge_number: str | None = Field(None, max_length=64)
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

    @field_validator("badge_number")
    @classmethod
    def _badge(cls, value: str | None) -> str | None:
        return _trimmed(value)


class PasswordSet(BaseModel):
    #: A new first password, which the person must replace at their next sign-in.
    password: str = Field(..., min_length=1)

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.user import UserRole


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    # noqa justified: "bearer" is the OAuth2 token *type* literal, not a secret.
    token_type: str = "bearer"  # noqa: S105


class AccessTokenResponse(BaseModel):
    access_token: str
    # noqa justified: "bearer" is the OAuth2 token *type* literal, not a secret.
    token_type: str = "bearer"  # noqa: S105


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    user_id: uuid.UUID
    email: str
    role: UserRole
    full_name: str
    badge_number: str | None
    is_active: bool
    last_login: datetime | None

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8)
    role: UserRole
    full_name: str
    badge_number: str | None = None

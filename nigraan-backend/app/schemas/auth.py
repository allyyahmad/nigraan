import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.user import Language, UserRole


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
    # D9/BO-7. A property of the person, not the device, so a guard signing in
    # on a replacement handset keeps it. Exposed because the client cannot ask
    # for it anywhere else.
    language: Language
    is_active: bool
    last_login: datetime | None

    model_config = {"from_attributes": True}


# `UserCreate` was removed here. It had no endpoint, and user management belongs
# to the admin panel in plan task 6.6 — so the schema was a design nobody had
# reviewed, sitting where somebody could wire it up. It also declared
# `min_length=8` with no upper bound, and `hash_password` raises above 72 bytes,
# so the first long password would have been a 500. It gets written with its
# endpoint, against the password policy and invite flow that exist by then.

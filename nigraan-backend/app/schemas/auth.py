import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.user import Language, UserRole


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)


class TokenPair(BaseModel):
    """The bearer client's credentials: the mobile app, which keeps them in
    `expo-secure-store` (NFR-SEC-4). Returned by `/auth/login` and, rotated, by
    `/auth/refresh`; `AccessTokenResponse`, the access token alone, went with
    the rotation that never issued a successor."""

    access_token: str
    refresh_token: str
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
    # FR-M01-19: an administrator set or reset this password, and until the
    # person chooses their own the server allows nothing else. The client reads
    # it to send them to the change-password screen.
    must_change_password: bool

    model_config = {"from_attributes": True}


class SessionOut(BaseModel):
    """The web session (NFR-SEC-4). The tokens travel in `HttpOnly` cookies and
    never in this body; it carries what the page needs instead: who is signed
    in, the CSRF token to echo on state-changing requests, and when to refresh.
    """

    user: UserOut
    csrf_token: str
    access_expires_at: datetime


# `UserCreate` was removed here. It had no endpoint, and user management belongs
# to the admin panel in plan task 6.6 — so the schema was a design nobody had
# reviewed, sitting where somebody could wire it up. It also declared
# `min_length=8` with no upper bound, and `hash_password` raises above 72 bytes,
# so the first long password would have been a 500. It gets written with its
# endpoint, against the password policy and invite flow that exist by then.


class PasswordChange(BaseModel):
    """FR-M01-19: a person replacing a password, the one an administrator set
    among them. The rules (FR-M01-18) are checked by the handler, so a refusal
    says why in plain words rather than as a schema error."""

    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=1)

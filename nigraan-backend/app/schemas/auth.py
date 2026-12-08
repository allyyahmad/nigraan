import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.models.user import Language, UserRole


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)
    #: The bearer client's second factor (FR-M01-12), for an account that has
    #: one: a six-digit code or a recovery code. The web asks for it as a step
    #: of its own (`POST /auth/session/code`) instead.
    totp_code: str | None = None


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
    badge_number: str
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
    #: Whether an authenticator is set up (FR-M01-12).
    totp_enabled: bool

    model_config = {"from_attributes": True}


class SessionOut(BaseModel):
    """The web session (NFR-SEC-4). The tokens travel in `HttpOnly` cookies and
    never in this body; it carries what the page needs instead: who is signed
    in, the CSRF token to echo on state-changing requests, and when to refresh.
    """

    user: UserOut
    csrf_token: str
    access_expires_at: datetime
    #: When the session ends however active it is, twelve hours after the
    #: password sign-in (FR-M01-16); the page warns five minutes before.
    session_ends_at: datetime | None = None
    #: When it ends if the person does nothing more, for a desk role's session
    #: (FR-M01-17); None where idle does not end it. The page warns a minute
    #: before and reports interaction to `POST /auth/session/activity`.
    idle_expires_at: datetime | None = None
    idle_minutes: int | None = None
    #: After a recovery code was used: how many remain (FR-M01-12).
    recovery_codes_left: int | None = None


class SecondFactorStep(BaseModel):
    """The password was right, and the account needs its second factor
    (FR-M01-12): `code` to give one, `enrol` to set an authenticator up first.
    A short-lived cookie holds the half-finished sign-in until then; the body
    names the person so the page can greet them."""

    step: Literal["code", "enrol"]
    full_name: str


class SecondFactorCode(BaseModel):
    #: Six digits from the authenticator, or a recovery code.
    code: str = Field(..., min_length=1, max_length=32)


class EnrolmentStart(BaseModel):
    """A new authenticator secret, to scan as a QR code or type in."""

    secret: str
    otpauth_uri: str
    account: str


class EnrolmentDone(BaseModel):
    """Enrolment confirmed: the session begins, and the recovery codes are
    shown this once."""

    session: SessionOut
    recovery_codes: list[str]


class SessionActivity(BaseModel):
    """`POST /auth/session/activity`: the session's limits after the report."""

    session_ends_at: datetime
    idle_expires_at: datetime | None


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


# ── Links by email: forgotten passwords and invitations ───────────────────────


class ForgotPassword(BaseModel):
    email: EmailStr


class ForgotPasswordAccepted(BaseModel):
    """The same answer whether or not an account uses the address, so the
    form cannot be used to find out who has one."""

    detail: str


class LinkToken(BaseModel):
    """The token from an emailed link. Sent in a body, never in a URL, so it
    stays out of access logs."""

    token: str = Field(..., min_length=1, max_length=128)


class LinkInfo(BaseModel):
    """Who a working link is for, so the page can greet them by name."""

    purpose: Literal["INVITE", "RESET"]
    full_name: str
    email: str
    role: UserRole
    expires_at: datetime


class PasswordFromLink(BaseModel):
    token: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=1)


class PasswordFromLinkDone(BaseModel):
    """The password is set; the person signs in with it next. A guard on the app."""

    purpose: Literal["INVITE", "RESET"]
    email: str
    role: UserRole

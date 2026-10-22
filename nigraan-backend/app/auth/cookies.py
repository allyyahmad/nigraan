"""The web session's cookies and its CSRF check — NFR-SEC-4, FR-M01-09, O-19.

**Why cookies at all.** Until F1 the dashboard kept its JWTs in `localStorage`,
which any script on the page can read: one XSS and the attacker holds a token
that works from anywhere for the rest of its life. An `HttpOnly` cookie cannot
be read by script, so the same XSS can act inside the open tab but cannot take
the session away with it.

**Three cookies, all `SameSite=Strict`:**

    nigraan_access    the 15-minute JWT                HttpOnly   Path=/
    nigraan_refresh   the 7-day opaque refresh token   HttpOnly   Path=/api/v1/auth/session
    nigraan_csrf      the double-submit token          readable   Path=/

The refresh cookie's path confines it to the session endpoints, so it never
travels with an ordinary API call. The page echoes the CSRF token in the
`X-CSRF-Token` header and the server compares header with cookie.

**The CSRF cookie is readable by script, on purpose.** After a reload the page
has lost the token it held in memory, and the one call that can restore the
session, a refresh, is itself state-changing and must carry the token. The
JWTs are what NFR-SEC-4 requires to be `HttpOnly`, and they are; a CSRF token
is not a secret from the page it protects, and an XSS that can read it can
already act in the tab directly.

**Why both SameSite and a token.** `SameSite=Strict` already stops a cross-site
page from making the browser send these cookies; FR-M01-09 asks for the
double-submit token as well, so one control failing (an old browser, a
misconfigured proxy) does not leave state-changing routes open.

The mobile app does not use any of this: it holds bearer tokens in
`expo-secure-store`, which is NFR-SEC-4's other half.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Request, Response

from app.core.config import settings

ACCESS_COOKIE = "nigraan_access"
REFRESH_COOKIE = "nigraan_refresh"
CSRF_COOKIE = "nigraan_csrf"
CSRF_HEADER = "X-CSRF-Token"

#: The refresh cookie travels only to the session endpoints. `main.py` mounts
#: every router under `/api/v1`, and the auth router adds `/auth`.
REFRESH_COOKIE_PATH = "/api/v1/auth/session"

#: RFC 9110 §9.2.1. Everything else changes state and needs the CSRF token.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def access_expiry() -> datetime:
    """When an access token minted now expires; the client refreshes before it."""
    return datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)


def set_session_cookies(
    response: Response, *, access_token: str, refresh_token: str, csrf_token: str
) -> None:
    common = {"httponly": True, "samesite": "strict", "secure": settings.COOKIE_SECURE}
    response.set_cookie(
        ACCESS_COOKIE,
        access_token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        path="/",
        **common,
    )
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86_400,
        path=REFRESH_COOKIE_PATH,
        **common,
    )
    set_csrf_cookie(response, csrf_token)


def set_csrf_cookie(response: Response, csrf_token: str) -> None:
    # Lives as long as the refresh token, so it survives every access renewal:
    # rotating it on refresh would fail any request already in flight with the
    # old header. Not HttpOnly; see the module docstring.
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86_400,
        path="/",
        httponly=False,
        samesite="strict",
        secure=settings.COOKIE_SECURE,
    )


def clear_session_cookies(response: Response) -> None:
    common = {"httponly": True, "samesite": "strict", "secure": settings.COOKIE_SECURE}
    response.delete_cookie(ACCESS_COOKIE, path="/", **common)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, **common)
    response.delete_cookie(
        CSRF_COOKIE, path="/", httponly=False, samesite="strict", secure=settings.COOKIE_SECURE
    )


def csrf_ok(request: Request) -> bool:
    """The double-submit check: the header must equal the cookie.

    Compared in constant time, and both must be present and non-empty, so a
    request that carries neither cannot pass by matching nothing to nothing.
    """
    header = request.headers.get(CSRF_HEADER, "")
    cookie = request.cookies.get(CSRF_COOKIE, "")
    return bool(header) and bool(cookie) and secrets.compare_digest(header, cookie)

"""The web session on cookies, and rotation that really rotates — B1, F1 part 2.

NFR-SEC-4 and FR-M01-09: the browser's JWTs live in `HttpOnly`,
`SameSite=Strict` cookies, and every state-changing cookie request carries a
double-submit CSRF token. FR-M01-07: every refresh hands back a successor, and
a superseded token presented again is treated as theft.

The unit tests need nothing running. The live ones drive the real API the way
the browser does, so they skip where there is no stack (CI) and run under
`make test`.

**Cookies are carried by hand** in the live tests, not by httpx's cookie jar:
the jar follows the browser rule that a `Secure` cookie is never sent over
plain HTTP, and the stack's API is plain HTTP inside compose. Browsers treat
`http://localhost` as secure, so the console itself is unaffected; doing it by
hand here also lets every attribute be asserted.
"""

from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timezone

import httpx
import pytest
import socketio
from sqlalchemy import select
from starlette.requests import Request
from starlette.responses import Response

from app.auth.cookies import (
    ACCESS_COOKIE,
    CSRF_COOKIE,
    CSRF_HEADER,
    REFRESH_COOKIE,
    REFRESH_COOKIE_PATH,
    clear_session_cookies,
    csrf_ok,
    set_session_cookies,
)
from app.auth.socket_auth import HandshakeRejected, extract_token, handshake_auth
from app.core.config import settings

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
SOCKET_URL = E2E_URL.replace("/api/v1", "")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(f"{SOCKET_URL}/health", timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {SOCKET_URL}")


# ── Unit: the cookies themselves ──────────────────────────────────────────────


def _set_cookies(response: Response) -> dict[str, str]:
    """`name -> the full Set-Cookie line`, lower-cased for attribute checks."""
    out = {}
    for line in response.headers.getlist("set-cookie"):
        out[line.split("=", 1)[0]] = line.lower()
    return out


def _issued() -> dict[str, str]:
    """The Set-Cookie lines a sign-in writes, for placeholder token values."""
    response = Response()
    access, refresh, csrf = "access-value", "refresh-value", "csrf-value"
    set_session_cookies(response, access_token=access, refresh_token=refresh, csrf_token=csrf)
    return _set_cookies(response)


def test_the_tokens_are_httponly_and_strict_and_the_csrf_cookie_is_readable():
    cookies = _issued()

    for name in (ACCESS_COOKIE, REFRESH_COOKIE):
        assert "httponly" in cookies[name], f"{name} must not be readable by script (NFR-SEC-4)"
    for name in (ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE):
        assert "samesite=strict" in cookies[name], name
        assert ("secure" in cookies[name]) is settings.COOKIE_SECURE, name
    # The page must read it after a reload to send the one call that restores
    # the session; see the module docstring of app/auth/cookies.py.
    assert "httponly" not in cookies[CSRF_COOKIE]


def test_the_refresh_cookie_travels_only_to_the_session_endpoints():
    cookies = _issued()
    assert f"path={REFRESH_COOKIE_PATH}" in cookies[REFRESH_COOKIE]
    assert "path=/;" in cookies[ACCESS_COOKIE] or cookies[ACCESS_COOKIE].endswith("path=/")


def test_lifetimes_match_the_tokens():
    cookies = _issued()
    assert f"max-age={settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60}" in cookies[ACCESS_COOKIE]
    assert f"max-age={settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400}" in cookies[REFRESH_COOKIE]


def test_signing_out_expires_all_three_on_the_paths_they_were_set_on():
    response = Response()
    clear_session_cookies(response)
    cookies = _set_cookies(response)
    assert set(cookies) == {ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE}
    for line in cookies.values():
        assert "max-age=0" in line
    assert f"path={REFRESH_COOKIE_PATH}" in cookies[REFRESH_COOKIE]


def test_the_refresh_cookie_path_is_where_the_session_routes_really_are():
    """A path that drifted from the router would silently stop the browser
    sending the refresh cookie, and every session would end at fifteen minutes."""
    from app.main import app

    paths = app.openapi()["paths"]
    assert REFRESH_COOKIE_PATH in paths
    assert f"{REFRESH_COOKIE_PATH}/refresh" in paths


# ── Unit: the CSRF comparison ─────────────────────────────────────────────────


def _request(headers: dict[str, str]) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "method": "POST", "path": "/", "headers": raw})


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({CSRF_HEADER: "t", "cookie": f"{CSRF_COOKIE}=t"}, True),
        ({CSRF_HEADER: "t", "cookie": f"{CSRF_COOKIE}=u"}, False),
        ({"cookie": f"{CSRF_COOKIE}=t"}, False),
        ({CSRF_HEADER: "t"}, False),
        ({CSRF_HEADER: "", "cookie": f"{CSRF_COOKIE}="}, False),
        ({}, False),
    ],
)
def test_the_double_submit_needs_both_and_needs_them_equal(headers, expected):
    assert csrf_ok(_request(headers)) is expected


# ── Unit: which credential a socket handshake presented ───────────────────────


def test_a_payload_token_wins_over_the_cookie():
    auth = handshake_auth({"token": "payload"}, {"HTTP_COOKIE": f"{ACCESS_COOKIE}=cookie"})
    assert extract_token(auth) == "payload"


def test_the_cookie_is_used_when_there_is_no_payload():
    environ = {"HTTP_COOKIE": f"other=1; {ACCESS_COOKIE}=cookie; {CSRF_COOKIE}=c"}
    assert extract_token(handshake_auth(None, environ)) == "cookie"


def test_a_handshake_with_neither_is_still_refused():
    with pytest.raises(HandshakeRejected):
        extract_token(handshake_auth(None, {}))


# ── Live: the browser's flow ──────────────────────────────────────────────────


def _jar(response: httpx.Response) -> dict[str, str]:
    """The cookies a response set, by name, ignoring the ones it expired."""
    jar = {}
    for line in response.headers.get_list("set-cookie"):
        name, _, rest = line.partition("=")
        value = rest.split(";", 1)[0]
        if "max-age=0" not in line.lower() and value not in ("", '""'):
            jar[name] = value
    return jar


def _cookie_header(jar: dict[str, str]) -> dict[str, str]:
    return {"Cookie": "; ".join(f"{k}={v}" for k, v in jar.items())}


async def _sign_in(client: httpx.AsyncClient, who: str = "operator") -> tuple[dict, dict[str, str]]:
    r = await client.post(
        "/auth/session", json={"email": f"{who}@nigraan.example", "password": PASSWORD}
    )
    assert r.status_code == 200, r.text
    return r.json(), _jar(r)


async def _audit_rows(action: str, since: datetime) -> list:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.models.user import AuditLog

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    async with async_sessionmaker(engine, class_=AsyncSession)() as session:
        rows = await session.execute(
            select(AuditLog).where(AuditLog.action == action, AuditLog.ts >= since)
        )
        found = rows.scalars().all()
    await engine.dispose()
    return list(found)


@pytest.fixture
async def client():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=20) as c:
        yield c


@live
async def test_signing_in_sets_the_cookies_and_returns_no_token(client):
    body, jar = await _sign_in(client)
    assert set(jar) == {ACCESS_COOKIE, REFRESH_COOKIE, CSRF_COOKIE}
    assert set(body) == {
        "user",
        "csrf_token",
        "access_expires_at",
        # The session's limits (FR-M01-16/17) and, after a recovery code, how
        # many remain (FR-M01-12); never a token.
        "session_ends_at",
        "idle_expires_at",
        "idle_minutes",
        "recovery_codes_left",
    }
    assert body["user"]["role"] == "OPERATOR"
    assert body["csrf_token"] == jar[CSRF_COOKIE]
    assert jar[ACCESS_COOKIE] not in str(body) and jar[REFRESH_COOKIE] not in str(body)


@live
async def test_the_cookie_alone_authenticates_a_read(client):
    body, jar = await _sign_in(client)
    me = await client.get("/auth/me", headers=_cookie_header(jar))
    assert me.status_code == 200, me.text
    assert me.json()["user_id"] == body["user"]["user_id"]

    session = await client.get("/auth/session", headers=_cookie_header(jar))
    assert session.status_code == 200
    assert session.json()["csrf_token"] == jar[CSRF_COOKIE]


@live
async def test_a_state_change_without_the_csrf_token_is_refused_and_audited(client):
    started = datetime.now(timezone.utc)
    _, jar = await _sign_in(client)
    url = f"/incidents/{uuid.uuid4()}/transitions"

    refused = await client.post(url, json={"to": "VERIFIED"}, headers=_cookie_header(jar))
    assert refused.status_code == 403, refused.text
    assert "CSRF" in refused.json()["detail"]
    assert await _audit_rows("CSRF_REJECTED", started), "FR-M01-03: a refusal is an event"

    wrong = {**_cookie_header(jar), CSRF_HEADER: "not-the-token"}
    assert (await client.post(url, json={"to": "VERIFIED"}, headers=wrong)).status_code == 403

    # With the token the request reaches the handler, which then finds no such
    # incident: past the CSRF check is all this asserts.
    right = {**_cookie_header(jar), CSRF_HEADER: jar[CSRF_COOKIE]}
    assert (await client.post(url, json={"to": "VERIFIED"}, headers=right)).status_code != 403


@live
async def test_a_bearer_request_needs_no_csrf_token(client):
    r = await client.post(
        "/auth/login", json={"email": "operator@nigraan.example", "password": PASSWORD}
    )
    token = r.json()["access_token"]
    url = f"/incidents/{uuid.uuid4()}/transitions"
    reply = await client.post(
        url, json={"to": "VERIFIED"}, headers={"Authorization": f"Bearer {token}"}
    )
    assert reply.status_code != 403, reply.text


@live
async def test_refreshing_the_session_rotates_and_a_quick_replay_gets_the_same_successor(client):
    _, jar = await _sign_in(client)

    no_token = await client.post("/auth/session/refresh", headers=_cookie_header(jar))
    assert no_token.status_code == 403

    headers = {**_cookie_header(jar), CSRF_HEADER: jar[CSRF_COOKIE]}
    rotated = await client.post("/auth/session/refresh", headers=headers)
    assert rotated.status_code == 200, rotated.text
    fresh = {**jar, **_jar(rotated)}
    assert fresh[REFRESH_COOKIE] != jar[REFRESH_COOKIE], "FR-M01-07: rotate on every refresh"

    # B17: the old cookie again a moment later, as when a page reloaded mid-refresh
    # and never stored the answer, or a second tab raced the first. The same
    # successor is sent again, not a new one, and nothing is revoked.
    replay = await client.post("/auth/session/refresh", headers=headers)
    assert replay.status_code == 200, replay.text
    assert _jar(replay)[REFRESH_COOKIE] == fresh[REFRESH_COOKIE], (
        "the same successor, not a second one"
    )
    assert (await client.get("/auth/session", headers=_cookie_header(fresh))).status_code == 200

    # Once the successor is spent, the old cookie is only refused: a resend
    # could otherwise hand out a token that no longer exists.
    fresh_headers = {**_cookie_header(fresh), CSRF_HEADER: fresh[CSRF_COOKIE]}
    newer = await client.post("/auth/session/refresh", headers=fresh_headers)
    assert newer.status_code == 200, newer.text
    assert (await client.post("/auth/session/refresh", headers=headers)).status_code == 401
    newest = {**fresh, **_jar(newer)}
    assert (await client.get("/auth/session", headers=_cookie_header(newest))).status_code == 200


@live
async def test_a_replay_after_the_grace_window_revokes_every_session(client):
    import redis.asyncio as aioredis

    started = datetime.now(timezone.utc)
    body, jar = await _sign_in(client)
    headers = {**_cookie_header(jar), CSRF_HEADER: jar[CSRF_COOKIE]}
    rotated = await client.post("/auth/session/refresh", headers=headers)
    fresh = {**jar, **_jar(rotated)}

    # Age the rotation record past the grace window rather than sleeping
    # through it: the same state a replay a minute later would meet.
    r = aioredis.from_url(settings.REDIS_URL)
    try:
        key = f"refresh_superseded:{jar[REFRESH_COOKIE]}"
        owner, _, successor = (await r.get(key)).decode().split("|")
        assert owner == body["user"]["user_id"] and successor == fresh[REFRESH_COOKIE]
        aged = time.time() - settings.REFRESH_REUSE_GRACE_SECONDS - 60
        await r.set(key, f"{owner}|{aged}|{successor}", keepttl=True)
    finally:
        await r.aclose()

    replay = await client.post("/auth/session/refresh", headers=headers)
    assert replay.status_code == 401
    assert await _audit_rows("REFRESH_TOKEN_REUSE", started)

    fresh_headers = {**_cookie_header(fresh), CSRF_HEADER: fresh[CSRF_COOKIE]}
    assert (await client.post("/auth/session/refresh", headers=fresh_headers)).status_code == 401, (
        "the successor must die with the stolen parent"
    )
    assert (await client.get("/auth/me", headers=_cookie_header(fresh))).status_code == 401


@live
async def test_signing_out_needs_the_token_then_revokes_and_clears(client):
    _, jar = await _sign_in(client)
    assert (await client.delete("/auth/session", headers=_cookie_header(jar))).status_code == 403

    headers = {**_cookie_header(jar), CSRF_HEADER: jar[CSRF_COOKIE]}
    out = await client.delete("/auth/session", headers=headers)
    assert out.status_code == 204
    expired = [line.lower() for line in out.headers.get_list("set-cookie")]
    assert len(expired) == 3 and all("max-age=0" in line for line in expired)

    again = await client.post("/auth/session/refresh", headers=headers)
    assert again.status_code == 401, "the refresh token must be dead after sign-out"


@live
async def test_bearer_refresh_returns_a_successor_that_works_again(client):
    """The regression: `/auth/refresh` used to revoke without issuing, so the
    second refresh failed and every session ended about thirty minutes in."""
    r = await client.post(
        "/auth/login", json={"email": "operator@nigraan.example", "password": PASSWORD}
    )
    first = r.json()["refresh_token"]

    one = await client.post("/auth/refresh", json={"refresh_token": first})
    assert one.status_code == 200, one.text
    second = one.json()["refresh_token"]
    assert second != first

    two = await client.post("/auth/refresh", json={"refresh_token": second})
    assert two.status_code == 200, two.text


@live
async def test_the_socket_handshake_accepts_the_session_cookie(client):
    _, jar = await _sign_in(client)
    sio = socketio.AsyncClient(reconnection=False)
    try:
        await sio.connect(
            SOCKET_URL,
            headers=_cookie_header({ACCESS_COOKIE: jar[ACCESS_COOKIE]}),
            socketio_path="/socket.io",
            transports=["websocket"],
            wait_timeout=10,
        )
        assert sio.connected
    finally:
        await sio.disconnect()

    bare = socketio.AsyncClient(reconnection=False)
    with pytest.raises(socketio.exceptions.ConnectionError):
        await bare.connect(
            SOCKET_URL, socketio_path="/socket.io", transports=["websocket"], wait_timeout=10
        )

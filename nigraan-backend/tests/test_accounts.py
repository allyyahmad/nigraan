"""The administrator's accounts — B2, FR-M13-02, FR-M13-02a, FR-M01-13, FR-M01-18,
FR-M01-19, and the console password reset, FR-M01-05a.

Live against the stack, the way the accounts screen drives it. Each test makes
its own account with a fresh address and removes it at the end through the
database owner: the API itself never deletes an account (FR-M13-02 as
amended), and a test run should leave the estate as it found it.

The per-address budget on `/auth/*` (FR-M01-04) is cleared around each test,
as the rate-limit tests do, because these sign in and out many times.
"""

from __future__ import annotations

import os
import secrets
import subprocess
import sys
import uuid

import httpx
import pytest
import socketio

from app.auth.cookies import CSRF_COOKIE, CSRF_HEADER
from app.core.config import settings
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
SOCKET_URL = E2E_URL.replace("/api/v1", "")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(f"{SOCKET_URL}/health", timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {SOCKET_URL}")
pytestmark = live


@pytest.fixture(autouse=True)
async def _fresh_budget():
    import redis.asyncio as aioredis

    async def clear() -> None:
        r = aioredis.from_url(settings.REDIS_URL)
        async for key in r.scan_iter("ratelimit:auth:*"):
            await r.delete(key)
        await r.aclose()

    await clear()
    yield
    await clear()


@pytest.fixture
async def client():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as c:
        yield c


def _strong() -> str:
    return f"kite-{secrets.token_urlsafe(12)}"


def _jar(response: httpx.Response) -> dict[str, str]:
    jar = {}
    for line in response.headers.get_list("set-cookie"):
        name, _, rest = line.partition("=")
        value = rest.split(";", 1)[0]
        if "max-age=0" not in line.lower() and value not in ("", '""'):
            jar[name] = value
    return jar


def _cookies(jar: dict[str, str], csrf: bool = False) -> dict[str, str]:
    headers = {"Cookie": "; ".join(f"{k}={v}" for k, v in jar.items())}
    if csrf:
        headers[CSRF_HEADER] = jar[CSRF_COOKIE]
    return headers


async def _bearer(client: httpx.AsyncClient, email: str, password: str) -> httpx.Response:
    return await client.post("/auth/login", json={"email": email, "password": password})


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    tokens = await signin.alogin(client, "admin")
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _create(client, admin, role: str = "OPERATOR", **extra) -> tuple[dict, str]:
    password = _strong()
    email = f"Acct-{uuid.uuid4().hex[:10]}@Nigraan.Example"
    r = await client.post(
        "/admin/users",
        headers=admin,
        json={
            "email": email,
            "full_name": "Rabia Test",
            "role": role,
            "password": password,
            **extra,
        },
    )
    assert r.status_code == 201, r.text
    return r.json(), password


async def _ready(client, account: dict, first: str) -> str:
    """Sign in with the first password and choose a new one, as the person
    would at their first sign-in. Returns the new password."""
    r = await client.post("/auth/session", json={"email": account["email"], "password": first})
    assert r.status_code == 200, r.text
    new = _strong()
    changed = await client.post(
        "/auth/session/password",
        headers=_cookies(_jar(r), csrf=True),
        json={"current_password": first, "new_password": new},
    )
    assert changed.status_code == 200, changed.text
    return new


async def _remove(account: dict) -> None:
    """Delete a test's account directly, as the owner: the API never deletes."""
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        settings.OWNER_DATABASE_URL or settings.DATABASE_URL, poolclass=NullPool
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM users WHERE user_id = :id"), {"id": account["user_id"]}
            )
    finally:
        await engine.dispose()


async def test_only_an_administrator_manages_accounts(client):
    assert (await client.get("/admin/users")).status_code == 401
    r = await _bearer(client, "operator@nigraan.example", PASSWORD)
    operator = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.get("/admin/users", headers=operator)).status_code == 403
    listing = await client.get("/admin/users", headers=await _admin(client))
    assert listing.status_code == 200
    assert listing.json()[0]["role"] == "ADMIN", "administrators are listed first"


async def test_a_new_account_meets_the_rules_and_its_address_is_unique(client):
    admin = await _admin(client)
    base = {"full_name": "Rabia Test", "role": "OPERATOR"}
    short = await client.post(
        "/admin/users",
        headers=admin,
        json={**base, "email": "x1@nigraan.example", "password": "short"},
    )
    assert short.status_code == 422 and "12 characters" in short.json()["detail"]
    common = await client.post(
        "/admin/users",
        headers=admin,
        json={**base, "email": "x2@nigraan.example", "password": "Password1234"},
    )
    assert common.status_code == 422 and "commonly used" in common.json()["detail"]

    account, _ = await _create(client, admin)
    try:
        assert account["email"] == account["email"].lower(), "stored in lower case"
        assert account["must_change_password"] is True, "FR-M01-19: an administrator set it"
        again = await client.post(
            "/admin/users",
            headers=admin,
            json={**base, "email": account["email"].upper(), "password": _strong()},
        )
        assert again.status_code == 409
    finally:
        await _remove(account)


async def test_a_password_an_administrator_set_must_be_changed_before_anything_else(client):
    admin = await _admin(client)
    account, first = await _create(client, admin)
    try:
        signed = await client.post(
            "/auth/session", json={"email": account["email"], "password": first}
        )
        assert signed.status_code == 200
        assert signed.json()["user"]["must_change_password"] is True
        jar = _jar(signed)

        # Everything but restoring the session and changing the password is refused.
        blocked = await client.get("/incidents", headers=_cookies(jar))
        assert blocked.status_code == 403 and blocked.json()["detail"] == "Password change required"
        assert (await client.get("/auth/session", headers=_cookies(jar))).status_code == 200

        # So is the live feed.
        token = (await _bearer(client, account["email"], first)).json()["access_token"]
        socket = socketio.AsyncClient(reconnection=False)
        with pytest.raises(socketio.exceptions.ConnectionError):
            await socket.connect(
                SOCKET_URL, auth={"token": token}, socketio_path="/socket.io", wait_timeout=10
            )

        change = "/auth/session/password"
        wrong = await client.post(
            change,
            headers=_cookies(jar, csrf=True),
            json={"current_password": "not-it-at-all", "new_password": _strong()},
        )
        assert wrong.status_code == 400
        weak = await client.post(
            change,
            headers=_cookies(jar, csrf=True),
            json={"current_password": first, "new_password": "short"},
        )
        assert weak.status_code == 422
        same = await client.post(
            change,
            headers=_cookies(jar, csrf=True),
            json={"current_password": first, "new_password": first},
        )
        assert same.status_code == 422 and "different" in same.json()["detail"]

        new = _strong()
        done = await client.post(
            change,
            headers=_cookies(jar, csrf=True),
            json={"current_password": first, "new_password": new},
        )
        assert done.status_code == 200, done.text
        assert done.json()["user"]["must_change_password"] is False
        fresh = _jar(done)
        assert (await client.get("/incidents", headers=_cookies(fresh))).status_code == 200, (
            "the fresh session works at once, not after the revoked second"
        )
        assert (await client.get("/auth/session", headers=_cookies(jar))).status_code == 401, (
            "every other session ended with the change"
        )
        assert (await _bearer(client, account["email"], first)).status_code == 401
        assert (await _bearer(client, account["email"], new)).status_code == 200
    finally:
        await _remove(account)


async def test_a_role_change_ends_the_persons_sessions(client):
    admin = await _admin(client)
    account, first = await _create(client, admin)
    try:
        password = await _ready(client, account, first)
        token = (await _bearer(client, account["email"], password)).json()["access_token"]
        mine = {"Authorization": f"Bearer {token}"}
        assert (await client.get("/auth/me", headers=mine)).status_code == 200
        changed = await client.patch(
            f"/admin/users/{account['user_id']}", headers=admin, json={"role": "SOCIETY_MANAGER"}
        )
        assert changed.status_code == 200 and changed.json()["role"] == "SOCIETY_MANAGER"
        assert (await client.get("/auth/me", headers=mine)).status_code == 401, "FR-M01-13"
    finally:
        await _remove(account)


async def test_a_lock_holds_until_an_administrator_lifts_it(client):
    admin = await _admin(client)
    account, first = await _create(client, admin)
    try:
        password = await _ready(client, account, first)
        locked = await client.post(f"/admin/users/{account['user_id']}/lock", headers=admin)
        assert locked.status_code == 200 and locked.json()["locked_by_admin"] is True
        # The right password, refused as a wrong one would be: a distinct
        # "locked" answer would tell anyone that the account exists (O-29).
        refused = await _bearer(client, account["email"], password)
        assert refused.status_code == 401 and refused.json()["detail"] == "Invalid credentials"
        unlocked = await client.post(f"/admin/users/{account['user_id']}/unlock", headers=admin)
        assert unlocked.json()["locked_by_admin"] is False
        assert (await _bearer(client, account["email"], password)).status_code == 200
    finally:
        await _remove(account)


async def test_a_deactivated_account_cannot_sign_in_and_can_come_back(client):
    admin = await _admin(client)
    account, first = await _create(client, admin)
    password = await _ready(client, account, first)
    off = await client.post(f"/admin/users/{account['user_id']}/deactivate", headers=admin)
    assert off.json()["is_active"] is False
    refused = await _bearer(client, account["email"], password)
    assert refused.status_code == 403 and refused.json()["detail"] == "Account is disabled"
    on = await client.post(f"/admin/users/{account['user_id']}/reactivate", headers=admin)
    assert on.json()["is_active"] is True
    assert (await _bearer(client, account["email"], password)).status_code == 200
    await _remove(account)


async def test_a_reset_password_must_be_changed_again(client):
    admin = await _admin(client)
    account, first = await _create(client, admin)
    try:
        password = await _ready(client, account, first)
        reset_to = _strong()
        reset = await client.post(
            f"/admin/users/{account['user_id']}/password",
            headers=admin,
            json={"password": reset_to},
        )
        assert reset.status_code == 200 and reset.json()["must_change_password"] is True
        assert (await _bearer(client, account["email"], password)).status_code == 401
        again = await client.post(
            "/auth/session", json={"email": account["email"], "password": reset_to}
        )
        assert again.json()["user"]["must_change_password"] is True
    finally:
        await _remove(account)


async def test_an_administrator_cannot_lock_deactivate_demote_or_reset_themselves(client):
    admin = await _admin(client)
    me = (await client.get("/auth/me", headers=admin)).json()["user_id"]
    for action in ("lock", "deactivate"):
        r = await client.post(f"/admin/users/{me}/{action}", headers=admin)
        assert r.status_code == 409 and "your own account" in r.json()["detail"], action
    demote = await client.patch(f"/admin/users/{me}", headers=admin, json={"role": "OPERATOR"})
    assert demote.status_code == 409
    reset = await client.post(
        f"/admin/users/{me}/password", headers=admin, json={"password": _strong()}
    )
    assert reset.status_code == 409
    assert (await client.get("/auth/me", headers=admin)).json()["role"] == "ADMIN"


def _number(badge: str) -> int:
    assert badge.startswith("NG-") and badge[3:].isdigit() and len(badge) >= 7, badge
    return int(badge[3:])


async def test_the_server_numbers_each_account_in_order_and_nobody_changes_it(client):
    """FR-M13-02a: the badge number is the next staff number, role-neutral and
    permanent; the form's preview reads it without taking it."""
    admin = await _admin(client)
    preview = (await client.get("/admin/users/next-badge", headers=admin)).json()["badge_number"]
    assert (await client.get("/admin/users/next-badge", headers=admin)).json()[
        "badge_number"
    ] == preview, "reading the next number does not take it"

    first, _ = await _create(client, admin, badge_number="CHOSEN-1")
    second, _ = await _create(client, admin, role="FIELD_GUARD")
    try:
        # At least the preview: a test running alongside may take one first.
        assert _number(first["badge_number"]) >= _number(preview)
        assert first["badge_number"] != "CHOSEN-1", "the server assigns it"
        assert _number(second["badge_number"]) > _number(first["badge_number"])

        edited = await client.patch(
            f"/admin/users/{first['user_id']}",
            headers=admin,
            json={"badge_number": "CHOSEN-2", "role": "SOCIETY_MANAGER"},
        )
        assert edited.status_code == 200, edited.text
        assert edited.json()["badge_number"] == first["badge_number"], "a role change keeps it"
    finally:
        await _remove(first)
        await _remove(second)


def _console(module: str, email: str) -> subprocess.CompletedProcess[str]:
    """A console command as it is run on the server: a process of its own, so
    its database pool and event loop are its own too."""
    return subprocess.run(  # noqa: S603 — this interpreter, a module the test names
        [sys.executable, "-m", module, email],
        capture_output=True,
        text=True,
        timeout=60,
    )


async def test_the_console_resets_a_forgotten_password(client):
    """FR-M01-05a: from the server, with no sign-in; the temporary password
    must be replaced, and a lock goes with the old one."""
    admin = await _admin(client)
    account, first = await _create(client, admin)
    try:
        await _ready(client, account, first)
        await client.post(f"/admin/users/{account['user_id']}/lock", headers=admin)

        done = _console("app.reset_password", account["email"].upper())
        assert done.returncode == 0, done.stderr
        temporary = done.stdout.split("\n\n")[1].strip()
        assert len(temporary) == 19 and temporary.count("-") == 3, temporary

        r = await client.post(
            "/auth/session", json={"email": account["email"], "password": temporary}
        )
        assert r.status_code == 200, r.text
        assert r.json()["user"]["must_change_password"] is True
    finally:
        await _remove(account)


def test_a_temporary_password_reads_unambiguously_and_has_a_digit():
    from app.auth.password_policy import password_problem
    from app.reset_password import DIGITS, temporary_password

    for _ in range(200):
        p = temporary_password()
        groups = p.split("-")
        assert [len(g) for g in groups] == [4, 4, 4, 4]
        assert not set(p) & set("01ilo")
        assert set(p) & set(DIGITS)
        assert password_problem(p) is None


async def test_the_console_commands_clear_the_failure_count():
    """FR-M01-05: the console unlock clears the Redis failure count as well as
    the columns, or the next typo locks the account again. Both commands once
    passed a `redis_client` imported before `init_redis()` bound it, which was
    None, so the count survived."""
    import redis.asyncio as aioredis

    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        account, _ = await _create(client, await _admin(client))
    key = f"authfail:{account['user_id']}"
    r = aioredis.from_url(settings.REDIS_URL)
    try:
        for command in ("app.unlock", "app.reset_password"):
            await r.set(key, 3, ex=600)
            done = _console(command, account["email"])
            assert done.returncode == 0, done.stderr
            assert not await r.exists(key), command
    finally:
        await r.aclose()
        await _remove(account)

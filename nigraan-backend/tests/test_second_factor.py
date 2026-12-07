"""The second factor — FR-M01-12 (SRS v2.6), B20.

The code itself against RFC 6238's published vectors, then the sign-in live
against the stack: the password alone opens nothing for an administrator or
security command; enrolment gives recovery codes once; a code works once; wrong
codes run out; and an authenticator can be reset by another administrator or
from the console.

The wrong-code tests use an account made for the test, never the development
administrator: running out of attempts locks codes for ten minutes, and every
other live test signs in as that administrator.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid

import httpx
import pytest

from app.auth import totp
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


# ── The code (no stack needed) ────────────────────────────────────────────────

RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # noqa: S105 — "12345678901234567890", RFC 6238 App. B


@pytest.mark.parametrize(
    ("at", "expected"),
    [(59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (2000000000, "279037")],
)
def test_codes_match_the_rfc_vectors(at, expected):
    """RFC 6238 Appendix B's SHA-1 column, last six digits."""
    assert totp.code_at(RFC_SECRET, totp.counter_now(at)) == expected


def test_a_code_from_a_period_either_side_is_accepted_and_no_further():
    now = 1_800_000_000
    counter = totp.counter_now(now)
    for offset, accepted in ((-2, False), (-1, True), (0, True), (1, True), (2, False)):
        code = totp.code_at(RFC_SECRET, counter + offset)
        assert (totp.match(RFC_SECRET, code, now) is not None) is accepted, offset


def test_recovery_codes_are_unambiguous_and_hashed_alike_however_typed():
    codes = totp.new_recovery_codes()
    assert len(set(codes)) == totp.RECOVERY_COUNT
    for code in codes:
        assert not set(code) & set("01ilo")
        assert totp.looks_like_recovery_code(code)
        assert totp.recovery_hash(code.upper().replace("-", " ")) == totp.recovery_hash(code)


# ── Live ──────────────────────────────────────────────────────────────────────


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {E2E_URL}")


@pytest.fixture(autouse=True)
async def _fresh_budget():
    """A clean sign-in budget for the live tests. Without the stack there is no
    Redis to clear, and the code-arithmetic tests above need none: CI runs
    them with no services at all."""
    if not STACK_UP:
        yield
        return

    import redis.asyncio as aioredis

    from app.core.config import settings

    async def clear() -> None:
        r = aioredis.from_url(settings.REDIS_URL)
        async for key in r.scan_iter("ratelimit:auth:*"):
            await r.delete(key)
        await r.aclose()

    await clear()
    yield
    await clear()


def _jar(response: httpx.Response, jar: dict[str, str] | None = None) -> dict[str, str]:
    """Cookies by hand: they are `Secure`, and the test reaches the API over
    plain HTTP on the compose network, where httpx would not send them."""
    out = dict(jar or {})
    for line in response.headers.get_list("set-cookie"):
        name, _, rest = line.partition("=")
        value = rest.split(";", 1)[0]
        if "max-age=0" in line.lower() or value in ("", '""'):
            out.pop(name, None)
        else:
            out[name] = value
    return out


def _headers(jar: dict[str, str], csrf: bool = False) -> dict[str, str]:
    headers = {"Cookie": "; ".join(f"{k}={v}" for k, v in jar.items())}
    if csrf:
        headers["X-CSRF-Token"] = jar["nigraan_csrf"]
    return headers


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    return {"Authorization": f"Bearer {(await signin.alogin(client, 'admin'))['access_token']}"}


async def _new_command_account(client: httpx.AsyncClient) -> tuple[dict, str]:
    password = f"kite-{uuid.uuid4().hex[:12]}"
    r = await client.post(
        "/admin/users",
        headers=await _admin(client),
        json={
            "email": f"totp-{uuid.uuid4().hex[:10]}@nigraan.example",
            "full_name": "Kamran Test",
            "role": "SECURITY_COMMAND",
            "password": password,
        },
    )
    assert r.status_code == 201, r.text
    return r.json(), password


async def _remove(account: dict) -> None:
    from tests.test_accounts import _remove as remove

    await remove(account)


async def _enrol(
    client: httpx.AsyncClient, email: str, password: str
) -> tuple[str, dict, dict, str]:
    """Sign in and set the authenticator up; returns the secret, the cookie
    jar of the new session, the enrolment's answer, and the code it used."""
    r = await client.post("/auth/session", json={"email": email, "password": password})
    assert r.status_code == 200 and r.json()["step"] == "enrol", r.text
    jar = _jar(r)
    started = await client.post("/auth/session/enrol", headers=_headers(jar))
    assert started.status_code == 200, started.text
    secret = started.json()["secret"]
    assert started.json()["otpauth_uri"].startswith("otpauth://totp/Nigraan:")
    used = totp.code_at(secret, totp.counter_now())
    done = await client.post(
        "/auth/session/enrol/confirm", headers=_headers(jar), json={"code": used}
    )
    assert done.status_code == 200, done.text
    return secret, _jar(done, jar), done.json(), used


@live
async def test_the_password_alone_opens_nothing_for_the_administrator():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        r = await client.post(
            "/auth/session", json={"email": "admin@nigraan.example", "password": signin.PASSWORD}
        )
        assert r.status_code == 200
        assert r.json() == {"step": "code", "full_name": "Sana Malik"}
        jar = _jar(r)
        assert "nigraan_access" not in jar and "nigraan_refresh" not in jar
        pending = jar["nigraan_pending"]

        # The half-finished sign-in's token is no access token, by either door.
        assert (
            await client.get("/auth/me", headers={"Authorization": f"Bearer {pending}"})
        ).status_code == 401
        assert (
            await client.get("/auth/me", headers={"Cookie": f"nigraan_access={pending}"})
        ).status_code == 401
        # Nor does it open the other step.
        assert (await client.post("/auth/session/enrol", headers=_headers(jar))).status_code == 401

        bearer = await client.post(
            "/auth/login", json={"email": "admin@nigraan.example", "password": signin.PASSWORD}
        )
        assert bearer.status_code == 401 and bearer.json()["detail"] == "Second factor required"


@live
async def test_enrolment_recovery_codes_and_a_code_that_works_once():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        account, password = await _new_command_account(client)
        try:
            _secret, _cookies, done, used = await _enrol(client, account["email"], password)
            codes = done["recovery_codes"]
            assert len(codes) == 10
            assert done["session"]["user"]["totp_enabled"] is True
            assert done["session"]["idle_minutes"] == 15, "command is a desk role (FR-M01-17)"

            # A fresh sign-in now asks for a code, and the code just used at
            # enrolment is refused: a code works once.
            again = await client.post(
                "/auth/session", json={"email": account["email"], "password": password}
            )
            assert again.json()["step"] == "code"
            jar2 = _jar(again)
            reused = await client.post(
                "/auth/session/code", headers=_headers(jar2), json={"code": used}
            )
            assert reused.status_code == 401 and "already used" in reused.json()["detail"]

            # A recovery code instead, once.
            ok = await client.post(
                "/auth/session/code", headers=_headers(jar2), json={"code": codes[0]}
            )
            assert ok.status_code == 200, ok.text
            assert ok.json()["recovery_codes_left"] == 9
            third = await client.post(
                "/auth/session", json={"email": account["email"], "password": password}
            )
            spent = await client.post(
                "/auth/session/code", headers=_headers(_jar(third)), json={"code": codes[0]}
            )
            assert spent.status_code == 401
        finally:
            await _remove(account)


@live
async def test_wrong_codes_run_out():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        account, password = await _new_command_account(client)
        try:
            await _enrol(client, account["email"], password)
            r = await client.post(
                "/auth/session", json={"email": account["email"], "password": password}
            )
            jar = _jar(r)
            # The count of tries left comes with the last refusals only.
            for expected in (None, None, "2", "1", "0"):
                wrong = await client.post(
                    "/auth/session/code", headers=_headers(jar), json={"code": "000000"}
                )
                assert wrong.status_code == 401
                assert wrong.headers.get("x-code-tries-left") == expected
            after = await client.post(
                "/auth/session/code", headers=_headers(jar), json={"code": "000000"}
            )
            assert after.status_code == 429 and "Too many wrong codes" in after.json()["detail"]
        finally:
            await _remove(account)


@live
async def test_an_administrator_resets_someone_elses_authenticator_but_not_their_own():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        admin = await _admin(client)
        account, password = await _new_command_account(client)
        try:
            await _enrol(client, account["email"], password)
            reset = await client.post(
                f"/admin/users/{account['user_id']}/totp/reset", headers=admin
            )
            assert reset.status_code == 200 and reset.json()["totp_enabled"] is False
            r = await client.post(
                "/auth/session", json={"email": account["email"], "password": password}
            )
            assert r.json()["step"] == "enrol", "the next sign-in sets a new one up"

            me = (await client.get("/auth/me", headers=admin)).json()["user_id"]
            own = await client.post(f"/admin/users/{me}/totp/reset", headers=admin)
            assert own.status_code == 409
        finally:
            await _remove(account)


def _console(module: str, email: str) -> subprocess.CompletedProcess[str]:
    """A console command as the server runs it: a process of its own."""
    return subprocess.run(  # noqa: S603 — this interpreter, a module the test names
        [sys.executable, "-m", module, email], capture_output=True, text=True, timeout=60
    )


@live
async def test_the_console_resets_an_authenticator():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        account, password = await _new_command_account(client)
        try:
            await _enrol(client, account["email"], password)
            done = _console("app.reset_totp", account["email"])
            assert done.returncode == 0, done.stderr
            r = await client.post(
                "/auth/session", json={"email": account["email"], "password": password}
            )
            assert r.json()["step"] == "enrol"
        finally:
            await _remove(account)

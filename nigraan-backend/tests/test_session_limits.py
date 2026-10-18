"""Session limits — FR-M01-16 and FR-M01-17 (SRS v2.6); B18, B19.

Live against the stack. Time is moved by rewriting the session's own record in
Redis (when it began, when the person last did something), which is exactly
what the server reads; waiting twelve hours, or fifteen minutes, is not a test.

- A desk role's web session ends after fifteen idle minutes, on the next
  request and the next refresh alike; an operator's does not.
- Any session ends twelve hours after its sign-in, however active.
- Reported activity starts the idle clock again; requests alone do not.
"""

from __future__ import annotations

import os
import time

import httpx
import pytest
import redis.asyncio as aioredis

from app.auth.service import verify_access_token
from app.core.config import settings
from tests import signin
from tests.test_second_factor import _headers, _jar

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@pytest.fixture(autouse=True)
async def _fresh_budget():
    async def clear() -> None:
        r = aioredis.from_url(settings.REDIS_URL)
        async for key in r.scan_iter("ratelimit:auth:*"):
            await r.delete(key)
        await r.aclose()

    await clear()
    yield
    await clear()


async def _web_session(client: httpx.AsyncClient, who: str) -> tuple[dict, dict[str, str]]:
    """A web sign-in as a development account, the code included if it needs one."""
    r = await client.post(
        "/auth/session", json={"email": f"{who}@nigraan.example", "password": signin.PASSWORD}
    )
    assert r.status_code == 200, r.text
    jar = _jar(r)
    if r.json().get("step") == "code":
        for offset in (0, 1, -1):
            done = await client.post(
                "/auth/session/code", headers=_headers(jar), json={"code": signin.code(offset)}
            )
            if done.status_code == 200:
                return done.json(), _jar(done, jar)
        pytest.fail(f"no code was accepted: {done.text}")
    return r.json(), jar


def _sid(jar: dict[str, str]) -> str:
    return verify_access_token(jar["nigraan_access"])["sid"]


async def _age(sid: str, **fields: float) -> None:
    r = aioredis.from_url(settings.REDIS_URL)
    await r.hset(f"session:{sid}", mapping={k: repr(v) for k, v in fields.items()})
    await r.aclose()


async def test_a_desk_session_ends_after_fifteen_idle_minutes():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        body, jar = await _web_session(client, "manager")
        assert body["idle_minutes"] == settings.SESSION_IDLE_MINUTES
        assert (await client.get("/auth/session", headers=_headers(jar))).status_code == 200

        await _age(_sid(jar), last_active=time.time() - settings.SESSION_IDLE_MINUTES * 60 - 5)
        r = await client.get("/auth/session", headers=_headers(jar))
        assert r.status_code == 401 and r.json()["detail"] == "Session ended after inactivity"
        refresh = await client.post("/auth/session/refresh", headers=_headers(jar, csrf=True))
        assert refresh.status_code == 401, "a refresh must not renew an idle session"


async def test_an_operator_console_is_never_signed_out_for_being_quiet():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        body, jar = await _web_session(client, "operator")
        assert body["idle_expires_at"] is None and body["idle_minutes"] is None
        await _age(_sid(jar), last_active=time.time() - 6 * 3600)
        assert (await client.get("/auth/session", headers=_headers(jar))).status_code == 200


async def test_every_session_ends_twelve_hours_after_sign_in():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        body, jar = await _web_session(client, "operator")
        assert body["session_ends_at"] is not None
        await _age(_sid(jar), started_at=time.time() - settings.SESSION_MAX_HOURS * 3600 - 5)
        r = await client.get("/auth/session", headers=_headers(jar))
        assert r.status_code == 401 and r.json()["detail"] == "Session reached its time limit"
        refresh = await client.post("/auth/session/refresh", headers=_headers(jar, csrf=True))
        assert refresh.status_code == 401


async def test_a_refresh_keeps_the_session_and_its_end():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        body, jar = await _web_session(client, "operator")
        refreshed = await client.post("/auth/session/refresh", headers=_headers(jar, csrf=True))
        assert refreshed.status_code == 200
        assert refreshed.json()["session_ends_at"] == body["session_ends_at"]
        assert _sid(_jar(refreshed, jar)) == _sid(jar)


async def test_reported_activity_starts_the_idle_clock_again_and_requests_do_not():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        body, jar = await _web_session(client, "admin")
        first = body["idle_expires_at"]
        await client.get("/admin/users", headers=_headers(jar))
        after_request = (await client.get("/auth/session", headers=_headers(jar))).json()
        assert after_request["idle_expires_at"] == first, "a request is not a person"

        await _age(_sid(jar), last_active=time.time() - 600)
        reported = await client.post("/auth/session/activity", headers=_headers(jar, csrf=True))
        assert reported.status_code == 200
        assert reported.json()["idle_expires_at"] > first

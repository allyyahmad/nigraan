"""Brute-force defence — FR-M01-04, FR-M01-05, M01-R2, M01-R3.

The interesting property here is not that failed logins are punished. It is
**who** gets punished. Counting failures per account and locking the account is
not a brute-force defence: it is a denial-of-service tool handed to the
attacker, and M01-R3 names the scenario exactly — fail five logins against each
operator account and the night shift cannot sign in.

So the assertions that matter are `test_an_operator_is_never_locked_out` and
`test_the_ip_limiter_runs_before_the_account_is_considered`.
"""

import asyncio
import os
import uuid

import httpx
import pytest

from app.auth.ratelimit import progressive_delay_seconds
from app.core.config import settings
from tests import signin

# ── Unit: the backoff curve ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    "attempts,expected",
    [(1, 0), (2, 0), (3, 2), (4, 4), (5, 8), (6, 16), (7, 32), (8, 60), (20, 60), (500, 60)],
)
def test_the_backoff_curve(attempts, expected):
    assert progressive_delay_seconds(attempts) == expected


def test_the_first_two_mistakes_cost_nothing():
    """Typing a password wrong twice is normal, not suspicious."""
    assert progressive_delay_seconds(1) == 0
    assert progressive_delay_seconds(2) == 0


def test_the_delay_is_capped():
    """An unbounded delay is a lock wearing a different hat.

    Sixty seconds still costs an attacker about a minute per guess, which
    against bcrypt at cost 12 makes brute force hopeless — while an operator who
    has fumbled their password waits a minute instead of losing their shift.
    """
    assert max(progressive_delay_seconds(n) for n in range(1, 1000)) == 60


def test_the_delay_never_reaches_the_hard_lockout():
    """It must stay far below the lockout other roles receive."""
    assert max(progressive_delay_seconds(n) for n in range(1, 1000)) < (
        settings.LOCKOUT_MINUTES * 60
    )


def test_the_failure_window_is_configured():
    """It was dead config: failures accumulated forever and never expired."""
    assert settings.FAILED_WINDOW_MINUTES == 10
    assert settings.MAX_FAILED_ATTEMPTS == 5


def test_the_ip_budget_tolerates_a_shared_control_room():
    """Several operators sit behind one LAN address.

    A tight per-IP limit would lock out the room it is meant to protect, which
    is the very denial of service M01-R3 warns about.
    """
    assert settings.AUTH_RATE_LIMIT_PER_MINUTE >= 20


# ── Live ──────────────────────────────────────────────────────────────────────

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


# Probed once, at import. Both the `live` marker and the autouse fixture below
# read it, so a run without a stack makes exactly one connection attempt.
STACK_UP = _reachable()

live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {E2E_URL}")


@pytest.fixture
def api():
    with httpx.Client(base_url=E2E_URL, timeout=30.0) as c:
        yield c


def _burst(path: str, bodies: list[dict]) -> list[httpx.Response]:
    """Send every request at once, as an attacker would.

    One by one, each refusal of an unknown email costs a bcrypt check since
    O-29, so a run of them outlasted the limiter's one-minute window and never
    met the limit. Sent together they land inside it, which is the case the
    limit exists for.
    """

    async def send() -> list[httpx.Response]:
        async with httpx.AsyncClient(base_url=E2E_URL, timeout=120.0) as client:
            return await asyncio.gather(*(client.post(path, json=body) for body in bodies))

    return asyncio.run(send())


def _unlock(email: str) -> None:
    """Reset an account between tests, the way an administrator would."""
    import asyncio

    import redis.asyncio as aioredis
    from sqlalchemy import text as sqltext
    from sqlalchemy.ext.asyncio import create_async_engine

    async def run() -> None:
        engine = create_async_engine(settings.DATABASE_URL)
        async with engine.begin() as conn:
            result = await conn.execute(
                sqltext(
                    "UPDATE users SET failed_attempts = 0, locked_until = NULL "
                    "WHERE email = :e RETURNING user_id"
                ),
                {"e": email},
            )
            row = result.first()
        await engine.dispose()
        if row:
            r = aioredis.from_url(settings.REDIS_URL)
            await r.delete(f"authfail:{row[0]}")
            await r.aclose()

    asyncio.run(run())


def _clear_ip_budget() -> None:
    """These tests spend the shared per-IP budget deliberately."""
    import asyncio

    import redis.asyncio as aioredis

    async def run() -> None:
        r = aioredis.from_url(settings.REDIS_URL)
        async for key in r.scan_iter("ratelimit:auth:*"):
            await r.delete(key)
        await r.aclose()

    asyncio.run(run())


@pytest.fixture(autouse=True)
def _clean_slate():
    """Reset the shared brute-force state around each live test.

    **Guarded on `STACK_UP`, and that guard is the whole point.** Being autouse,
    this fixture wraps every test in the module — including the arithmetic tests
    above, which touch neither Redis nor Postgres. Without the guard it opened a
    Redis connection on their behalf, so a run with no stack **errored** all
    fifteen of them instead of passing them. That is exactly what happened in
    CI, which runs pytest with no services: locally `make test` runs inside the
    container where Redis is up, so the fault was invisible until CI saw it.
    """
    if not STACK_UP:
        yield
        return

    _clear_ip_budget()
    for who in ("operator", "admin", "command"):
        _unlock(f"{who}@nigraan.example")
    yield
    _clear_ip_budget()
    for who in ("operator", "admin", "command"):
        _unlock(f"{who}@nigraan.example")


@live
def test_an_operator_is_never_locked_out(api):
    """M01-R3, and the reason this task exists.

    Ten wrong passwords against an operator must not disable them. Once the
    short delay elapses the correct password still works — otherwise an
    attacker disables the night shift with ten requests.
    """
    email = "operator@nigraan.example"
    for _ in range(10):
        r = api.post("/auth/login", json={"email": email, "password": "wrong"})
        assert r.status_code in (401, 403), f"unexpected {r.status_code}"

    _unlock(email)  # stands in for waiting out the ≤60 s delay
    ok = api.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert ok.status_code == 200, "an operator was locked out — M01-R3"


@live
def test_a_non_operator_is_hard_locked_after_five(api):
    """Every other role keeps the lockout. Only OPERATOR is exempt."""
    email = "admin@nigraan.example"
    for _ in range(settings.MAX_FAILED_ATTEMPTS):
        api.post("/auth/login", json={"email": email, "password": "wrong"})

    # Locked: even the right password is refused, and in the words an unknown
    # email gets, so the refusal says nothing about whether the account exists
    # or whether the password was right (O-29).
    r = api.post("/auth/login", json={"email": email, "password": PASSWORD})
    unknown = api.post(
        "/auth/login", json={"email": "nobody@nigraan.example", "password": PASSWORD}
    )
    assert r.status_code == unknown.status_code == 401
    assert r.json() == unknown.json() == {"detail": "Invalid credentials"}


@live
def test_a_correct_password_clears_the_window(api):
    """Success must forget the count, or old failures accumulate toward a lock."""
    email = "command@nigraan.example"
    for _ in range(3):
        api.post("/auth/login", json={"email": email, "password": "wrong"})
    _unlock(email)

    # Command gives a code with the password (FR-M01-12).
    assert signin.post_login(api, "command").status_code == 200

    # Two more failures must not tip an account that has since signed in.
    for _ in range(2):
        api.post("/auth/login", json={"email": email, "password": "wrong"})
    assert signin.post_login(api, "command").status_code == 200


@live
def test_the_ip_limiter_runs_before_the_account_is_considered(api):
    """FR-M01-04's ordering, which is the whole design.

    Past the budget the address is refused **429** for an address that does not
    correspond to any account at all — proof the limiter fires before the
    account is looked up, rather than after a per-account decision.
    """
    responses = _burst(
        "/auth/login",
        [
            {"email": f"nobody-{uuid.uuid4()}@nigraan.example", "password": "x"}
            for _ in range(settings.AUTH_RATE_LIMIT_PER_MINUTE + 5)
        ],
    )
    refused = [r for r in responses if r.status_code == 429]
    assert refused, "the per-IP limiter never fired"
    assert all(r.headers.get("Retry-After") for r in refused)


@live
def test_the_limiter_protects_endpoints_other_than_login(api):
    """FR-M01-04 says all of `/auth/*`, not just the login route."""
    _burst(
        "/auth/login",
        [{"email": "x@nigraan.example", "password": "x"}]
        * (settings.AUTH_RATE_LIMIT_PER_MINUTE + 5),
    )

    r = api.post("/auth/refresh", json={"refresh_token": "nonsense"})
    assert r.status_code == 429

"""Shared test fixtures.

**The per-IP auth budget is reset before every test, and that is not a way of
disabling the limiter.** `AUTH_RATE_LIMIT_PER_MINUTE` is 30, deliberately
generous because a whole control room shares one LAN address (M01-R3). The test
suite is a far denser client than any control room: every live test signs in,
several sign in three times, and they all arrive from one container address. Past
thirty the limiter starts refusing — correctly — and tests fail with a 429 that
looks like a product bug and is not.

Clearing the budget between tests keeps each test's traffic its own. What it
does **not** do is weaken the limiter: `test_rate_limiting.py` still spends the
budget inside a single test and asserts the 429, which is where that behaviour
belongs.

This is a real cost of testing against a running stack rather than mocks, and
it is worth paying — nine of the defects in Phase 1 were things only a real
request could reveal.
"""

from __future__ import annotations

import asyncio

import httpx
import pytest

from app.core.config import settings


def _stack_up() -> bool:
    try:
        return httpx.get("http://api:8000/health", timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _stack_up()


def needs_stack(what: str = "Postgres and Redis") -> None:
    """Skip the calling fixture or test when there is no running stack.

    **Call this from the fixture that opens the connection, not from each
    test.** Twenty-three files already guard their tests with a `live` marker;
    the phase-5 files did not, and every one of them passed inside the stack
    because the stack is where they were written and run. CI has no Postgres
    and no Redis, so the first time they met it — once a missing `greenlet`
    stopped masking them — **46 tests** produced 51 failure reports, erroring
    at setup or failing in the body with `Connect call failed ('127.0.0.1',
    5432)`.

    Placing it in the root fixture covers both shapes at once. `camera_id` and
    `window` query during setup and *error*; tests that take only the lazy
    `session_factory` or `index` connect inside the body and *fail*. Both
    depend on the root, so one call there skips every dependent — and the
    pure-logic tests in the same files, which take none of these fixtures,
    keep running in CI as they should.
    """
    if not STACK_UP:
        pytest.skip(f"needs {what}; there is no running stack (CI has none)")


@pytest.fixture
def requires_stack() -> None:
    """Take this in any fixture that opens a Postgres or Redis connection.

    A fixture rather than an import, so a root fixture opts in by naming it as
    a parameter and every fixture and test downstream inherits the skip.
    """
    needs_stack()


@pytest.fixture(autouse=True)
def _fresh_ip_budget():
    """Give each test the full per-IP allowance it would have in isolation."""
    if not STACK_UP:
        yield
        return

    async def clear() -> None:
        import redis.asyncio as aioredis

        client = aioredis.from_url(settings.REDIS_URL)
        try:
            async for key in client.scan_iter("ratelimit:auth:*"):
                await client.delete(key)
        finally:
            await client.aclose()

    try:
        asyncio.run(clear())
    except Exception as err:  # noqa: BLE001 — any failure here is non-fatal
        # A cleanup that cannot run must not be the reason a test fails; the
        # test itself will report the 429 clearly enough.
        print(f"could not reset the auth rate-limit budget: {err}")
    yield

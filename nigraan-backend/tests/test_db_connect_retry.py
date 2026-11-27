"""A reset new connection is retried; a database that is really down still fails.

Docker Desktop's Windows port forwarding resets some brand-new connections under load
("WinError 64"). `pool_pre_ping` cannot help those, and without a retry they reached
the user as a 500 on sign-in.
"""

from __future__ import annotations

import asyncpg
import pytest

from app.db import session


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def instant(_seconds):
        return None

    monkeypatch.setattr(session.asyncio, "sleep", instant)


def scripted(monkeypatch, outcomes: list):
    """Make `asyncpg.connect` return or raise each outcome in turn; count the calls."""
    calls = {"n": 0}

    async def fake_connect(dsn, timeout=None):
        outcome = outcomes[calls["n"]]
        calls["n"] += 1
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(session.asyncpg, "connect", fake_connect)
    return calls


async def test_a_reset_connection_is_retried_and_then_succeeds(monkeypatch):
    sentinel = object()
    calls = scripted(
        monkeypatch,
        [ConnectionResetError(64, "network name no longer available"), sentinel],
    )
    connect = session._retrying_connect("postgresql+asyncpg://u:p@localhost:5432/db")
    assert await connect() is sentinel
    assert calls["n"] == 2


async def test_the_first_success_costs_one_attempt(monkeypatch):
    sentinel = object()
    calls = scripted(monkeypatch, [sentinel])
    assert await session._retrying_connect("postgresql+asyncpg://u:p@h/db")() is sentinel
    assert calls["n"] == 1


async def test_a_database_that_is_really_down_still_fails_with_its_error(monkeypatch):
    down = [ConnectionRefusedError("refused")] * session.CONNECT_ATTEMPTS
    calls = scripted(monkeypatch, down)
    with pytest.raises(ConnectionRefusedError):
        await session._retrying_connect("postgresql+asyncpg://u:p@h/db")()
    assert calls["n"] == session.CONNECT_ATTEMPTS


async def test_a_wrong_password_is_not_retried(monkeypatch):
    """Retrying an authentication failure would only lock the account out faster."""
    calls = scripted(monkeypatch, [asyncpg.InvalidPasswordError("bad password")] * 3)
    with pytest.raises(asyncpg.InvalidPasswordError):
        await session._retrying_connect("postgresql+asyncpg://u:p@h/db")()
    assert calls["n"] == 1


def test_the_driver_prefix_is_removed_from_the_dsn(monkeypatch):
    seen = {}

    async def fake_connect(dsn, timeout=None):
        seen["dsn"] = dsn
        return object()

    monkeypatch.setattr(session.asyncpg, "connect", fake_connect)
    import asyncio

    asyncio.run(session._retrying_connect("postgresql+asyncpg://u:p@h:5/db")())
    assert seen["dsn"] == "postgresql://u:p@h:5/db"

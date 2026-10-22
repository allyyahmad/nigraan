"""Immediate session revocation — FR-M01-13, FR-M01-15, D20, task 2.10.

Before this, "revoked" meant *"will stop working within fifteen minutes, and the
live feed stays open indefinitely"*. The tests that matter are therefore the
ones that check the **old** token and the **open socket**, not the ones that
check a flag was set:

- `test_a_revoked_token_is_refused_immediately`
- `test_revocation_closes_an_open_socket`

Everything else supports those two.
"""

from __future__ import annotations

import asyncio
import os
import time
import uuid

import httpx
import pytest
import redis.asyncio as aioredis
import socketio
from sqlalchemy import text as sqltext
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.revocation import (
    REVOKE_CHANNEL,
    index_refresh_token,
    is_token_revoked,
    mark_revoked,
    revoke_refresh_tokens,
    revoke_sessions,
    unindex_refresh_token,
)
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


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {SOCKET_URL}")


# ── Unit: the epoch check ─────────────────────────────────────────────────────


def test_the_revocation_channel_is_named():
    """Both halves — publisher and listener — must agree on one string."""
    assert REVOKE_CHANNEL == "session:revoked"


@pytest.fixture
async def redis():
    client = aioredis.from_url(settings.REDIS_URL)
    yield client
    await client.aclose()


@live
async def test_a_token_issued_before_revocation_is_refused(redis):
    uid = uuid.uuid4()
    before = {"sub": str(uid), "iat": int(time.time()) - 10}
    assert await is_token_revoked(redis, before) is False

    await mark_revoked(redis, uid)
    assert await is_token_revoked(redis, before) is True
    await redis.delete(f"revoked:{uid}")


@live
async def test_a_token_issued_after_revocation_is_accepted(redis):
    """Revocation must not lock the account out of ever signing in again."""
    uid = uuid.uuid4()
    await mark_revoked(redis, uid)
    after = {"sub": str(uid), "iat": int(time.time()) + 5}
    assert await is_token_revoked(redis, after) is False
    await redis.delete(f"revoked:{uid}")


@live
async def test_a_token_with_no_iat_is_treated_as_revoked(redis):
    """Otherwise the check is bypassable by anything able to mint a token —
    just omit the claim. Every token this system issues carries `iat`."""
    uid = uuid.uuid4()
    await mark_revoked(redis, uid)
    assert await is_token_revoked(redis, {"sub": str(uid)}) is True
    await redis.delete(f"revoked:{uid}")


@live
async def test_an_unrevoked_user_costs_one_lookup_and_passes(redis):
    uid = uuid.uuid4()
    assert await is_token_revoked(redis, {"sub": str(uid), "iat": 1}) is False


@live
async def test_the_epoch_key_expires(redis):
    """A blacklist nothing prunes is a slow leak. Past the access-token
    lifetime the key can only refuse tokens that already expired."""
    uid = uuid.uuid4()
    await mark_revoked(redis, uid)
    ttl = await redis.ttl(f"revoked:{uid}")
    assert 0 < ttl <= settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60 + 60
    await redis.delete(f"revoked:{uid}")


# ── Refresh tokens ────────────────────────────────────────────────────────────


@live
async def test_every_refresh_token_for_a_user_is_deleted(redis):
    uid = uuid.uuid4()
    tokens = [f"tok-{uuid.uuid4()}" for _ in range(3)]
    for token in tokens:
        await redis.setex(f"refresh:{token}", 600, str(uid))
        await index_refresh_token(redis, uid, token)

    assert await revoke_refresh_tokens(redis, uid) == 3
    for token in tokens:
        assert await redis.get(f"refresh:{token}") is None
    assert await redis.smembers(f"user_refresh:{uid}") == set()


@live
async def test_revoking_a_user_with_no_tokens_is_a_no_op(redis):
    assert await revoke_refresh_tokens(redis, uuid.uuid4()) == 0


@live
async def test_rotation_does_not_leak_index_entries(redis):
    """A rotating client would otherwise leave one dead name per refresh,
    forever, in a set that only ever grows."""
    uid = uuid.uuid4()
    token = f"tok-{uuid.uuid4()}"
    await index_refresh_token(redis, uid, token)
    await unindex_refresh_token(redis, uid, token)
    assert await redis.smembers(f"user_refresh:{uid}") == set()


# ── The two that matter ───────────────────────────────────────────────────────


@pytest.fixture
async def db():
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


def _login(who: str) -> tuple[str, str, str]:
    # A real sign-in every time: these tests revoke what it returns.
    with httpx.Client(base_url=E2E_URL, timeout=30) as client:
        r = signin.post_login(client, who)
    r.raise_for_status()
    body = r.json()
    me = httpx.get(
        f"{E2E_URL}/auth/me",
        headers={"Authorization": f"Bearer {body['access_token']}"},
        timeout=10.0,
    ).json()
    return body["access_token"], body.get("refresh_token", ""), me["user_id"]


def _spend_lockout(who: str) -> None:
    """Fail enough logins to trip the hard lockout for a non-OPERATOR role."""
    for _ in range(settings.MAX_FAILED_ATTEMPTS):
        httpx.post(
            f"{E2E_URL}/auth/login",
            json={"email": f"{who}@nigraan.example", "password": "wrong"},
            timeout=10.0,
        )


def _me(token: str) -> int:
    return httpx.get(
        f"{E2E_URL}/auth/me", headers={"Authorization": f"Bearer {token}"}, timeout=10.0
    ).status_code


@live
async def test_a_revoked_token_is_refused_immediately(db, redis):
    """FR-M01-13. **The point of the whole task.**

    Not "the flag was set" — the token the user already holds must stop working
    now, not in fifteen minutes.
    """
    token, _refresh, user_id = _login("manager")
    assert _me(token) == 200, "precondition: the token works before revocation"

    try:
        await revoke_sessions(db, redis, target_user_id=uuid.UUID(user_id), reason="test")
        await db.commit()
        assert _me(token) == 401, "a revoked token was still accepted"
    finally:
        await redis.delete(f"revoked:{user_id}")


@live
async def test_the_user_can_sign_in_again_afterwards(db, redis):
    """Revocation ends sessions; it does not disable the account."""
    _token, _refresh, user_id = _login("manager")
    try:
        await revoke_sessions(db, redis, target_user_id=uuid.UUID(user_id), reason="test")
        await db.commit()

        # The epoch rounds **up**, so a token minted inside the same second as
        # the revocation is refused too — deliberately, since `iat` is whole
        # seconds and truncating would let a live token through. The cost is
        # this sub-second wait, which is the documented behaviour rather than a
        # flake being papered over.
        await asyncio.sleep(1.1)

        fresh, _r, _u = _login("manager")
        assert _me(fresh) == 200
    finally:
        await redis.delete(f"revoked:{user_id}")


@live
async def test_revocation_closes_an_open_socket(db, redis):
    """FR-M01-13's other half — *"a dismissed guard would keep receiving live
    incident traffic"*. The five-minute re-auth sweep is far too slow for this.
    """
    token, _refresh, user_id = _login("manager")

    client = socketio.AsyncClient(reconnection=False)
    await client.connect(
        SOCKET_URL, auth={"token": token}, socketio_path="/socket.io", wait_timeout=10
    )
    assert client.connected

    try:
        result = await revoke_sessions(db, redis, target_user_id=uuid.UUID(user_id), reason="test")
        await db.commit()

        for _ in range(50):  # up to 5 s, the requirement's budget
            if not client.connected:
                break
            await asyncio.sleep(0.1)

        assert not client.connected, "an open socket survived revocation"

        # `connections_closed` counts what the **revoking process** closed, and
        # this test revokes from pytest, which holds no sockets — the API
        # process did the closing, over pub/sub. In the real deployment
        # revocation is always triggered inside the API process (the lockout
        # path below, and user management at 6.6), so the local count is the
        # total. `test_a_lockout_revokes_in_process` covers that.
        assert result["connections_closed"] == 0
    finally:
        if client.connected:
            await client.disconnect()
        await redis.delete(f"revoked:{user_id}")


@live
async def test_revocation_writes_the_audit_row_the_requirement_specifies(db, redis):
    """FR-M01-15: `(target_user_id, actor_id, reason, connections_closed)`.

    "We revoked their access" should be checkable, not merely asserted.
    """
    _token, _refresh, user_id = _login("manager")

    try:
        await revoke_sessions(
            db,
            redis,
            target_user_id=uuid.UUID(user_id),
            reason="deactivated",
            actor_id=None,
        )
        await db.commit()

        row = (
            await db.execute(
                sqltext(
                    "select details from audit_logs where action='SESSION_REVOKED' "
                    "order by ts desc limit 1"
                )
            )
        ).first()
        assert row is not None, "no SESSION_REVOKED row was written"
        details = row[0]
        for field in ("target_user_id", "actor_id", "reason", "connections_closed"):
            assert field in details, f"audit row is missing {field}"
        assert details["target_user_id"] == user_id
        assert details["reason"] == "deactivated"
    finally:
        await redis.delete(f"revoked:{user_id}")


@live
async def test_a_socket_cannot_be_reopened_with_the_revoked_token(db, redis):
    """Closing the connection is not enough if the client simply reconnects."""
    token, _refresh, user_id = _login("manager")
    try:
        await revoke_sessions(db, redis, target_user_id=uuid.UUID(user_id), reason="test")
        await db.commit()

        client = socketio.AsyncClient(reconnection=False)
        with pytest.raises(socketio.exceptions.ConnectionError):
            await client.connect(
                SOCKET_URL, auth={"token": token}, socketio_path="/socket.io", wait_timeout=10
            )
            await client.disconnect()
    finally:
        await redis.delete(f"revoked:{user_id}")


@live
async def test_revoking_one_user_does_not_touch_another(db, redis):
    """The blast radius has to be one account."""
    victim_token, _r1, victim_id = _login("manager")
    bystander_token, _r2, _bystander_id = _login("command")

    try:
        await revoke_sessions(db, redis, target_user_id=uuid.UUID(victim_id), reason="test")
        await db.commit()
        assert _me(victim_token) == 401
        assert _me(bystander_token) == 200, "an unrelated session was revoked"
    finally:
        await redis.delete(f"revoked:{victim_id}")


@live
async def test_a_lockout_revokes_in_process(db, redis):
    """The one revocation trigger that exists today, end to end (FR-M01-13).

    `admin` is not exempt from lockout — only OPERATOR is — so five wrong
    passwords locks the account, and the lock must take the existing session
    with it. If the lockout was an attacker guessing passwords, the session left
    open may be theirs.
    """
    token, _refresh, user_id = _login("admin")
    assert _me(token) == 200

    try:
        _spend_lockout("admin")

        assert _me(token) == 401, "the locked account's existing token still worked"

        row = (
            await db.execute(
                sqltext(
                    "select details from audit_logs where action='SESSION_REVOKED' "
                    "and details->>'target_user_id' = :uid order by ts desc limit 1"
                ),
                {"uid": user_id},
            )
        ).first()
        assert row is not None, "the lockout did not audit a revocation"
        assert row[0]["reason"] == "account_locked_after_failed_attempts"
    finally:
        await redis.delete(f"revoked:{user_id}")
        await redis.delete(f"authfail:{user_id}")
        await db.execute(
            sqltext(
                "update users set failed_attempts = 0, locked_until = null where user_id = :uid"
            ),
            {"uid": user_id},
        )
        await db.commit()

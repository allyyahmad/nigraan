"""Socket.IO handshake authentication and room gating — FR-M01-08, FR-M01-14, D12.

The property under test is **not** "authenticated sockets work". It is that the
real-time channel enforces the same authorisation as the REST API, because a
socket that leaks incidents needs no endpoint to do it (NFR-SEC-5, M01-R4).

Two assertions carry the module:

- `test_a_guard_cannot_receive_another_guards_dispatch` — the test M01-R4 asks
  for by name.
- `test_an_emit_from_another_process_reaches_a_connected_socket` — BDR-004 puts
  the Triage consumer in its own process, so every alert crosses a process
  boundary on its way to a client. If that does not work, nothing downstream in
  Phase 2 works, and it would fail silently: an emit to nobody raises nothing.
"""

from __future__ import annotations

import asyncio
import os
import uuid

import httpx
import pytest
import socketio

from app.auth.socket_auth import (
    HandshakeRejected,
    SocketIdentity,
    extract_token,
    reconcile_rooms,
    rooms_for,
)
from app.core.config import settings
from app.models.user import UserRole

# ── Unit: token extraction ────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "payload",
    [None, {}, {"token": ""}, {"token": "   "}, {"token": None}, {"token": 42}, "a string", []],
)
def test_a_handshake_without_a_usable_token_is_refused(payload):
    """Every shape that is not a non-empty string token must be refused.

    `auth=None` is what a client that simply forgot to authenticate sends, and
    it is the one that must never be treated as anonymous-but-allowed.
    """
    with pytest.raises(HandshakeRejected):
        extract_token(payload)


def test_a_bearer_prefix_is_tolerated():
    """ "Bearer x" is a near-universal habit; rejecting it fails confusingly."""
    assert extract_token({"token": "Bearer abc.def.ghi"}) == "abc.def.ghi"
    assert extract_token({"token": "  abc.def.ghi  "}) == "abc.def.ghi"


# ── Unit: room derivation ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "role",
    [
        UserRole.OPERATOR,
        UserRole.SECURITY_COMMAND,
        UserRole.ADMIN,
        UserRole.SOCIETY_MANAGER,
    ],
)
def test_a_non_guard_gets_a_role_room_and_their_own(role):
    """`user:{id}` carries no events — it exists so FR-M01-13 can find and close
    one person's connections in five seconds. Every socket joins it."""
    uid = uuid.uuid4()
    identity = SocketIdentity(user_id=uid, role=role)
    assert rooms_for(identity) == (f"role:{role.value}", f"user:{uid}")


def test_a_guard_also_gets_a_room_of_their_own():
    """FR-M01-08: a guard receives events only for incidents assigned to them.

    That is only enforceable if there is a room only they are in.
    """
    uid = uuid.uuid4()
    rooms = rooms_for(SocketIdentity(user_id=uid, role=UserRole.FIELD_GUARD))
    assert rooms == ("role:FIELD_GUARD", f"user:{uid}", f"guard:{uid}")


def test_no_two_guards_share_a_room():
    a = SocketIdentity(user_id=uuid.uuid4(), role=UserRole.FIELD_GUARD)
    b = SocketIdentity(user_id=uuid.uuid4(), role=UserRole.FIELD_GUARD)
    private_a = {r for r in rooms_for(a) if r.startswith("guard:")}
    private_b = {r for r in rooms_for(b) if r.startswith("guard:")}
    assert private_a and private_b
    assert not (private_a & private_b)


def test_every_socket_joins_a_room_of_its_own_user():
    """FR-M01-13 closes connections by user, so every role needs the handle."""
    for role in UserRole:
        uid = uuid.uuid4()
        assert f"user:{uid}" in rooms_for(SocketIdentity(user_id=uid, role=role))


def test_every_role_derives_a_room():
    """A role with no room would connect and silently receive nothing."""
    for role in UserRole:
        identity = SocketIdentity(user_id=uuid.uuid4(), role=role)
        assert rooms_for(identity), f"{role} derives no rooms"


# ── Live ──────────────────────────────────────────────────────────────────────

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
SOCKET_URL = E2E_URL.replace("/api/v1", "")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(f"{SOCKET_URL}/health", timeout=2.0).status_code == 200
    except Exception:
        return False


# Probed once at import; the autouse-fixture lesson from test_rate_limiting.py
# is that unit tests must not pay for a stack they never touch.
STACK_UP = _reachable()

live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {SOCKET_URL}")


def _token(who: str) -> str:
    r = httpx.post(
        f"{E2E_URL}/auth/login",
        json={"email": f"{who}@nigraan.example", "password": PASSWORD},
        timeout=10.0,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def _user_id(token: str) -> str:
    r = httpx.get(f"{E2E_URL}/auth/me", headers={"Authorization": f"Bearer {token}"}, timeout=10.0)
    r.raise_for_status()
    return r.json()["user_id"]


async def _connect(token: str | None) -> socketio.AsyncClient:
    """Connect a real client, or raise `socketio.exceptions.ConnectionError`."""
    client = socketio.AsyncClient(reconnection=False)
    auth = {"token": token} if token is not None else None
    await client.connect(SOCKET_URL, auth=auth, socketio_path="/socket.io", wait_timeout=10)
    return client


@live
async def test_a_valid_token_connects():
    client = await _connect(_token("operator"))
    try:
        assert client.connected
    finally:
        await client.disconnect()


@live
@pytest.mark.parametrize(
    "token",
    [
        None,
        "",
        "not-a-jwt",
        "eyJhbGciOiJub25lIn0.eyJzdWIiOiJhZG1pbiJ9.",  # alg:none forgery
    ],
)
async def test_an_unauthenticated_handshake_is_refused(token):
    """FR-M01-08. A socket that connects without a valid token is the whole risk."""
    with pytest.raises(socketio.exceptions.ConnectionError):
        client = await _connect(token)
        await client.disconnect()


@live
async def test_a_token_for_a_deleted_user_is_refused():
    """The subject must resolve to a real row, not merely verify."""
    from app.auth.service import create_access_token

    ghost = create_access_token(uuid.uuid4(), UserRole.ADMIN.value)
    with pytest.raises(socketio.exceptions.ConnectionError):
        client = await _connect(ghost)
        await client.disconnect()


# ── The two that matter ───────────────────────────────────────────────────────


def _writer() -> socketio.AsyncRedisManager:
    """An emitter standing in for the Triage consumer: a *different* process."""
    return socketio.AsyncRedisManager(settings.REDIS_URL, write_only=True)


@live
async def test_an_emit_from_another_process_reaches_a_connected_socket():
    """BDR-004. Every alert crosses a process boundary; prove the boundary works.

    An emit that reaches nobody raises nothing, so without this test the failure
    mode is a system that looks healthy and never delivers an alert.
    """
    client = await _connect(_token("operator"))
    received: list[dict] = []
    client.on("incident:created", lambda data: received.append(data))

    try:
        await _writer().emit(
            "incident:created", {"probe": "cross-process"}, room="role:OPERATOR", namespace="/"
        )
        for _ in range(50):
            if received:
                break
            await asyncio.sleep(0.1)
        assert received, "an emit from another process never arrived"
        assert received[0]["probe"] == "cross-process"
    finally:
        await client.disconnect()


@live
async def test_a_guard_cannot_receive_another_guards_dispatch():
    """M01-R4, by name, and the reason the `guard:{id}` room exists.

    The seeded set has one guard, so the second identity is synthetic: we emit
    to a `guard:{uuid}` room belonging to nobody connected. The real guard must
    not receive it. If dispatches were emitted to `role:FIELD_GUARD` instead —
    the obvious and wrong implementation — this fails.
    """
    guard_token = _token("guard")
    guard_id = _user_id(guard_token)
    other_guard_id = str(uuid.uuid4())

    client = await _connect(guard_token)
    mine: list[dict] = []
    client.on("incident:created", lambda data: mine.append(data))

    try:
        writer = _writer()
        await writer.emit(
            "incident:created",
            {"for": "someone-else"},
            room=f"guard:{other_guard_id}",
            namespace="/",
        )
        # Then one addressed correctly, as a positive control: it proves the
        # delivery path works, so the negative above is isolation and not a
        # broken emitter quietly passing the test.
        await writer.emit(
            "incident:created", {"for": "me"}, room=f"guard:{guard_id}", namespace="/"
        )

        for _ in range(50):
            if mine:
                break
            await asyncio.sleep(0.1)

        assert mine, "the guard did not receive their own dispatch (delivery is broken)"
        assert all(m["for"] == "me" for m in mine), "a guard received another guard's dispatch"
    finally:
        await client.disconnect()


@live
async def test_an_operator_does_not_receive_guard_dispatches():
    """Role rooms are a partition, not a hierarchy.

    Nothing grants OPERATOR a view of a specific guard's room. Confirms the
    partition holds in the other direction too.
    """
    guard_token = _token("guard")
    guard_id = _user_id(guard_token)

    operator = await _connect(_token("operator"))
    seen: list[dict] = []
    operator.on("incident:created", lambda data: seen.append(data))

    try:
        await _writer().emit(
            "incident:created", {"for": "the guard"}, room=f"guard:{guard_id}", namespace="/"
        )
        await asyncio.sleep(1.0)
        assert not seen, "an operator received a guard-addressed dispatch"
    finally:
        await operator.disconnect()


# ── FR-M01-14 — re-authorisation ──────────────────────────────────────────────


def _rooms(role: UserRole, uid: uuid.UUID) -> set[str]:
    return set(rooms_for(SocketIdentity(user_id=uid, role=role)))


def test_a_demotion_leaves_the_old_room():
    """The scenario FR-M01-14 names, and the one an add-only impl gets wrong.

    A user demoted from SECURITY_COMMAND must stop receiving command-tier
    events. If `reconcile_rooms` only returned joins, this fails.
    """
    uid = uuid.uuid4()
    leave, join = reconcile_rooms(
        _rooms(UserRole.SECURITY_COMMAND, uid), _rooms(UserRole.OPERATOR, uid)
    )
    assert leave == {"role:SECURITY_COMMAND"}
    assert join == {"role:OPERATOR"}


def test_a_guard_promoted_off_the_field_loses_their_private_room():
    """The `guard:{id}` room is an entitlement too, not just a label."""
    uid = uuid.uuid4()
    leave, join = reconcile_rooms(_rooms(UserRole.FIELD_GUARD, uid), _rooms(UserRole.OPERATOR, uid))
    assert leave == {"role:FIELD_GUARD", f"guard:{uid}"}
    assert join == {"role:OPERATOR"}


def test_a_promotion_to_guard_gains_the_private_room():
    uid = uuid.uuid4()
    leave, join = reconcile_rooms(_rooms(UserRole.OPERATOR, uid), _rooms(UserRole.FIELD_GUARD, uid))
    assert leave == {"role:OPERATOR"}
    assert join == {"role:FIELD_GUARD", f"guard:{uid}"}


def test_no_role_change_moves_nothing():
    """The common case must be a no-op, not a leave-then-rejoin.

    Churning rooms every five minutes would drop any event emitted in the gap.
    """
    uid = uuid.uuid4()
    rooms = _rooms(UserRole.OPERATOR, uid)
    assert reconcile_rooms(rooms, rooms) == (set(), set())


def test_the_reauth_interval_satisfies_the_requirement():
    """FR-M01-14 says "at least every 5 minutes"."""
    from app.realtime.server import REAUTH_INTERVAL_SECONDS

    assert 0 < REAUTH_INTERVAL_SECONDS <= 300


@live
async def test_a_deactivated_account_cannot_open_a_socket():
    """A disabled account must not hold a real-time channel open.

    Deactivation is done in the database because user management is task 6.6 —
    there is no endpoint for it yet. Restored in `finally`, or the rest of the
    suite inherits a broken account.
    """
    import asyncio as _asyncio

    from sqlalchemy import text as sqltext
    from sqlalchemy.ext.asyncio import create_async_engine

    email = "manager@nigraan.example"
    token = _token("manager")

    async def _set_active(value: bool) -> None:
        engine = create_async_engine(settings.DATABASE_URL)
        async with engine.begin() as conn:
            await conn.execute(
                sqltext("UPDATE users SET is_active = :v WHERE email = :e"),
                {"v": value, "e": email},
            )
        await engine.dispose()

    await _set_active(False)
    try:
        await _asyncio.sleep(0.2)
        with pytest.raises(socketio.exceptions.ConnectionError):
            client = await _connect(token)
            await client.disconnect()
    finally:
        await _set_active(True)

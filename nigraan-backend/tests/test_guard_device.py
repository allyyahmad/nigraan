"""The guard's phone as the server sees it — FR-M11-01, FR-M06-09b (F3, scene 5).

**A dispatch is `SENT` until the phone says otherwise.** The LAN socket can
only emit; FR-M06-09b asks that a dispatch nobody received be told apart from
one received and ignored, so the phone acknowledges on the socket and the row
becomes `DELIVERED`. The acknowledgement is matched to the socket's own
identity: a phone cannot acknowledge another guard's dispatch.

**The push address is the guard's own.** Registered after sign-in, forgotten on
sign-out, so the next shift's guard on the same phone does not receive the
last one's dispatches.
"""

from __future__ import annotations

import contextlib
import os
import uuid

import httpx
import pytest
import socketio

from app.core.config import settings
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
SOCKET_URL = E2E_URL.replace("/api/v1", "")


def _reachable() -> bool:
    try:
        return httpx.get(f"{SOCKET_URL}/health", timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {SOCKET_URL}")


async def _sql(statement: str, **params):
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        settings.OWNER_DATABASE_URL or settings.DATABASE_URL, poolclass=NullPool
    )
    try:
        async with engine.begin() as conn:
            result = await conn.execute(text(statement), params)
            return result.fetchall() if result.returns_rows else None
    finally:
        await engine.dispose()


def _me(token: str) -> str:
    r = httpx.get(f"{E2E_URL}/auth/me", headers={"Authorization": f"Bearer {token}"}, timeout=10)
    r.raise_for_status()
    return r.json()["user_id"]


async def _sent_dispatch(recipient: str) -> tuple[str, str]:
    """A dispatch the LAN socket has sent to `recipient`: (notification, incident)."""
    incident = (await _sql("SELECT incident_id FROM incidents LIMIT 1"))[0][0]
    notif = uuid.uuid4()
    await _sql(
        "INSERT INTO notifications (notif_id, incident_id, channel, recipient, idempotency_key,"
        " status, retry_count, queued_at, sent_at) VALUES (:n, :i, 'LAN_SOCKET', :r, :k, 'SENT', 0,"
        " now(), now())",
        n=notif,
        i=incident,
        r=recipient,
        k=f"test-ack-{notif}",
    )
    return str(notif), str(incident)


async def _status(notif: str) -> str:
    return (await _sql("SELECT status FROM notifications WHERE notif_id = :n", n=notif))[0][0]


async def _ack(token: str, incident: str) -> dict:
    client = socketio.AsyncClient(reconnection=False)
    await client.connect(
        SOCKET_URL, auth={"token": token}, socketio_path="/socket.io", wait_timeout=10
    )
    try:
        return await client.call("notification:ack", {"incident_id": incident}, timeout=10)
    finally:
        await client.disconnect()


@live
async def test_the_phone_acknowledging_a_dispatch_makes_it_delivered():
    token = signin.token("guard")
    notif, incident = await _sent_dispatch(_me(token))
    try:
        assert await _ack(token, incident) == {"ok": True}
        assert await _status(notif) == "DELIVERED"
    finally:
        await _sql("DELETE FROM notifications WHERE notif_id = :n", n=notif)


@live
async def test_a_phone_cannot_acknowledge_someone_elses_dispatch():
    notif, incident = await _sent_dispatch(str(uuid.uuid4()))
    try:
        assert await _ack(signin.token("guard"), incident) == {"ok": False}
        assert await _status(notif) == "SENT"
    finally:
        await _sql("DELETE FROM notifications WHERE notif_id = :n", n=notif)


@live
async def test_only_a_guard_acknowledges():
    notif, incident = await _sent_dispatch(_me(signin.token("operator")))
    try:
        assert await _ack(signin.token("operator"), incident) == {"ok": False}
        assert await _status(notif) == "SENT"
    finally:
        await _sql("DELETE FROM notifications WHERE notif_id = :n", n=notif)


@live
async def test_the_push_address_is_registered_and_forgotten():
    token = signin.token("guard")
    guard = _me(token)
    headers = {"Authorization": f"Bearer {token}"}
    address = f"test-fcm-{uuid.uuid4().hex}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.put(
                f"{E2E_URL}/guards/me/push-token", json={"token": address}, headers=headers
            )
            assert r.status_code == 204, r.text
            rows = await _sql("SELECT fcm_token FROM users WHERE user_id = :u", u=guard)
            assert rows[0][0] == address
            r = await client.put(
                f"{E2E_URL}/guards/me/push-token", json={"token": None}, headers=headers
            )
        assert r.status_code == 204
        rows = await _sql("SELECT fcm_token FROM users WHERE user_id = :u", u=guard)
        assert rows[0][0] is None
    finally:
        await _sql("UPDATE users SET fcm_token = NULL WHERE user_id = :u", u=guard)


@live
async def test_one_phone_pushes_to_one_guard():
    """A phone handed to the next guard without signing out: the address moves
    to whoever registered it last, so the first guard's assignments stop
    arriving on a phone they no longer hold."""
    token = signin.token("guard")
    guard = _me(token)
    other = (
        await _sql(
            "SELECT user_id FROM users WHERE role = 'FIELD_GUARD' AND user_id <> :u LIMIT 1",
            u=guard,
        )
    )[0][0]
    address = f"ExponentPushToken[{uuid.uuid4().hex}]"
    try:
        await _sql("UPDATE users SET fcm_token = :a WHERE user_id = :u", a=address, u=other)
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.put(
                f"{E2E_URL}/guards/me/push-token",
                json={"token": address},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r.status_code == 204, r.text
        rows = await _sql("SELECT fcm_token FROM users WHERE user_id = :u", u=other)
        assert rows[0][0] is None
        rows = await _sql("SELECT fcm_token FROM users WHERE user_id = :u", u=guard)
        assert rows[0][0] == address
    finally:
        await _sql("UPDATE users SET fcm_token = NULL WHERE user_id IN (:u, :o)", u=guard, o=other)


@live
def test_only_a_guard_has_a_push_address():
    r = httpx.put(
        f"{E2E_URL}/guards/me/push-token",
        json={"token": "x"},
        headers={"Authorization": f"Bearer {signin.token('operator')}"},
    )
    assert r.status_code == 403


@live
async def test_a_dispatch_is_sent_at_once_not_on_the_next_sweep():
    """FR-M06-12: ten seconds to reach the guard. The outbox's sweep runs every
    thirty, so a dispatch queued just after a pass waited up to half a minute
    (27 s measured in F3's guard-app journey). A fan-out now starts a drain at
    once; two dispatches each sent inside five seconds would be a one-in-
    thirty-six coincidence on the sweep alone."""
    import asyncio
    import time

    operator = {"Authorization": f"Bearer {signin.token('operator')}"}
    guard = _me(signin.token("guard"))
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=60, headers=operator) as api:
        pending = (
            await api.get("/incidents", params={"status": "PENDING_VERIFICATION", "page_size": 2})
        ).json()["items"]
        assert len(pending) == 2, "needs two incidents awaiting a decision"
        for incident in pending:
            iid = incident["incident_id"]
            for body in ({"to": "VERIFIED"}, {"to": "DISPATCHED", "guard_id": guard}):
                r = await api.post(
                    f"/incidents/{iid}/transitions",
                    json={**body, "client_action_id": str(uuid.uuid4())},
                )
                assert r.status_code == 200, r.text
            queued = time.monotonic()
            sent = None
            while time.monotonic() - queued < 15:
                rows = await _sql(
                    "SELECT status FROM notifications WHERE incident_id = :i AND"
                    " channel = 'LAN_SOCKET' AND recipient = :r AND payload->>'trigger' = 'DISPATCHED'",
                    i=iid,
                    r=guard,
                )
                if rows and rows[0][0] in ("SENT", "DELIVERED"):
                    sent = time.monotonic() - queued
                    break
                await asyncio.sleep(0.5)
            assert sent is not None and sent < 5, f"sent after {sent} s"


@live
async def test_a_panic_reaches_every_other_guard_on_duty():
    """FR-M11-07a: every other guard on duty, over the LAN, not only the one
    dispatched. Two more guards are put on duty for the test: one is sent, and
    the other must be told all the same. Both are removed after."""
    admin = {"Authorization": f"Bearer {signin.token('admin')}"}
    client = httpx.AsyncClient(timeout=60)
    extra: list[str] = []
    try:
        for n in (1, 2):
            r = await client.post(
                f"{E2E_URL}/admin/users",
                json={
                    "email": f"panic-test-{uuid.uuid4().hex[:8]}@nigraan.example",
                    "full_name": f"Panic Test Guard {n}",
                    "role": "FIELD_GUARD",
                    "password": f"panic-{uuid.uuid4().hex[:12]}-7",
                },
                headers=admin,
            )
            assert r.status_code == 201, r.text
            body = r.json()
            extra.append(body["user_id"] if "user_id" in body else body["user"]["user_id"])
            await _sql("UPDATE users SET duty_status = 'ON_DUTY' WHERE user_id = :u", u=extra[-1])
        presser = signin.token("guard")
        cameras = (
            await client.get(
                f"{E2E_URL}/cameras",
                headers={"Authorization": f"Bearer {signin.token('operator')}"},
            )
        ).json()
        r = await client.post(
            f"{E2E_URL}/guards/me/panic",
            json={"camera_id": cameras[0]["camera_id"], "client_action_id": str(uuid.uuid4())},
            headers={"Authorization": f"Bearer {presser}"},
        )
        assert r.status_code == 201, r.text
        rows = await _sql(
            "SELECT recipient, payload->>'trigger', payload->>'raised_by', channel FROM notifications"
            " WHERE incident_id = :i AND channel = 'LAN_SOCKET'",
            i=r.json()["incident_id"],
        )
        told = {row[0]: row[1] for row in rows}
        for guard in extra:
            assert told.get(guard) in ("PANIC", "DISPATCHED"), (guard, rows)
        assert "PANIC" in told.values(), "the guard not sent is still told"
        assert all(row[2] == "Imran Shah" for row in rows if row[1] == "PANIC")
        assert _me(presser) not in told, "the presser is not told of their own alarm"
    finally:
        await client.aclose()
        for guard in extra:
            await _sql(
                "UPDATE users SET duty_status = 'OFF_DUTY', is_active = false WHERE user_id = :u",
                u=guard,
            )
            # Referenced by an audit row, it stays, deactivated and off duty.
            with contextlib.suppress(Exception):
                await _sql("DELETE FROM notifications WHERE recipient = :u", u=guard)
                await _sql("DELETE FROM users WHERE user_id = :u", u=guard)

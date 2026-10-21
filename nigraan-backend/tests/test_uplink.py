"""The partition signal, B12 (FR-M07-11, NFR-PART-3).

The state machine, the probe and the announce-on-change rule run anywhere,
without network or Redis: the probe is aimed at a socket this test opens and
at a port nothing listens on. The status endpoint is checked live.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core.config import settings
from app.system import uplink
from app.system.uplink import Uplink, advance

T0 = datetime(2026, 10, 15, 22, 0, tzinfo=timezone.utc)


def at(seconds: int) -> datetime:
    return T0 + timedelta(seconds=seconds)


# ── The state machine ─────────────────────────────────────────────────────────


def test_unknown_until_the_first_probe():
    assert Uplink().state == "unknown"


def test_the_first_success_is_up():
    state = advance(Uplink(), True, at(0), down_after=2)
    assert (state.state, state.since) == ("up", at(0))


def test_one_lost_probe_is_not_a_partition():
    up = advance(Uplink(), True, at(0), down_after=2)
    once = advance(up, False, at(15), down_after=2)
    assert once.state == "up" and once.since == at(0) and once.failures == 1


def test_down_after_the_configured_failures_in_a_row():
    up = advance(Uplink(), True, at(0), down_after=2)
    down = advance(advance(up, False, at(15), down_after=2), False, at(30), down_after=2)
    assert (down.state, down.since) == ("down", at(30))


def test_a_success_between_failures_resets_the_count():
    up = advance(Uplink(), True, at(0), down_after=2)
    state = advance(advance(advance(up, False, at(15), 2), True, at(30), 2), False, at(45), 2)
    assert state.state == "up" and state.failures == 1


def test_up_again_on_the_first_success_with_a_new_since():
    down = Uplink(state="down", since=at(30), checked_at=at(30), failures=2)
    back = advance(down, True, at(45), down_after=2)
    assert (back.state, back.since, back.failures) == ("up", at(45), 0)


def test_staying_down_keeps_when_it_began():
    down = Uplink(state="down", since=at(30), checked_at=at(30), failures=2)
    still = advance(down, False, at(45), down_after=2)
    assert (still.state, still.since, still.checked_at) == ("down", at(30), at(45))


def test_the_stored_form_round_trips_and_the_public_form_hides_the_counter():
    state = Uplink(state="down", since=at(30), checked_at=at(45), failures=3)
    assert Uplink.from_json(state.to_json()) == state
    assert set(state.public()) == {"state", "since", "checked_at"}


def test_targets_parse_and_bad_ones_are_dropped():
    assert uplink.parse_targets(["1.1.1.1:443", "fcm.googleapis.com:443", "nonsense", ":80"]) == [
        ("1.1.1.1", 443),
        ("fcm.googleapis.com", 443),
    ]


# ── The probe, against real sockets on this machine ──────────────────────────


async def test_the_probe_reads_a_listening_port_as_up():
    server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        assert await uplink.probe([("127.0.0.1", port)], timeout=2.0)
    finally:
        server.close()
        await server.wait_closed()


async def test_the_probe_reads_a_closed_port_as_down_and_tries_the_next():
    server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        assert not await uplink.probe([("127.0.0.1", 1)], timeout=2.0)
        assert await uplink.probe([("127.0.0.1", 1), ("127.0.0.1", port)], timeout=2.0)
    finally:
        server.close()
        await server.wait_closed()


# ── Announce on change, and only on change ────────────────────────────────────


class _Redis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def get(self, key: str):
        return self.values.get(key)

    async def set(self, key: str, value: str) -> None:
        self.values[key] = value


async def test_a_state_change_is_announced_once(monkeypatch):
    monkeypatch.setattr(settings, "UPLINK_PROBE_TARGETS", ["192.0.2.1:443"])
    monkeypatch.setattr(settings, "UPLINK_DOWN_AFTER_FAILURES", 2)
    redis, heard = _Redis(), []

    async def announce(state: Uplink) -> None:
        heard.append(state.state)

    async def reachable(*_):
        return True

    async def unreachable(*_):
        return False

    for prober, moment in ((reachable, 0), (reachable, 15), (unreachable, 30), (unreachable, 45)):
        await uplink.check(redis, announce, prober=prober, now=at(moment))
    assert heard == ["up", "down"], "announced on each change, never on a repeat"


async def test_no_targets_reads_unknown_rather_than_up(monkeypatch):
    monkeypatch.setattr(settings, "UPLINK_PROBE_TARGETS", [])
    state = await uplink.check(_Redis(), lambda s: asyncio.sleep(0))
    assert state.state == "unknown"


# ── Live: the endpoint ────────────────────────────────────────────────────────

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@live
async def test_every_signed_in_role_can_read_the_status_and_nobody_else():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=20) as client:
        assert (await client.get("/system/status")).status_code == 401
        for who in ("operator", "command", "guard"):
            r = await client.post(
                "/auth/login",
                json={"email": f"{who}@nigraan.example", "password": "nigraan-dev-1234"},
            )
            token = r.json()["access_token"]
            status = await client.get(
                "/system/status", headers={"Authorization": f"Bearer {token}"}
            )
            assert status.status_code == 200, (who, status.text)
            assert status.json()["uplink"]["state"] in {"up", "down", "unknown"}


@live
async def test_a_failing_probe_reaches_an_open_socket_and_the_status_route(monkeypatch):
    """B12 end to end, short of Beat's clock.

    The Celery task's own round, with the real probe pointed at a closed port,
    stores the state in the real Redis and broadcasts it through the real
    emitter; a real socket hears it and the status route reads it back. A
    listening port then brings the link back up. The browser half, from the
    event to the banner, is `SystemBanners.test.tsx`.

    One failure is enough here (the threshold is lowered in this process); the
    debounce is tested above. Beat keeps probing the real targets meanwhile and
    puts the link back up within 15 s, so each check follows its round directly.
    The listening target is the API's own address, not `127.0.0.1:8000`: that
    is listening only inside the API's container, and `make test` runs the
    suite in a one-off container of its own.
    """
    from urllib.parse import urlsplit

    import socketio

    from app.tasks import uplink_tasks

    heard: asyncio.Queue[dict] = asyncio.Queue()

    async def next_state(want: str) -> dict:
        while True:
            body = await asyncio.wait_for(heard.get(), timeout=10)
            if body["state"] == want:
                return body

    async with httpx.AsyncClient(base_url=E2E_URL, timeout=20) as http:
        login = await http.post(
            "/auth/login",
            json={"email": "operator@nigraan.example", "password": "nigraan-dev-1234"},
        )
        token = login.json()["access_token"]
        client = socketio.AsyncClient(reconnection=False)
        client.on(uplink.EVENT, heard.put_nowait)
        await client.connect(
            E2E_URL.replace("/api/v1", ""),
            auth={"token": token},
            socketio_path="/socket.io",
            wait_timeout=10,
        )
        try:
            monkeypatch.setattr(settings, "UPLINK_DOWN_AFTER_FAILURES", 1)

            monkeypatch.setattr(settings, "UPLINK_PROBE_TARGETS", ["127.0.0.1:9"])
            assert (await uplink_tasks._check()).state == "down"
            assert (await next_state("down"))["since"]
            status = await http.get("/system/status", headers={"Authorization": f"Bearer {token}"})
            assert status.json()["uplink"]["state"] == "down"

            api = urlsplit(E2E_URL)
            monkeypatch.setattr(
                settings, "UPLINK_PROBE_TARGETS", [f"{api.hostname}:{api.port or 80}"]
            )
            assert (await uplink_tasks._check()).state == "up"
            await next_state("up")
        finally:
            await client.disconnect()

"""Zone CRUD and hot-reload — FR-M13-04, FR-M07-09, task 3.7.

**The budget is five seconds, and it is the whole feature.** An operator draws a
zone, sets it active, and walks into frame. If the rule engine is still holding
what it loaded at boot, nothing fires and the editor looks broken — so the test
that matters is `test_a_zone_change_reaches_a_subscriber`, which puts a real
subscriber on the channel and edits a real zone through the API.

The validation tests matter for a different reason: a malformed zone is a stream
of false intrusions (risk M03-R6), and because Intrusion is deterministic
(BDR-003) there is no confidence score to filter them out afterwards. The API
boundary is the only cheap place to catch it.
"""

from __future__ import annotations

import asyncio
import os
import uuid

import httpx
import pytest
import redis.asyncio as aioredis

from app.core.config import settings
from app.pipeline.config_channel import CONFIG_CHANNEL

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {E2E_URL}")

SQUARE = [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]]
NIGHTLY = [{"days": [0, 1, 2, 3, 4, 5, 6], "start_time": "22:00", "end_time": "06:00"}]


def token(who: str) -> str:
    r = httpx.post(
        f"{E2E_URL}/auth/login",
        json={"email": f"{who}@nigraan.example", "password": PASSWORD},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["access_token"]


@pytest.fixture
def api():
    with httpx.Client(base_url=E2E_URL, timeout=20.0) as client:
        yield client


@pytest.fixture
def headers():
    return {
        who: {"Authorization": f"Bearer {token(who)}"} for who in ("operator", "admin", "guard")
    }


#: Every zone this module creates carries it, so the teardown can find them
#: without touching a seeded zone or one an operator drew by hand.
PROBE_PREFIX = "probe-"


def run_db(coro_factory):
    """Run one async database block on its own loop, then release the pool.

    **`asyncio.run` twice against the module-level engine does not work.** The
    asyncpg pool binds each connection to whichever loop first used it, so the
    second call fails with "attached to a different loop" — which is how this
    module's teardown broke a test that passed in isolation, and the same fault
    that made `TriageConsumer` take an injected session factory.

    Disposing inside the loop that created the connections is what makes the
    next call safe. These are sync tests driving an async engine; anything that
    keeps a pooled connection across loops is a latent version of this bug.
    """
    import asyncio

    from app.db.session import engine

    async def scoped():
        try:
            return await coro_factory()
        finally:
            await engine.dispose()

    return asyncio.run(scoped())


@pytest.fixture(scope="module", autouse=True)
def _remove_probe_zones():
    """Hard-delete this module's zones when it finishes.

    **Deletes are soft in the API and that is correct** — an incident carrying a
    `zone_id` must keep resolving it. But it means a suite run left ten
    disarmed, camera-less zones behind, every run, forever: 24 of them had
    accumulated, and the pipeline logs "N active zones have no camera and will
    never be evaluated" on every reload, so a real misconfiguration would have
    been buried in noise from the test suite.

    Straight to the database rather than through the API, because the API has
    no hard delete and should not have one.
    """
    yield

    from sqlalchemy import delete

    from app.db.session import SessionLocal
    from app.models.zone import Zone

    async def purge() -> None:
        async with SessionLocal() as db:
            await db.execute(delete(Zone).where(Zone.name.like(f"{PROBE_PREFIX}%")))
            await db.commit()

    if STACK_UP:
        run_db(purge)


def _create(api, headers, **overrides):
    body = {
        "name": f"{PROBE_PREFIX}{uuid.uuid4().hex[:8]}",
        "polygon": SQUARE,
        "active_schedule": NIGHTLY,
        "default_priority": "MEDIUM",
        "is_guard_zone": False,
        **overrides,
    }
    return api.post("/zones", json=body, headers=headers["operator"])


# ── CRUD ──────────────────────────────────────────────────────────────────────


@live
def test_an_operator_can_draw_a_zone(api, headers):
    """FR-M07-09 puts the editor in the operator's hands."""
    r = _create(api, headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["polygon"] == SQUARE
    assert body["is_active"] is True


@live
def test_a_guard_cannot(api, headers):
    r = api.post(
        "/zones",
        json={"name": "no", "polygon": SQUARE, "active_schedule": []},
        headers=headers["guard"],
    )
    assert r.status_code == 403


@live
def test_reading_a_zone_requires_a_token(api):
    assert api.get("/zones").status_code == 401


@live
def test_a_zone_can_be_edited_one_field_at_a_time(api, headers):
    """`exclude_unset` matters: a PATCH that sent every field would let a stale
    form overwrite an edit somebody else just made."""
    zone = _create(api, headers).json()
    r = api.patch(
        f"/zones/{zone['zone_id']}",
        json={"default_priority": "CRITICAL"},
        headers=headers["operator"],
    )
    assert r.status_code == 200
    updated = r.json()
    assert updated["default_priority"] == "CRITICAL"
    assert updated["polygon"] == SQUARE, "an untouched field was overwritten"
    assert updated["name"] == zone["name"]


@live
def test_deleting_a_zone_is_a_soft_delete(api, headers):
    """Incidents already raised carry a `zone_id`; deleting the row would leave
    them pointing at nothing."""
    zone = _create(api, headers).json()
    r = api.delete(f"/zones/{zone['zone_id']}", headers=headers["operator"])
    assert r.status_code == 200
    assert r.json()["is_active"] is False

    # Still fetchable by id — history stays resolvable.
    assert api.get(f"/zones/{zone['zone_id']}", headers=headers["operator"]).status_code == 200
    # But gone from the default list, which is what the rule engine reads.
    listed = api.get("/zones", headers=headers["operator"]).json()
    assert zone["zone_id"] not in {z["zone_id"] for z in listed}
    # And visible when explicitly asked for.
    all_zones = api.get("/zones?include_inactive=true", headers=headers["operator"]).json()
    assert zone["zone_id"] in {z["zone_id"] for z in all_zones}


@live
def test_an_unknown_zone_is_a_404(api, headers):
    assert api.get(f"/zones/{uuid.uuid4()}", headers=headers["operator"]).status_code == 404


# ── Validation: the only cheap place to catch a bad zone ──────────────────────


@live
@pytest.mark.parametrize(
    "polygon,why",
    [
        ([[0.2, 0.2], [0.8, 0.2]], "two points enclose no area"),
        ([[0.2, 0.2], [1.5, 0.2], [0.8, 0.8]], "coordinates must be normalised"),
        ([[0.2, 0.2], [0.2, 0.2], [0.8, 0.8]], "repeated consecutive vertices"),
        ([[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.2]], "explicit closing vertex"),
    ],
)
def test_unusable_geometry_is_refused(api, headers, polygon, why):
    r = api.post(
        "/zones",
        json={"name": "bad", "polygon": polygon, "active_schedule": []},
        headers=headers["operator"],
    )
    assert r.status_code == 422, f"{why}: got {r.status_code}"


@live
@pytest.mark.parametrize(
    "schedule",
    [
        [{"days": [7], "start_time": "09:00", "end_time": "17:00"}],
        [{"days": [1, 1], "start_time": "09:00", "end_time": "17:00"}],
        [{"days": [1], "start_time": "9:00", "end_time": "17:00"}],
        [{"days": [1], "start_time": "24:00", "end_time": "17:00"}],
        [{"days": [], "start_time": "09:00", "end_time": "17:00"}],
    ],
)
def test_an_unusable_schedule_is_refused(api, headers, schedule):
    r = api.post(
        "/zones",
        json={"name": "bad", "polygon": SQUARE, "active_schedule": schedule},
        headers=headers["operator"],
    )
    assert r.status_code == 422


@live
def test_a_window_that_wraps_midnight_is_accepted(api, headers):
    """The night shift is the most likely window anybody configures. Rejecting
    `end < start` would force two windows and a day-offset the editor would get
    wrong."""
    r = _create(api, headers, active_schedule=NIGHTLY)
    assert r.status_code == 201, r.text


# ── The five-second budget ────────────────────────────────────────────────────


@live
async def test_a_zone_change_reaches_a_subscriber(api, headers):
    """**The test the whole task exists for** — FR-M07-09, FR-M13-04.

    A real subscriber on `config:pipeline`, a real edit through the API. Without
    this the rule engine holds whatever it loaded at boot, and every zone the
    operator draws appears to do nothing.
    """
    redis = aioredis.from_url(settings.REDIS_URL)
    pubsub = redis.pubsub(ignore_subscribe_messages=True)
    await pubsub.subscribe(CONFIG_CHANNEL)
    # Let the subscription settle before the edit, or the message is published
    # to nobody and the test measures its own race.
    await asyncio.sleep(0.2)

    try:
        _create(api, headers)

        topic = None
        for _ in range(50):  # 5 s, the requirement's budget
            message = await pubsub.get_message(timeout=0.1)
            if message and message.get("data"):
                raw = message["data"]
                topic = raw.decode() if isinstance(raw, bytes) else raw
                break
            await asyncio.sleep(0.1)

        assert topic == "zones", f"no 'zones' change reached the channel (got {topic!r})"
    finally:
        await pubsub.aclose()
        await redis.aclose()


@live
async def test_an_edit_and_a_delete_also_announce(api, headers):
    """All three mutations, not just create — an operator disarming a zone
    expects it to stop firing, and that is the same 5-second promise."""
    redis = aioredis.from_url(settings.REDIS_URL)
    pubsub = redis.pubsub(ignore_subscribe_messages=True)
    await pubsub.subscribe(CONFIG_CHANNEL)
    await asyncio.sleep(0.2)

    async def drain() -> int:
        seen = 0
        for _ in range(30):
            message = await pubsub.get_message(timeout=0.1)
            if message and message.get("data"):
                seen += 1
            await asyncio.sleep(0.05)
        return seen

    try:
        zone = _create(api, headers).json()
        await drain()

        api.patch(
            f"/zones/{zone['zone_id']}",
            json={"default_priority": "HIGH"},
            headers=headers["operator"],
        )
        assert await drain() >= 1, "an edit did not reach the channel"

        api.delete(f"/zones/{zone['zone_id']}", headers=headers["operator"])
        assert await drain() >= 1, "a deactivation did not reach the channel"
    finally:
        await pubsub.aclose()
        await redis.aclose()


@live
def test_editing_a_zone_is_audited(api, headers):
    """A bad zone is bad alerts until somebody edits it (M03-R6), so who changed
    which polygon is worth the row."""
    import asyncio as _asyncio

    from sqlalchemy import text as sqltext
    from sqlalchemy.ext.asyncio import create_async_engine

    zone = _create(api, headers).json()

    async def rows() -> list:
        engine = create_async_engine(settings.DATABASE_URL)
        try:
            async with engine.begin() as conn:
                result = await conn.execute(
                    sqltext(
                        "select action, details from audit_logs "
                        "where details->>'zone_id' = :z order by ts desc"
                    ),
                    {"z": zone["zone_id"]},
                )
                return list(result)
        finally:
            await engine.dispose()

    found = _asyncio.run(rows())
    assert found, "creating a zone wrote no audit row"
    assert found[0][0] == "ZONE_CREATED"
    assert found[0][1]["vertices"] == len(SQUARE)


@live
def test_a_window_covering_no_time_is_refused(api, headers):
    """**Found by cross-checking the editor's validators against this API.**

    `08:00-08:00` used to be accepted, and `Window.covers` evaluates
    `start <= minute < end` — false for every minute of the week, measured. The
    zone then sat in the operator's list reading "Sun-Sat 08:00 to 08:00",
    looking armed, raising nothing. Risk M03-R6 in its quietest form, and not
    caught by the wrap check: `end < start` is false when they are equal.
    """
    r = _create(
        api,
        headers,
        active_schedule=[
            {"days": [0, 1, 2, 3, 4, 5, 6], "start_time": "08:00", "end_time": "08:00"}
        ],
    )
    assert r.status_code == 422, r.text
    assert "covers no time" in r.text


@live
def test_an_all_day_window_is_still_accepted(api, headers):
    """The zero-length check must not catch `00:00-23:59`, which is what the
    editor suggests for all day and what the seeded guard post uses."""
    r = _create(
        api,
        headers,
        active_schedule=[
            {"days": [0, 1, 2, 3, 4, 5, 6], "start_time": "00:00", "end_time": "23:59"}
        ],
    )
    assert r.status_code == 201, r.text


@live
def test_a_midnight_wrapping_window_is_still_accepted(api, headers):
    """`end < start` is the overnight shift, not an error — the single most
    likely thing anyone configures."""
    r = _create(
        api,
        headers,
        active_schedule=[
            {"days": [0, 1, 2, 3, 4, 5, 6], "start_time": "22:00", "end_time": "06:00"}
        ],
    )
    assert r.status_code == 201, r.text


@live
def test_a_legacy_zero_length_window_still_lists(api, headers):
    """**The read path must never fail on data already stored.**

    The zero-length check first went on `ZoneSchedule`, which `ZoneOut`
    inherits — and Pydantic validates on the way out too, so a single row
    written before the rule existed made `GET /zones?include_inactive=true`
    return **500** for the whole list. Validate what arrives; serialise what is
    already there.

    The row is written straight to the database, which is now the only way to
    create one. Insert, read and delete share one loop via `run_db`, which also
    releases the pool afterwards so this module's teardown can open its own.
    """
    from sqlalchemy import delete

    from app.db.session import SessionLocal
    from app.models.zone import Zone

    zone_id = uuid.uuid4()

    async def scenario() -> None:
        async with SessionLocal() as db:
            db.add(
                Zone(
                    zone_id=zone_id,
                    name=f"legacy-{zone_id.hex[:8]}",
                    polygon=SQUARE,
                    active_schedule=[
                        {"days": [0, 1, 2], "start_time": "08:00", "end_time": "08:00"}
                    ],
                    is_active=False,
                )
            )
            await db.commit()
        try:
            r = api.get("/zones", params={"include_inactive": True}, headers=headers["operator"])
            assert r.status_code == 200, r.text
            assert str(zone_id) in {z["zone_id"] for z in r.json()}
        finally:
            async with SessionLocal() as db:
                await db.execute(delete(Zone).where(Zone.zone_id == zone_id))
                await db.commit()

    run_db(scenario)

"""Which zones a camera covers — drift item **D36**, and FR-M02-04a's real input.

`test_camera_health.py` pins the priority *rule*: `base_priority(event,
zone_active=True)` is HIGH. It passes `zone_active` in, so it says nothing about
where that boolean comes from — and that is exactly where the bug was.

Two foreign keys ran between `cameras` and `zones` in opposite directions, both
named `zone_id`-ish, meaning different things:

- `zones.camera_id` — **whose frame this polygon is drawn in.** A polygon is
  stored in normalised frame coordinates; without its camera it is meaningless.
- `cameras.zone_id` — **which area of the estate a camera watches.** A label
  two cameras on one stretch of wall legitimately share.

`pipeline/health.py` used the second to answer the first, and on the seeded
estate that gave the wrong row: the gate's **exit** camera consulted the guard
post's arming schedule rather than the zone actually in its frame, and a camera
covering two zones could only ever consult one, because the column held one id.

Migration **018** made the label `cameras.area`, free text and no foreign key.
These tests assert the resolution that replaced it — from `zones.camera_id`,
considering **all** covering zones — and they are the tests that were missing.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select, text

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@pytest.fixture
def session_factory():
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# ── the schema half: the cycle is gone ───────────────────────────────────────


@live
async def test_cameras_no_longer_point_back_at_zones(session_factory):
    """**One edge between the two tables, not two.**

    The cycle is what forced `use_alter` on the model and a two-phase insert in
    the seed. Asserted against `pg_constraint` rather than the model, because
    the model is what would be edited to "fix" this and the database is what
    would still disagree.
    """
    async with session_factory() as session:
        rows = (
            await session.execute(
                text(
                    """
                    SELECT conname, pg_get_constraintdef(oid) AS def
                      FROM pg_constraint
                     WHERE contype = 'f'
                       AND ((conrelid = 'cameras'::regclass AND confrelid = 'zones'::regclass)
                         OR (conrelid = 'zones'::regclass AND confrelid = 'cameras'::regclass))
                    """
                )
            )
        ).all()

    directions = {r.conname for r in rows}
    assert len(rows) == 1, f"expected one edge between cameras and zones, found {directions}"
    # The surviving edge must be the load-bearing one: zones → cameras.
    assert "REFERENCES cameras" in rows[0][1], (
        f"the surviving foreign key should be zones.camera_id, got {rows[0][1]!r}"
    )


@live
async def test_the_area_label_survived_the_migration(session_factory):
    """Migration 018 backfilled `area` from the zone name, so no estate lost
    the label it had. A column added and left empty would be a rename that
    threw the data away."""
    async with session_factory() as session:
        labelled = (
            await session.execute(text("SELECT count(*) FROM cameras WHERE area IS NOT NULL"))
        ).scalar()
        total = (await session.execute(text("SELECT count(*) FROM cameras"))).scalar()

    assert total > 0, "no cameras to check"
    assert labelled > 0, "every camera in this estate should carry an area label"


@live
async def test_an_area_may_be_shared_and_a_polygon_may_not(session_factory):
    """The cardinality that the single `zone_id` got backwards.

    Two cameras watching one stretch of wall share an **area**; they cannot
    share a **polygon**, because it is normalised to one frame. This asserts
    the estate actually exercises the sharing rather than merely permitting it.
    """
    from app.models.camera import Camera

    async with session_factory() as session:
        areas = (
            (await session.execute(select(Camera.area).where(Camera.area.is_not(None))))
            .scalars()
            .all()
        )

    assert len(areas) != len(set(areas)), (
        "no area is shared by two cameras, so this estate no longer exercises "
        "the cardinality D36 was about"
    )


# ── the behaviour half: FR-M02-04a reads the right rows ──────────────────────


@live
async def test_every_zone_is_reachable_from_its_camera(session_factory):
    """The resolution the consumer performs must find every configured zone.

    A zone whose `camera_id` is NULL is invisible to FR-M02-04a — its camera
    can go dark during its armed window and the loss is MEDIUM. That is a
    configuration fault rather than a code one, so this reports it as a fact
    about the estate.
    """
    async with session_factory() as session:
        orphans = (
            (
                await session.execute(
                    text("SELECT name FROM zones WHERE camera_id IS NULL AND is_active")
                )
            )
            .scalars()
            .all()
        )

    assert not orphans, (
        "these active zones are bound to no camera, so no camera loss can ever "
        f"escalate for them: {list(orphans)}"
    )


@live
async def test_a_camera_loss_consults_the_zones_in_its_own_frame(session_factory):
    """**The defect, reproduced against the real resolver.**

    Arranges a camera with a zone armed right now, asks the consumer's resolver,
    and expects True. Then re-points that zone at a *different* camera and
    expects False — because the answer must come from `zones.camera_id` and not
    from anything else that happens to be lying around.
    """
    from app.incidents.triage_consumer import TriageConsumer
    from app.models.camera import Camera
    from app.models.zone import Zone

    at = datetime(2026, 9, 20, 2, 0, tzinfo=timezone.utc)
    armed = [{"days": [0, 1, 2, 3, 4, 5, 6], "start_time": "00:00", "end_time": "23:59"}]

    async with session_factory() as session:
        # **Two cameras with no active zone of their own, in a stable order.**
        # This was `select(Camera.camera_id).limit(2)` — no ORDER BY, and an
        # assumption that the second camera covered nothing. Postgres does not
        # promise row order, and the pipeline rewrites camera rows with every
        # heartbeat, so on 2026-10-15 the second row became `Main gate — entry`,
        # which carries the seeded guard-post zone armed 00:00-23:59. The
        # resolver correctly said "armed" and the test failed on its own
        # premise. The cameras are now chosen for the property the test needs.
        zoned = select(Zone.camera_id).where(Zone.is_active.is_(True), Zone.camera_id.is_not(None))
        candidates = (
            (
                await session.execute(
                    select(Camera.camera_id)
                    .where(Camera.camera_id.not_in(zoned))
                    .order_by(Camera.name)
                    .limit(2)
                )
            )
            .scalars()
            .all()
        )
        if len(candidates) < 2:
            pytest.skip("needs two cameras with no active zone of their own")
        watched, other = candidates
        zone = Zone(
            zone_id=uuid.uuid4(),
            name=f"D36 binding probe {uuid.uuid4().hex[:6]}",
            camera_id=watched,
            polygon=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
            active_schedule=armed,
        )
        session.add(zone)
        await session.commit()

    consumer = TriageConsumer(redis=None, session_factory=session_factory)
    try:
        assert await consumer._any_covering_zone_armed(watched, at) is True, (
            "a zone drawn in this camera's frame and armed now must make the loss HIGH"
        )
        assert await consumer._any_covering_zone_armed(other, at) is False, (
            "another camera must not inherit this zone — that is the D36 defect"
        )

        # **The one-zone limit.** Give the other camera a zone that is *not*
        # armed at `at`, then a second that is. The old singular column could
        # only ever consult one, so whichever was stored decided the answer.
        async with session_factory() as session:
            session.add(
                Zone(
                    zone_id=uuid.uuid4(),
                    name=f"D36 quiet probe {uuid.uuid4().hex[:6]}",
                    camera_id=other,
                    polygon=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
                    active_schedule=[
                        {"days": [0, 1, 2, 3, 4, 5, 6], "start_time": "12:00", "end_time": "13:00"}
                    ],
                )
            )
            await session.commit()
        assert await consumer._any_covering_zone_armed(other, at) is False

        async with session_factory() as session:
            session.add(
                Zone(
                    zone_id=uuid.uuid4(),
                    name=f"D36 loud probe {uuid.uuid4().hex[:6]}",
                    camera_id=other,
                    polygon=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
                    active_schedule=armed,
                )
            )
            await session.commit()
        assert await consumer._any_covering_zone_armed(other, at) is True, (
            "with two covering zones, *any* armed one must escalate the loss"
        )
    finally:
        async with session_factory() as session:
            await session.execute(text("DELETE FROM zones WHERE name LIKE 'D36 % probe %'"))
            await session.commit()


@live
async def test_a_camera_with_no_covering_zone_is_not_armed(session_factory):
    """Absence resolves to MEDIUM, and quietly.

    The loud direction here would page Security Command about a camera covering
    a zone nobody configured.
    """
    from app.incidents.triage_consumer import TriageConsumer

    consumer = TriageConsumer(redis=None, session_factory=session_factory)
    assert (
        await consumer._any_covering_zone_armed(
            uuid.uuid4(), datetime.now(timezone.utc) + timedelta(days=1)
        )
        is False
    )


@live
async def test_the_offline_event_no_longer_carries_a_guessed_zone():
    """`health.py` must not name a zone it cannot know.

    Asserted against the constructed event rather than the database, because
    the defect was a value being *passed* — the row it came from was real, it
    just answered a different question.
    """
    from app.models.camera import Camera, CameraStatus
    from app.pipeline import health

    camera = Camera(
        camera_id=uuid.uuid4(),
        name="probe",
        rtsp_url_encrypted="x",
        gps_lat=0.0,
        gps_lng=0.0,
        area="Perimeter — north wall",
        status=CameraStatus.OFFLINE,
    )
    assert not hasattr(camera, "zone_id"), (
        "cameras carry an area label, not a zone id — migration 018"
    )

    captured = {}

    async def fake_publish(_redis, event):
        captured["event"] = event

    real, health.publish = health.publish, fake_publish
    try:
        await health._raise_camera_offline(None, camera, datetime.now(timezone.utc))
    finally:
        health.publish = real

    assert captured["event"].zone_id is None
    assert captured["event"].camera_id == camera.camera_id

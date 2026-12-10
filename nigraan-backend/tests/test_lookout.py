"""Sharing chosen people with the guards on duty (the lookout), against the running stack.

What these hold in place is the narrowness the feature promises: only the control room
shares, only people seen on the incident's own camera, never from a closed incident, only
to guards on duty, and every share and stop is audited. Each test removes what it wrote:
a lookout left in Redis would show on every demo phone for four hours.
"""

from __future__ import annotations

import os
import uuid
from datetime import timedelta

import httpx
import pytest

from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
OPEN = ("DETECTED", "PENDING_VERIFICATION", "VERIFIED", "DISPATCHED", "ACKNOWLEDGED", "ON_SCENE")
CLOSED = ("RESOLVED", "DISMISSED")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


def headers(who: str) -> dict:
    return {"Authorization": f"Bearer {signin.token(who)}"}


def _engine():
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    return engine, async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _incident(factory, statuses: tuple[str, ...]):
    """The newest incident in one of these states, read as the system (RLS)."""
    from sqlalchemy import text

    from app.db.rls import system_scope

    async with factory() as db, system_scope(db):
        row = (
            await db.execute(
                text(
                    "SELECT incident_id, camera_id, detection_time FROM incidents "
                    "WHERE status::text = ANY(:s) ORDER BY detection_time DESC LIMIT 1"
                ),
                {"s": list(statuses)},
            )
        ).first()
    if row is None:
        pytest.skip(f"no incident in {statuses} to share from")
    return row


async def _set_duty(factory, status: str) -> str:
    """Put the test guard on or off duty directly, without the duty route's side effects."""
    from sqlalchemy import text

    from app.db.rls import system_scope

    async with factory() as db, system_scope(db):
        before = (
            await db.execute(
                text("SELECT duty_status::text FROM users WHERE email = 'guard@nigraan.example'")
            )
        ).scalar_one()
        await db.execute(
            text(
                "UPDATE users SET duty_status = CAST(:s AS dutystatus) "
                "WHERE email = 'guard@nigraan.example'"
            ),
            {"s": status},
        )
        await db.commit()
    return before


@live
def test_a_guard_cannot_share():
    r = httpx.put(
        f"{E2E_URL}/incidents/{uuid.uuid4()}/lookout",
        json={"subject_sighting_ids": [str(uuid.uuid4())]},
        headers=headers("guard"),
        timeout=20,
    )
    assert r.status_code == 403


@live
async def test_a_person_not_seen_on_the_incident_camera_is_refused():
    engine, factory = _engine()
    try:
        incident = await _incident(factory, OPEN)
    finally:
        await engine.dispose()
    async with httpx.AsyncClient(timeout=20) as api:
        r = await api.put(
            f"{E2E_URL}/incidents/{incident.incident_id}/lookout",
            json={"subject_sighting_ids": [str(uuid.uuid4())]},
            headers=headers("operator"),
        )
    assert r.status_code == 400, r.text


@live
async def test_nothing_is_shared_from_a_closed_incident():
    engine, factory = _engine()
    try:
        incident = await _incident(factory, CLOSED)
    finally:
        await engine.dispose()
    async with httpx.AsyncClient(timeout=20) as api:
        r = await api.put(
            f"{E2E_URL}/incidents/{incident.incident_id}/lookout",
            json={"subject_sighting_ids": [str(uuid.uuid4())]},
            headers=headers("operator"),
        )
    assert r.status_code == 409, r.text


@live
async def test_a_share_reaches_guards_on_duty_only_is_audited_and_ends_when_stopped():
    import numpy as np
    import redis.asyncio as aioredis
    from sqlalchemy import delete, text

    from app.core.config import settings
    from app.db.rls import system_scope
    from app.models.person import PersonSighting
    from app.pipeline.reid.embedder import EMBEDDING_DIM
    from app.pipeline.reid.index import EmbeddingIndex
    from app.pipeline.reid.recorder import SightingRecorder

    class Fixed:
        def embed(self, crop):  # noqa: ARG002
            v = np.random.default_rng(91).normal(size=EMBEDDING_DIM)
            return v / np.linalg.norm(v)

    engine, factory = _engine()
    client = aioredis.from_url(settings.REDIS_URL)
    incident = await _incident(factory, OPEN)
    url = f"{E2E_URL}/incidents/{incident.incident_id}/lookout"
    ids: list = []
    duty_before = await _set_duty(factory, "ON_DUTY")
    try:
        recorder = SightingRecorder(
            incident.camera_id,
            embedder=Fixed(),
            index=EmbeddingIndex(client, ttl=timedelta(days=1)),
            session_factory=factory,
        )
        textured = np.random.default_rng(5).integers(0, 256, size=(480, 640, 3), dtype=np.uint8)
        ids = await recorder.observe(
            textured, [(10.0, 10.0, 60.0, 150.0)], at=incident.detection_time
        )
        assert ids, "the sighting should have been recorded"

        async with httpx.AsyncClient(timeout=60) as api:
            shared = await api.put(
                url, json={"subject_sighting_ids": [str(ids[0])]}, headers=headers("operator")
            )
            assert shared.status_code == 200, shared.text
            assert shared.json()["shared"] is True

            state = (await api.get(url, headers=headers("operator"))).json()
            assert state["shared"] and state["subject_sighting_ids"] == [str(ids[0])]

            on_duty = await api.get(f"{E2E_URL}/guards/me/lookouts", headers=headers("guard"))
            assert on_duty.status_code == 200, on_duty.text
            mine = [lo for lo in on_duty.json() if lo["incident_id"] == str(incident.incident_id)]
            assert mine, "a guard on duty sees the lookout"
            assert [p["subject_sighting_id"] for p in mine[0]["people"]] == [str(ids[0])]

            await _set_duty(factory, "OFF_DUTY")
            off_duty = await api.get(f"{E2E_URL}/guards/me/lookouts", headers=headers("guard"))
            assert off_duty.json() == [], "off duty, there is nothing to look out for"
            await _set_duty(factory, "ON_DUTY")

            stopped = await api.delete(url, headers=headers("operator"))
            assert stopped.status_code == 200 and stopped.json()["shared"] is False
            after = await api.get(f"{E2E_URL}/guards/me/lookouts", headers=headers("guard"))
            assert all(lo["incident_id"] != str(incident.incident_id) for lo in after.json())

        async with factory() as db, system_scope(db):
            actions = (
                (
                    await db.execute(
                        text(
                            "SELECT action FROM audit_logs WHERE details->>'incident_id' = :i "
                            "AND action LIKE 'LOOKOUT_%'"
                        ),
                        {"i": str(incident.incident_id)},
                    )
                )
                .scalars()
                .all()
            )
        assert {"LOOKOUT_SHARED", "LOOKOUT_STOPPED"} <= set(actions)
    finally:
        async with httpx.AsyncClient(timeout=20) as api:
            await api.delete(url, headers=headers("operator"))
        await _set_duty(factory, duty_before)
        if ids:
            async with factory() as db, system_scope(db):
                await db.execute(delete(PersonSighting).where(PersonSighting.sighting_id.in_(ids)))
                await db.execute(
                    text(
                        "DELETE FROM persons p WHERE NOT EXISTS "
                        "(SELECT 1 FROM person_sightings s WHERE s.person_id = p.person_id)"
                    )
                )
                await db.commit()
        await client.aclose()
        await engine.dispose()

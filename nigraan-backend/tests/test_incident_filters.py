"""The incident filters behind the persistent banners, B13 (FR-M06-11, FR-M06-04b).

A banner that shows "the incidents whose notifications failed" must show all of
them, not the ones that happen to be on the latest page, so the API filters
rather than the client. Checked live against the estate's own data: what the
API returns must be exactly what the database holds for the same condition.
One open incident is flagged for the duration of the test, so neither side can
pass by being empty, and is restored afterwards.
"""

from __future__ import annotations

import os

import httpx
import pytest
from sqlalchemy import func, select, update

from app.core.config import settings
from app.models.incident import Incident, IncidentStatus

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
CLOSED = [IncidentStatus.RESOLVED, IncidentStatus.DISMISSED]


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@pytest.fixture
def session_factory():
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    url = settings.OWNER_DATABASE_URL or settings.DATABASE_URL
    engine = create_async_engine(url, poolclass=NullPool)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _token(client: httpx.AsyncClient) -> dict[str, str]:
    r = await client.post(
        "/auth/login", json={"email": "operator@nigraan.example", "password": "nigraan-dev-1234"}
    )
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _db_count(session_factory, *conditions) -> int:
    async with session_factory() as s:
        return (
            await s.execute(select(func.count()).select_from(Incident).where(*conditions))
        ).scalar_one()


@pytest.mark.parametrize("flag", ["notification_failed", "unassignable"])
async def test_the_filter_returns_exactly_the_open_flagged_incidents(session_factory, flag):
    column = getattr(Incident, flag)
    async with session_factory() as s:
        victim = (
            await s.execute(
                select(Incident.incident_id, column).where(Incident.status.notin_(CLOSED)).limit(1)
            )
        ).first()
        assert victim is not None, "the estate has no open incident to flag"
        await s.execute(
            update(Incident).where(Incident.incident_id == victim[0]).values({flag: True})
        )
        await s.commit()
    try:
        expected = await _db_count(
            session_factory, column.is_(True), Incident.status.notin_(CLOSED)
        )
        async with httpx.AsyncClient(base_url=E2E_URL, timeout=20) as client:
            headers = await _token(client)
            r = await client.get(
                "/incidents",
                params={flag: "true", "open": "true", "page_size": 100},
                headers=headers,
            )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["total"] == expected >= 1
        assert all(
            item[flag] and item["status"] not in {"RESOLVED", "DISMISSED"} for item in body["items"]
        )
        assert (
            str(victim[0]) in {item["incident_id"] for item in body["items"]} or body["total"] > 100
        )
    finally:
        async with session_factory() as s:
            await s.execute(
                update(Incident).where(Incident.incident_id == victim[0]).values({flag: victim[1]})
            )
            await s.commit()


async def test_without_the_filters_nothing_changes(session_factory):
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=20) as client:
        headers = await _token(client)
        r = await client.get("/incidents", params={"page_size": 1}, headers=headers)
    assert r.json()["total"] == await _db_count(session_factory)

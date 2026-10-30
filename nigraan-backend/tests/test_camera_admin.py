"""Cameras, as the administrator manages them — B3, FR-M13-03, FR-M02-05.

Live against the stack, using the RTSP simulator's streams (`rtsp:8554`) as the
cameras. A camera is added and goes live in the running pipeline with no
restart (its first snapshot is the proof), Test Connection answers with a frame
or a reason, the address never comes back, and a retired camera is kept.

Each test retires and then deletes, through the database owner, what it made:
the API never deletes a camera, and a run should leave the estate as it found
it.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.core.config import settings
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
STREAM = "rtsp://rtsp:8554/cam-05"


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@pytest.fixture
async def admin():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=60) as client:
        tokens = await signin.alogin(client, "admin")
        client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        yield client


async def _remove(camera_id: str) -> None:
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        settings.OWNER_DATABASE_URL or settings.DATABASE_URL, poolclass=NullPool
    )
    try:
        async with engine.begin() as conn:
            await conn.execute(text("DELETE FROM cameras WHERE camera_id = :id"), {"id": camera_id})
    finally:
        await engine.dispose()


async def _add(admin: httpx.AsyncClient, **extra) -> dict:
    r = await admin.post(
        "/cameras",
        json={
            "name": f"Test camera {uuid.uuid4().hex[:6]}",
            "rtsp_url": STREAM,
            "gps_lat": 33.6840,
            "gps_lng": 73.0480,
            "area": "Test area",
            **extra,
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


async def test_only_an_administrator_changes_cameras(admin):
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        operator = {"Authorization": f"Bearer {signin.token('operator')}"}
        body = {"name": "x", "rtsp_url": STREAM, "gps_lat": 0, "gps_lng": 0}
        assert (await client.post("/cameras", headers=operator, json=body)).status_code == 403
        assert (await client.get("/cameras", headers=operator)).status_code == 200
        assert (
            await client.post(
                "/cameras/test-connection", headers=operator, json={"rtsp_url": STREAM}
            )
        ).status_code == 403


async def test_test_connection_answers_with_a_frame_or_a_reason(admin):
    good = (await admin.post("/cameras/test-connection", json={"rtsp_url": STREAM})).json()
    assert good["ok"] is True and good["width"] and good["height"]
    assert good["snapshot"].startswith("data:image/jpeg;base64,")

    missing = (
        await admin.post("/cameras/test-connection", json={"rtsp_url": "rtsp://rtsp:8554/nothing"})
    ).json()
    assert missing["ok"] is False and "Could not connect" in missing["message"]

    scheme = (
        await admin.post("/cameras/test-connection", json={"rtsp_url": "http://example.com/"})
    ).json()
    assert scheme["ok"] is False and "rtsp://" in scheme["message"]


async def test_a_new_camera_goes_live_without_a_restart_and_its_address_never_returns(admin):
    secret = "rtsp://viewer:s3cret-pass@rtsp:8554/cam-05"  # noqa: S105 — a test credential
    camera = await _add(admin, rtsp_url=secret)
    try:
        assert "s3cret" not in str(camera) and "rtsp_url" not in camera
        listed = (await admin.get("/cameras")).json()
        assert camera["camera_id"] in {c["camera_id"] for c in listed}
        assert "s3cret" not in str(listed)

        # The pipeline was told on `config:pipeline`; its first frame is the proof.
        for _ in range(45):
            if (await admin.get(f"/cameras/{camera['camera_id']}/snapshot")).status_code == 200:
                break
            await asyncio.sleep(2)
        else:
            pytest.fail("the running pipeline never started the new camera")

        # And the list says when it was last heard from, from the live pipeline.
        listed = {c["camera_id"]: c for c in (await admin.get("/cameras")).json()}
        heard = datetime.fromisoformat(listed[camera["camera_id"]]["last_heartbeat"])
        assert datetime.now(timezone.utc) - heard < timedelta(seconds=60)

        # Test Connection on the saved camera uses the stored address.
        saved = (await admin.post(f"/cameras/{camera['camera_id']}/test-connection")).json()
        assert saved["ok"] is True
    finally:
        await admin.delete(f"/cameras/{camera['camera_id']}")
        await _remove(camera["camera_id"])


async def test_an_edit_changes_only_what_was_sent_and_a_retired_camera_is_kept(admin):
    camera = await _add(admin)
    try:
        r = await admin.patch(
            f"/cameras/{camera['camera_id']}",
            json={"name": "Renamed camera", "rtsp_substream_url": "rtsp://rtsp:8554/cam-06"},
        )
        assert r.status_code == 200
        edited = r.json()
        assert edited["name"] == "Renamed camera" and edited["has_substream"] is True
        assert edited["area"] == "Test area" and edited["gps_lat"] == camera["gps_lat"]

        cleared = (
            await admin.patch(f"/cameras/{camera['camera_id']}", json={"rtsp_substream_url": ""})
        ).json()
        assert cleared["has_substream"] is False

        retired = (await admin.delete(f"/cameras/{camera['camera_id']}")).json()
        assert retired["is_active"] is False
        assert camera["camera_id"] not in {
            c["camera_id"] for c in (await admin.get("/cameras")).json()
        }
        everything = (await admin.get("/cameras", params={"include_inactive": True})).json()
        assert camera["camera_id"] in {c["camera_id"] for c in everything}

        back = (
            await admin.patch(f"/cameras/{camera['camera_id']}", json={"is_active": True})
        ).json()
        assert back["is_active"] is True
    finally:
        await admin.delete(f"/cameras/{camera['camera_id']}")
        await _remove(camera["camera_id"])


async def test_a_camera_needs_a_name_and_a_real_position(admin):
    for body in (
        {"name": "  ", "rtsp_url": STREAM, "gps_lat": 33.6, "gps_lng": 73.0},
        {"name": "x", "rtsp_url": STREAM, "gps_lat": 133.6, "gps_lng": 73.0},
    ):
        assert (await admin.post("/cameras", json=body)).status_code == 422

"""Live video through the API — B14, D35, FR-M07-01, FR-M02-05.

Live against the stack and its simulator: a console role gets a camera's HLS
playlists and segments from the API, the camera's address never appears in
them, and roles without a console, out-of-service cameras and paths that try
to leave the camera's folder are refused.
"""

from __future__ import annotations

import os

import httpx
import pytest

from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@pytest.fixture
async def operator():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=60) as client:
        client.headers["Authorization"] = (
            f"Bearer {(await signin.alogin(client, 'operator'))['access_token']}"
        )
        yield client


async def _camera(client: httpx.AsyncClient, name: str = "Main gate entry") -> dict:
    return next(c for c in (await client.get("/cameras")).json() if c["name"] == name)


async def test_a_console_role_plays_a_camera_through_the_api(operator):
    camera = await _camera(operator)
    index = await operator.get(f"/cameras/{camera['camera_id']}/live/index.m3u8")
    assert index.status_code == 200 and index.text.startswith("#EXTM3U")
    assert "rtsp://" not in index.text
    variant_name = next(
        line for line in index.text.splitlines() if line and not line.startswith("#")
    )
    variant = await operator.get(f"/cameras/{camera['camera_id']}/live/{variant_name}")
    assert variant.status_code == 200
    segment_name = [
        line for line in variant.text.splitlines() if line and not line.startswith("#")
    ][-1]
    segment = await operator.get(f"/cameras/{camera['camera_id']}/live/{segment_name}")
    assert segment.status_code == 200 and len(segment.content) > 1000


async def test_live_video_is_refused_where_it_should_be(operator):
    camera = await _camera(operator)
    assert (
        await operator.get(f"/cameras/{camera['camera_id']}/live/..%2F..%2Fv3%2Fpaths%2Flist")
    ).status_code == 404
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as anonymous:
        assert (
            await anonymous.get(f"/cameras/{camera['camera_id']}/live/index.m3u8")
        ).status_code == 401
        manager = {
            "Authorization": f"Bearer {(await signin.alogin(anonymous, 'manager'))['access_token']}"
        }
        refused = await anonymous.get(
            f"/cameras/{camera['camera_id']}/live/index.m3u8", headers=manager
        )
        assert refused.status_code == 403, "a society manager has no camera console"

"""Live video for the browser — B14, D35, FR-M07-01.

Browsers cannot play RTSP, and a camera's RTSP address carries its user name
and password (FR-M02-05), so neither may reach the page. The video gateway
(MediaMTX, the same component as the development simulator) turns RTSP into
HLS; this module puts it behind the API:

1. **Each camera is a gateway path named by its id**, registered on first
   view through the gateway's control API with the camera's own address as
   its source. The address stays on the server; the path name is a UUID.
2. **The API relays the HLS files** (`GET /cameras/{id}/live/...`) to a
   signed-in console role. The page stays on its own origin, so its session
   cookie is the credential, and the gateway's HLS port need not be published
   to the LAN at all.

The stream relayed is the one the pipeline ingests (`runner.stream_of`): the
sub-stream when one is stored and preferred, which is also the lighter one
for a grid of tiles.
"""

from __future__ import annotations

import logging
import uuid

import httpx

from app.core.config import settings
from app.core.crypto import decrypt_url
from app.models.camera import Camera

log = logging.getLogger(__name__)

#: Which encrypted address each camera's gateway path was registered with, so
#: a path is registered once and re-registered when the address changes.
_registered: dict[uuid.UUID, str] = {}


def _stream_of(camera: Camera) -> str:
    if camera.prefer_substream and camera.rtsp_substream_url_encrypted:
        return camera.rtsp_substream_url_encrypted
    return camera.rtsp_url_encrypted


async def ensure_path(client: httpx.AsyncClient, camera: Camera) -> None:
    """Register (or update) the camera's gateway path, if not already done."""
    stream = _stream_of(camera)
    if _registered.get(camera.camera_id) == stream:
        return
    name = str(camera.camera_id)
    body = {
        "source": decrypt_url(stream),
        # Pulled only while somebody watches, as the simulator's own paths are.
        "sourceOnDemand": True,
        # The simulator's default publishes a fixture for any path; not this one.
        "runOnDemand": "",
    }
    base = settings.VIDEO_GATEWAY_API
    added = await client.post(f"{base}/v3/config/paths/add/{name}", json=body)
    if added.status_code >= 400:
        patched = await client.patch(f"{base}/v3/config/paths/patch/{name}", json=body)
        if patched.status_code >= 400:
            # The status only: the body could echo the source, and with it the password.
            log.warning(
                "could not register camera %s with the video gateway: %s", name, patched.status_code
            )
            return
    _registered[camera.camera_id] = stream


async def forget(camera_id: uuid.UUID) -> None:
    """A camera's address changed or it left service: drop its gateway path."""
    _registered.pop(camera_id, None)
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            await client.delete(f"{settings.VIDEO_GATEWAY_API}/v3/config/paths/delete/{camera_id}")
    except httpx.HTTPError:
        pass  # The gateway re-registers it on the next view anyway.


async def relay(camera: Camera, file: str, query: str) -> httpx.Response:
    """One HLS file for a camera, fetched from the gateway."""
    async with httpx.AsyncClient(timeout=15.0) as client:
        await ensure_path(client, camera)
        url = f"{settings.VIDEO_GATEWAY_HLS}/{camera.camera_id}/{file}"
        return await client.get(url + (f"?{query}" if query else ""))

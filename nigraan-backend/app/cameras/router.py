"""
Camera endpoints — /cameras/*

Reading is for the operator, command and administrator; adding, changing,
testing and retiring a camera are the administrator's (B3, FR-M13-03). Every
change is audited and published on `config:pipeline` as `cameras`, which the
running pipeline already listens for, so a new camera goes live, and a retired
one stops, without a restart. The stream addresses carry credentials and are
write-only: encrypted on the way in and never returned (FR-M02-05).
"""

import json
import uuid
from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.cameras import live
from app.cameras.connection import Probe, test_connection
from app.core.crypto import decrypt_url, encrypt_url
from app.db.session import get_db
from app.models.camera import Camera
from app.models.user import User, UserRole
from app.pipeline.config_channel import publish_config_change
from app.pipeline.snapshots import HEARTBEAT_KEY, snapshot_key
from app.schemas.camera import (
    CameraCreate,
    CameraOut,
    CameraUpdate,
    ConnectionResult,
    ConnectionTest,
)
from app.utils.audit import audit_log, client_ip
from app.utils.redis_client import get_redis

router = APIRouter(prefix="/cameras", tags=["cameras"])

_ALLOWED = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)
Admin = Annotated[User, Depends(require_role(UserRole.ADMIN))]
Db = Annotated[AsyncSession, Depends(get_db)]


def _result(probe: Probe) -> ConnectionResult:
    return ConnectionResult(
        ok=probe.ok,
        message=probe.message,
        width=probe.width,
        height=probe.height,
        snapshot=probe.snapshot,
    )


async def _camera(db: AsyncSession, camera_id: uuid.UUID) -> Camera:
    camera = (
        await db.execute(select(Camera).where(Camera.camera_id == camera_id))
    ).scalar_one_or_none()
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    return camera


async def _changed(
    db: AsyncSession, request: Request, admin: User, action: str, camera: Camera, **details
) -> None:
    """Audit, commit, then tell the pipeline, in that order: it re-reads the database."""
    await audit_log(
        db,
        action=action,
        user_id=admin.user_id,
        ip_address=client_ip(request),
        details={"camera_id": str(camera.camera_id), "name": camera.name, **details},
    )
    await db.commit()
    await publish_config_change(await get_redis(), "cameras")


@router.post("/test-connection", response_model=ConnectionResult)
async def test_new_connection(body: ConnectionTest, admin: Admin) -> ConnectionResult:
    """Test Connection for an address not yet saved: one frame, or why not."""
    return _result(await test_connection(body.rtsp_url))


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED)
async def create_camera(body: CameraCreate, request: Request, admin: Admin, db: Db) -> Camera:
    sub = (body.rtsp_substream_url or "").strip()
    camera = Camera(
        name=body.name,
        rtsp_url_encrypted=encrypt_url(body.rtsp_url.strip()),
        rtsp_substream_url_encrypted=encrypt_url(sub) if sub else None,
        gps_lat=body.gps_lat,
        gps_lng=body.gps_lng,
        area=(body.area or "").strip() or None,
        prefer_substream=body.prefer_substream,
    )
    db.add(camera)
    await db.flush()
    await _changed(db, request, admin, "CAMERA_CREATED", camera)
    return camera


async def _heard() -> dict[str, datetime]:
    """When the running pipeline last heard from each camera it can see.

    `cameras.last_heartbeat` is written only on a health transition, which
    keeps the database quiet but leaves the column days old for a camera that
    has been healthy all along. The pipeline's own snapshot (`pipeline:health`,
    every 10 s, gone after 35 s if the pipeline stops) is the live answer: its
    time, for every camera in it that is not offline.
    """
    raw = await (await get_redis()).get(HEARTBEAT_KEY)
    if raw is None:
        return {}
    try:
        snapshot = json.loads(raw)
        at = datetime.fromisoformat(snapshot["ts"])
        return {
            camera_id: at
            for camera_id, health in snapshot.get("cameras", {}).items()
            if health.get("status") != "OFFLINE"
        }
    except (ValueError, KeyError, TypeError):
        return {}


def _out(camera: Camera, heard: dict[str, datetime]) -> CameraOut:
    out = CameraOut.model_validate(camera)
    live = heard.get(str(camera.camera_id))
    return out.model_copy(update={"last_heartbeat": live}) if live else out


@router.get("", response_model=list[CameraOut])
async def list_cameras(
    current_user: Annotated[User, Depends(require_role(*_ALLOWED))],
    db: Annotated[AsyncSession, Depends(get_db)],
    include_inactive: bool = False,
):
    query = select(Camera)
    if not include_inactive:
        query = query.where(Camera.is_active == True)  # noqa: E712
    result = await db.execute(query.order_by(Camera.name))
    heard = await _heard()
    return [_out(c, heard) for c in result.scalars().all()]


@router.get("/{camera_id}", response_model=CameraOut)
async def get_camera(
    camera_id: uuid.UUID,
    current_user: Annotated[User, Depends(require_role(*_ALLOWED))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(select(Camera).where(Camera.camera_id == camera_id))
    camera = result.scalar_one_or_none()
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    return camera


@router.patch("/{camera_id}", response_model=CameraOut)
async def update_camera(
    camera_id: uuid.UUID, body: CameraUpdate, request: Request, admin: Admin, db: Db
) -> Camera:
    """Only the fields sent change. A new address, or a change of stream,
    restarts that camera's pipeline; nothing else does."""
    camera = await _camera(db, camera_id)
    sent = body.model_fields_set
    changed: list[str] = []
    for field in ("name", "gps_lat", "gps_lng", "prefer_substream", "is_active"):
        value = getattr(body, field)
        if field in sent and value is not None and value != getattr(camera, field):
            setattr(camera, field, value)
            changed.append(field)
    if "area" in sent:
        area = (body.area or "").strip() or None
        if area != camera.area:
            camera.area = area
            changed.append("area")
    if "rtsp_url" in sent and body.rtsp_url:
        camera.rtsp_url_encrypted = encrypt_url(body.rtsp_url.strip())
        changed.append("rtsp_url")
    if "rtsp_substream_url" in sent:
        sub = (body.rtsp_substream_url or "").strip()
        camera.rtsp_substream_url_encrypted = encrypt_url(sub) if sub else None
        changed.append("rtsp_substream_url")
    if changed:
        # Field names only: the addresses themselves never reach the log.
        await _changed(db, request, admin, "CAMERA_UPDATED", camera, changed=changed)
        if {"rtsp_url", "rtsp_substream_url", "prefer_substream", "is_active"} & set(changed):
            await live.forget(camera.camera_id)
    return camera


@router.delete("/{camera_id}", response_model=CameraOut)
async def retire_camera(camera_id: uuid.UUID, request: Request, admin: Admin, db: Db) -> Camera:
    """Take a camera out of service. Kept, not deleted: its incidents and
    evidence still name it. `PATCH` with `is_active` brings it back."""
    camera = await _camera(db, camera_id)
    if camera.is_active:
        camera.is_active = False
        await _changed(db, request, admin, "CAMERA_RETIRED", camera)
        await live.forget(camera.camera_id)
    return camera


@router.post("/{camera_id}/test-connection", response_model=ConnectionResult)
async def test_saved_connection(camera_id: uuid.UUID, admin: Admin, db: Db) -> ConnectionResult:
    """Test Connection for a saved camera, on the stream it ingests, with the
    stored address the administrator never has to see or type again."""
    camera = await _camera(db, camera_id)
    url = camera.rtsp_url_encrypted
    if camera.prefer_substream and camera.rtsp_substream_url_encrypted:
        url = camera.rtsp_substream_url_encrypted
    return _result(await test_connection(decrypt_url(url)))


@router.get(
    "/{camera_id}/live/{file:path}",
    response_class=Response,
    responses={200: {"description": "An HLS playlist or segment for the camera's live video"}},
)
async def camera_live(
    camera_id: uuid.UUID,
    file: str,
    request: Request,
    _user: Annotated[User, Depends(require_role(*_ALLOWED))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """Live video, relayed from the video gateway as HLS (B14, FR-M07-01).

    Start at `index.m3u8`; the playlists name their own segments relatively,
    so a player that loads this address fetches the rest through here too, on
    the page's own origin and session. The camera's address never leaves the
    server: the gateway pulls it, under a path named by the camera's id.
    """
    camera = await _camera(db, camera_id)
    if not camera.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Camera is out of service"
        )
    if ".." in file or file.startswith("/"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    try:
        upstream = await live.relay(camera, file, request.url.query)
    except httpx.HTTPError as err:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail="The video gateway did not answer."
        ) from err
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type"),
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/{camera_id}/snapshot",
    response_class=Response,
    responses={
        200: {"content": {"image/jpeg": {}}, "description": "The camera's most recent frame"},
        404: {"description": "No camera, or no recent frame from it"},
    },
)
async def camera_snapshot(
    camera_id: uuid.UUID,
    _user: Annotated[User, Depends(require_role(*_ALLOWED))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Response:
    """A still frame to draw zone polygons on — FR-M07-09, closes **D35**.

    **Served from what the pipeline already decoded**, not from a connection
    this handler opens. Opening RTSP here would double the stream load on the
    camera and put a blocking decode inside a request handler; M03 holds a
    current frame for every camera and republishes it on its heartbeat.

    **404 rather than a placeholder when there is no frame.** The zone editor
    must be able to tell "this camera is down" from "this is what the camera
    sees" — drawing a polygon on a grey rectangle produces a zone aimed at
    nothing, and nothing about the result would look wrong.
    """
    camera = (
        await db.execute(select(Camera).where(Camera.camera_id == camera_id))
    ).scalar_one_or_none()
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")

    redis = await get_redis()
    frame = await redis.get(snapshot_key(camera_id))
    if frame is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No recent frame from this camera. It may be offline, or the pipeline may not be running.",
        )

    return Response(
        content=frame,
        media_type="image/jpeg",
        # Frames are republished on the pipeline heartbeat; a cached one would
        # let an operator draw a zone against a scene that has since changed.
        headers={"Cache-Control": "no-store"},
    )

"""
Camera endpoints — /cameras/*
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.models.camera import Camera
from app.models.user import User, UserRole
from app.pipeline.snapshots import snapshot_key
from app.schemas.camera import CameraOut
from app.utils.redis_client import get_redis

router = APIRouter(prefix="/cameras", tags=["cameras"])

_ALLOWED = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)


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
    return list(result.scalars().all())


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

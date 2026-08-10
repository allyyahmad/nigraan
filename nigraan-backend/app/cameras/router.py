"""
Camera endpoints — /cameras/*
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.models.camera import Camera
from app.models.user import User, UserRole
from app.schemas.camera import CameraOut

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

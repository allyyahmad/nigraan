"""`GET /system/status`: what every dashboard's header needs on load (B12),
and the plain-language status page's facts (B5, FR-M13-09).

Readable by every signed-in role, guards included, because NFR-PART-3 puts the
partition banner on the mobile app as well as both dashboards. After the first
read a client follows the link on the socket (`system:uplink`) instead of
polling. Not readable anonymously: camera counts and link state are
reconnaissance for anyone who reaches the LAN (FR-M13-09).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.system import health, uplink
from app.utils.redis_client import get_redis

router = APIRouter(prefix="/system", tags=["system"])


class UplinkOut(BaseModel):
    """`unknown` until the first probe, or when no probe targets are configured."""

    state: Literal["up", "down", "unknown"]
    since: datetime | None
    checked_at: datetime | None


class CamerasOut(BaseModel):
    #: Cameras in service, and those not reported offline.
    total: int
    watching: int


class DetectionOut(BaseModel):
    #: Whether the pipeline's heartbeat is fresh, and when it was last heard.
    running: bool
    checked_at: datetime | None


class StorageOut(BaseModel):
    total_bytes: int
    free_bytes: int
    #: The training export's size (FR-M10-09b); None where it is not mounted.
    export_bytes: int | None


class SystemStatus(BaseModel):
    uplink: UplinkOut
    cameras: CamerasOut | None = None
    detection: DetectionOut | None = None
    storage: StorageOut | None = None


@router.get("/status", response_model=SystemStatus)
async def system_status(
    _: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
) -> SystemStatus:
    state = await uplink.current(redis)
    total, watching = await health.camera_counts(db)
    beat = await health.pipeline_heartbeat(redis)
    disk_total, disk_free = health.disk()
    return SystemStatus(
        uplink=UplinkOut(state=state.state, since=state.since, checked_at=state.checked_at),
        cameras=CamerasOut(total=total, watching=watching),
        detection=DetectionOut(
            running=beat is not None,
            checked_at=datetime.fromisoformat(beat["ts"]) if beat else None,
        ),
        storage=StorageOut(
            total_bytes=disk_total, free_bytes=disk_free, export_bytes=health.export_bytes()
        ),
    )

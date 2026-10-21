"""`GET /system/status`: what every dashboard's header needs on load (B12).

Readable by every signed-in role, guards included, because NFR-PART-3 puts the
partition banner on the mobile app as well as both dashboards. After the first
read a client follows changes on the socket (`system:uplink`) instead of
polling.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.auth.deps import get_current_user
from app.models.user import User
from app.system import uplink
from app.utils.redis_client import get_redis

router = APIRouter(prefix="/system", tags=["system"])


class UplinkOut(BaseModel):
    """`unknown` until the first probe, or when no probe targets are configured."""

    state: Literal["up", "down", "unknown"]
    since: datetime | None
    checked_at: datetime | None


class SystemStatus(BaseModel):
    uplink: UplinkOut


@router.get("/status", response_model=SystemStatus)
async def system_status(
    _: Annotated[User, Depends(get_current_user)],
    redis=Depends(get_redis),
) -> SystemStatus:
    state = await uplink.current(redis)
    return SystemStatus(
        uplink=UplinkOut(state=state.state, since=state.since, checked_at=state.checked_at)
    )

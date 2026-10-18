"""`GET /admin/health` — the administrator's service health (B5, FR-M13-07).

Each service's state from a signal it already gives off, the detection queue,
the machine's load and memory, and the disk (`app/system/health.py`). Docker
restart policies and health checks still do the supervising; this shows the
result in one place.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.models.user import User, UserRole
from app.system.health import service_health
from app.utils.redis_client import get_redis

router = APIRouter(prefix="/admin/health", tags=["admin"])


class ServiceOut(BaseModel):
    name: str
    state: str
    detail: str


class HealthOut(BaseModel):
    services: list[ServiceOut]
    queue_length: int | None
    queue_pending: int | None
    streams_connected: int | None
    streams_total: int | None
    load_1m: float | None
    cpu_count: int | None
    memory_used_fraction: float | None
    disk_total_bytes: int
    disk_free_bytes: int


@router.get("", response_model=HealthOut)
async def admin_health(
    _: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis=Depends(get_redis),
) -> HealthOut:
    h = await service_health(db, redis)
    return HealthOut(
        services=[ServiceOut(name=s.name, state=s.state, detail=s.detail) for s in h.services],
        queue_length=h.queue_length,
        queue_pending=h.queue_pending,
        streams_connected=h.streams_connected,
        streams_total=h.streams_total,
        load_1m=h.load_1m,
        cpu_count=h.cpu_count,
        memory_used_fraction=h.memory_used_fraction,
        disk_total_bytes=h.disk_total_bytes,
        disk_free_bytes=h.disk_free_bytes,
    )

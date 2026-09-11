"""Zone CRUD — FR-M13-04, FR-M07-09, task 3.7.

M13 owns the records; M07's editor draws the polygons. Every mutation publishes
on `config:pipeline` so the rule engine picks it up **within 5 seconds without a
restart**, which both requirements state and which is the difference between a
zone editor and a zone editor that works.

**Deletes are soft.** `is_active = false` rather than a `DELETE`, because
incidents already raised carry a `zone_id` and stripping the row would leave
them pointing at nothing. The rule engine skips inactive zones, so a soft delete
disarms the zone immediately — the operator sees the behaviour they asked for
while the history stays resolvable.
"""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.models.user import User, UserRole
from app.models.zone import Zone
from app.pipeline.config_channel import publish_config_change
from app.schemas.zone import ZoneCreate, ZoneOut, ZoneUpdate
from app.utils.audit import audit_log, client_ip
from app.utils.redis_client import get_redis

router = APIRouter(prefix="/zones", tags=["zones"])

# Reading a zone is part of rendering the operator's own surface.
_READERS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)
# FR-M07-09 puts the editor in the operator's hands; M13 owns the records, so
# an administrator can edit them too. A guard has no zone editor.
_EDITORS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)


async def _get_or_404(zone_id: uuid.UUID, db: AsyncSession) -> Zone:
    zone = (await db.execute(select(Zone).where(Zone.zone_id == zone_id))).scalar_one_or_none()
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    return zone


async def _announce(
    db: AsyncSession, request: Request, user: User, action: str, zone: Zone
) -> None:
    """Audit the edit, then tell the pipeline.

    **A bad zone is bad alerts until somebody edits it** — risk M03-R6 — and
    because Intrusion is deterministic there is no confidence score to filter
    the noise out afterwards. So who changed which polygon, and when, is worth
    the row.
    """
    await audit_log(
        db,
        action=action,
        user_id=user.user_id,
        ip_address=client_ip(request),
        details={
            "zone_id": str(zone.zone_id),
            "name": zone.name,
            "priority": zone.default_priority.value,
            "is_active": zone.is_active,
            "vertices": len(zone.polygon or []),
            "windows": len(zone.active_schedule or []),
        },
    )
    await db.commit()
    await publish_config_change(await get_redis(), "zones")


@router.get("", response_model=list[ZoneOut])
async def list_zones(
    _user: Annotated[User, Depends(require_role(*_READERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    include_inactive: bool = False,
) -> list[Zone]:
    """Every zone. Inactive ones are excluded unless asked for — the editor
    wants them, the rule engine never does."""
    query = select(Zone).order_by(Zone.created_at)
    if not include_inactive:
        query = query.where(Zone.is_active.is_(True))
    return list((await db.execute(query)).scalars().all())


@router.get("/{zone_id}", response_model=ZoneOut)
async def get_zone(
    zone_id: uuid.UUID,
    _user: Annotated[User, Depends(require_role(*_READERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Zone:
    return await _get_or_404(zone_id, db)


@router.post("", response_model=ZoneOut, status_code=status.HTTP_201_CREATED)
async def create_zone(
    body: ZoneCreate,
    request: Request,
    user: Annotated[User, Depends(require_role(*_EDITORS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Zone:
    """Geometry and hours are validated by `ZoneCreate` before reaching here.

    That validation is the only cheap place to catch a malformed zone: after
    this point a wrong polygon is a stream of false intrusions that nothing
    downstream can distinguish from real ones.
    """
    zone = Zone(**body.model_dump())
    db.add(zone)
    await db.flush()
    await _announce(db, request, user, "ZONE_CREATED", zone)
    return zone


@router.patch("/{zone_id}", response_model=ZoneOut)
async def update_zone(
    zone_id: uuid.UUID,
    body: ZoneUpdate,
    request: Request,
    user: Annotated[User, Depends(require_role(*_EDITORS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Zone:
    zone = await _get_or_404(zone_id, db)

    # `exclude_unset` so the editor can save one field without blanking the
    # rest — a PATCH that sent every field would let a stale form overwrite an
    # edit somebody else just made.
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(zone, field, value)

    await db.flush()
    await _announce(db, request, user, "ZONE_UPDATED", zone)
    return zone


@router.delete("/{zone_id}", response_model=ZoneOut)
async def deactivate_zone(
    zone_id: uuid.UUID,
    request: Request,
    user: Annotated[User, Depends(require_role(*_EDITORS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Zone:
    """Soft delete: the zone stops arming, and history keeps its reference.

    Returns the zone rather than 204 so the client can show it as disarmed
    without a second request.
    """
    zone = await _get_or_404(zone_id, db)
    zone.is_active = False
    await db.flush()
    await _announce(db, request, user, "ZONE_DEACTIVATED", zone)
    return zone

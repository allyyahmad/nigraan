"""Reporting what the system missed — FR-M07-08, task 4.7.

**This is the only thing in the system that measures recall.** Verifications and
dismissals both answer "of the things we alerted on, how many were real" — that
is precision, and a model tuned to stay silent scores perfectly on it. Risk R11
is that four gates in series each shave recall and nothing notices, because
nothing is asking. This endpoint is the asking.

**The record is written first and the clip is asked for second, and the order is
the design.** The clip can only come from the pipeline's ring buffer, and the
buffer may have moved on — an operator reporting yesterday's break-in will never
get one. If the clip were a precondition, those reports would be refused, and
the reports that are refused are exactly the ones about events old enough that
the system's silence went unnoticed longest. So the row is committed regardless
and the clip is attached if it can be.

**`clip_expected` is advisory and honest about being so.** It compares the
requested time against the camera's live buffer extent from the pipeline
heartbeat. That extent is up to ten seconds stale and the buffer keeps moving,
so it answers "worth looking for one" rather than "there will be one".
"""

from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.evidence.storage import ObjectStore
from app.missed.requests import MissedClipRequest, clip_key, request_clip
from app.models.camera import Camera
from app.models.metrics import MissedDetection
from app.models.user import User, UserRole
from app.pipeline.snapshots import HEARTBEAT_KEY
from app.schemas.missed import MissedDetectionCreate, MissedDetectionOut, MissedDetectionPage
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

router = APIRouter(prefix="/missed-detections", tags=["missed-detections"])

#: Who may report a miss. A guard is dispatched to a place and does not watch
#: the wall; the people who do are the ones who can see that nothing fired.
_REPORTERS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN)

_store = ObjectStore()


async def _buffer_covers(redis: aioredis.Redis, camera_id: uuid.UUID, moment: datetime) -> bool:
    """Whether the camera's ring buffer still holds this instant.

    Read from the pipeline heartbeat rather than asked of the pipeline: the API
    has no way to reach that process, and a question worth a round trip is not
    worth blocking a request on.
    """
    try:
        raw = await redis.get(HEARTBEAT_KEY)
        if not raw:
            return False
        health = json.loads(raw)
        camera = (health.get("cameras") or {}).get(str(camera_id))
        if not camera:
            return False
        seconds = camera.get("buffer_seconds") or 0.0
        if seconds <= 0:
            return False
        published = datetime.fromisoformat(health["ts"]) if health.get("ts") else None
        newest = published or datetime.now(timezone.utc)
        if newest.tzinfo is None:
            newest = newest.replace(tzinfo=timezone.utc)
        return newest - timedelta(seconds=seconds) <= moment <= newest + timedelta(seconds=30)
    except Exception:
        # Advisory only. A heartbeat that is missing or malformed must not fail
        # the report — the record is the part that matters.
        log.debug("could not judge buffer coverage for %s", camera_id, exc_info=True)
        return False


def _render(row: MissedDetection, *, clip_expected: bool = False) -> MissedDetectionOut:
    out = MissedDetectionOut.model_validate(row)
    out.clip_expected = clip_expected
    if row.clip_url:
        # Pre-signed, exactly like an incident's clip — the storage key never
        # leaves the server.
        out.clip_url = _store.presign(row.clip_url)
    return out


@router.post("", response_model=MissedDetectionOut, status_code=status.HTTP_201_CREATED)
async def report_missed_detection(
    body: MissedDetectionCreate,
    user: Annotated[User, Depends(require_role(*_REPORTERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> MissedDetectionOut:
    """Record a real event the system did not alert on, and ask for its clip."""
    camera = (
        await db.execute(select(Camera.camera_id).where(Camera.camera_id == body.camera_id))
    ).scalar_one_or_none()
    if camera is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")

    moment = body.event_ts or datetime.now(timezone.utc)
    row = MissedDetection(
        user_id=user.user_id,
        camera_id=body.camera_id,
        event_ts=moment,
        crime_class=body.crime_class,
    )
    db.add(row)
    # Committed **before** the clip is requested. The consumer looks the row up
    # by id to attach the key, and a request published inside an open
    # transaction can be picked up and fail to find it.
    await db.commit()
    await db.refresh(row)

    expected = await _buffer_covers(redis, body.camera_id, moment)
    try:
        await request_clip(
            redis,
            MissedClipRequest(missed_id=row.missed_id, camera_id=body.camera_id, event_ts=moment),
        )
    except Exception:
        # The report stands. Losing the clip request costs a training example;
        # losing the report would cost the recall measurement it exists for.
        log.exception("could not request a clip for missed report %s", row.missed_id)
        expected = False

    log.info(
        "missed detection reported by %s: %s on camera %s at %s",
        user.email,
        body.crime_class.value,
        body.camera_id,
        moment.isoformat(timespec="seconds"),
    )
    return _render(row, clip_expected=expected)


@router.get("", response_model=MissedDetectionPage)
async def list_missed_detections(
    _user: Annotated[User, Depends(require_role(*_REPORTERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    camera_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MissedDetectionPage:
    """Newest first — what the system has been told it missed."""
    query = select(MissedDetection)
    counter = select(func.count()).select_from(MissedDetection)
    if camera_id is not None:
        query = query.where(MissedDetection.camera_id == camera_id)
        counter = counter.where(MissedDetection.camera_id == camera_id)

    total = (await db.execute(counter)).scalar_one()
    rows = (
        (
            await db.execute(
                query.order_by(MissedDetection.event_ts.desc()).limit(limit).offset(offset)
            )
        )
        .scalars()
        .all()
    )
    return MissedDetectionPage(items=[_render(r) for r in rows], total=total)


@router.get("/{missed_id}", response_model=MissedDetectionOut)
async def get_missed_detection(
    missed_id: uuid.UUID,
    _user: Annotated[User, Depends(require_role(*_REPORTERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MissedDetectionOut:
    """One report — what a client polls while the clip is being cut."""
    row = (
        await db.execute(select(MissedDetection).where(MissedDetection.missed_id == missed_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return _render(row)


__all__ = ["clip_key", "router"]

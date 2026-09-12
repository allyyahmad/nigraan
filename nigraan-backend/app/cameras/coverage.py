"""Were we blind here? — FR-M02-04b, task 4.4a.

The question this exists to answer is asked while reviewing an incident: *was
the adjacent camera dark when this happened?* Before `coverage_gaps` the system
could not answer it at all — a camera that went down for two hours left no trace
once it came back (drift item **D16**, and its unwired half **D37**).

**Overlap, not containment.** A gap that started before the window and is still
open covers it completely, and a query matching only gaps *inside* the window
would return nothing and report full coverage. That is the answer that would get
someone hurt, so the predicate is the standard interval overlap:

    gap_start < window_end AND (gap_end IS NULL OR gap_end > window_start)

**An open gap counts to `now`, not to infinity.** `gap_end IS NULL` means still
blind; clamped to the window for the arithmetic, it contributes exactly the part
of the window it actually covers.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.models.camera import Camera
from app.models.coverage import CoverageGap
from app.models.user import User, UserRole
from app.schemas.coverage import CoverageAnswer, CoverageGapOut

router = APIRouter(prefix="/coverage", tags=["coverage"])

# Everyone who reviews an incident needs this. A guard does not: they are told
# where to go, not which cameras were dark.
_READERS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.ADMIN, UserRole.SOCIETY_MANAGER)

MAX_WINDOW_DAYS = 90


def overlap_seconds(
    gap_start: datetime, gap_end: datetime | None, window_start: datetime, window_end: datetime
) -> float:
    """How much of `[window_start, window_end)` this gap covers.

    Pure, because it is the part worth testing: an open gap clamped to the
    window, a gap that starts before it, and one that ends after it are three
    different arithmetic mistakes and none of them raises.
    """
    effective_end = gap_end or datetime.now(timezone.utc)
    start = max(gap_start, window_start)
    end = min(effective_end, window_end)
    return max(0.0, (end - start).total_seconds())


@router.get("/gaps", response_model=CoverageAnswer)
async def coverage_gaps(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(require_role(*_READERS))],
    since: datetime,
    until: datetime | None = None,
    camera_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> CoverageAnswer:
    """Gaps overlapping a window, and the arithmetic that answers the question.

    `until` defaults to now, which is the common case: "have we been blind since
    the incident?"
    """
    window_end = until or datetime.now(timezone.utc)
    if since.tzinfo is None:
        since = since.replace(tzinfo=timezone.utc)
    if window_end.tzinfo is None:
        window_end = window_end.replace(tzinfo=timezone.utc)

    if window_end <= since:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="`until` must be after `since`",
        )
    if (window_end - since).days > MAX_WINDOW_DAYS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"window may not exceed {MAX_WINDOW_DAYS} days",
        )

    if camera_id is not None:
        exists = (
            await db.execute(select(Camera.camera_id).where(Camera.camera_id == camera_id))
        ).scalar_one_or_none()
        if exists is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")

    query = (
        select(CoverageGap)
        .where(
            # Overlap, not containment — see the module note.
            CoverageGap.gap_start < window_end,
            or_(CoverageGap.gap_end.is_(None), CoverageGap.gap_end > since),
        )
        .order_by(CoverageGap.gap_start.desc())
        .limit(limit)
    )
    if camera_id is not None:
        query = query.where(CoverageGap.camera_id == camera_id)

    gaps = list((await db.execute(query)).scalars().all())

    return CoverageAnswer(
        window_start=since,
        window_end=window_end,
        camera_id=camera_id,
        blind=bool(gaps),
        blind_seconds=sum(overlap_seconds(g.gap_start, g.gap_end, since, window_end) for g in gaps),
        ongoing=sum(1 for g in gaps if g.gap_end is None),
        gaps=[CoverageGapOut.model_validate(g) for g in gaps],
    )

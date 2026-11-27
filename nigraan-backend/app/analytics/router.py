"""The gatekeeper funnel — FR-M10-03, task 3.8.

    frames in -> frame skip -> motion -> person -> chaos -> Tier-1

Answers one question: **where are frames being discarded, and is any stage
discarding too many?** Risk R11 is that a cascade multiplies recall loss if any
stage is precision-tuned, and per-stage drop rates are how that becomes visible
before a missed incident does it for you (FR-M03-13 targets recall >= 0.95 per
stage).

It is also where SC-2 and SC-3 stop being claims. "Fewer than 10 % of frames
reach Tier-1" is either a measured number or a sentence in a proposal, and this
is the endpoint that decides which.

**Aggregated in Postgres, not in Python.** The rows are bucketed already, and a
week of eight cameras at four stages is ~16 000 rows — small, but summing them
in the API means shipping every one across the wire to add them up.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.models.metrics import FUNNEL_ORDER, GatekeeperMetric, GatekeeperStage
from app.models.user import User, UserRole
from app.schemas.analytics import FunnelResponse, FunnelStage

router = APIRouter(prefix="/analytics", tags=["analytics"])

# The funnel is an operations question. A guard has no use for it, and a
# society manager's surface is incidents rather than pipeline internals.
# The society manager too: the funnel is part of their review of the AI (F6).
_READERS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.SOCIETY_MANAGER, UserRole.ADMIN)

MAX_WINDOW_HOURS = 24 * 30


@router.get("/gatekeeper-funnel", response_model=FunnelResponse)
async def gatekeeper_funnel(
    db: Annotated[AsyncSession, Depends(get_db)],
    _user: Annotated[User, Depends(require_role(*_READERS))],
    hours: Annotated[int, Query(ge=1, le=MAX_WINDOW_HOURS)] = 24,
    camera_id: uuid.UUID | None = None,
    shadow_mode: bool = False,
) -> FunnelResponse:
    """Frames in and out of every stage over a window.

    `shadow_mode` selects **either** the live funnel or a candidate's, never
    both: FR-M10-07 runs a candidate alongside the live pipeline, and mixing
    the two would produce a chart that is a weighted average of two different
    configurations and looks like neither.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)

    query = (
        select(
            GatekeeperMetric.stage,
            func.sum(GatekeeperMetric.frames_in).label("frames_in"),
            func.sum(GatekeeperMetric.frames_passed).label("frames_passed"),
        )
        .where(
            GatekeeperMetric.bucket_start >= since,
            GatekeeperMetric.shadow_mode.is_(shadow_mode),
        )
        .group_by(GatekeeperMetric.stage)
    )
    if camera_id is not None:
        query = query.where(GatekeeperMetric.camera_id == camera_id)

    totals = {
        row.stage: (row.frames_in or 0, row.frames_passed or 0) for row in await db.execute(query)
    }

    # **Stages the pipeline never reached are omitted, not zeroed.** A stage
    # showing 0 in and 0 out reads as "nothing got through", which is the same
    # picture as a stage that is broken; absent reads as "no data", which is
    # what it is.
    stages = [
        FunnelStage(
            stage=stage,
            frames_in=totals[stage][0],
            frames_passed=totals[stage][1],
            pass_rate=(totals[stage][1] / totals[stage][0]) if totals[stage][0] else 0.0,
        )
        # FUNNEL_ORDER, so TIER1 and TIER2 appear once the learned path runs —
        # the "all five stages carrying real numbers" Phase 5's demo promises.
        for stage in FUNNEL_ORDER
        if stage in totals
    ]

    entered = totals.get(GatekeeperStage.FRAME_SKIP, (0, 0))[0]
    survived = totals.get(GatekeeperStage.CHAOS, (0, 0))[1]

    return FunnelResponse(
        window_hours=hours,
        camera_id=camera_id,
        shadow_mode=shadow_mode,
        frames_in=entered,
        reaching_tier1=survived,
        # The number SC-3 is measured on. Returned rather than left to the
        # client to divide, so the dashboard and the report cannot disagree
        # about what the headline figure is.
        reaching_tier1_ratio=(survived / entered) if entered else 0.0,
        stages=stages,
    )

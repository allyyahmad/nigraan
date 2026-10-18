"""`GET`/`PATCH /admin/ai-config` — FR-M13-05, closing drift item **D39**.

The thresholds the cascade runs on used to live in `settings`, read once when a
`Gatekeeper` was constructed. Changing one meant an environment variable and a
restart — on a system whose entire premise is that it keeps watching. This is
the surface that makes them editable, and `config:pipeline` is what carries the
change to a running pipeline inside the five seconds FR-M13-05 allows.

**ADMIN only.** A threshold is not a preference: lowering `motion_min_ratio`
changes what the estate detects, and raising it changes what it stops
detecting — silently, with no incident to show for it. That is a security
control, so it is audited the way the evidence unmask is.

**The cross-field checks live here, not only in the schema.** `AIConfigUpdate`
can say `motion_min_ratio ≤ 1`; it cannot say *"below the max already stored"*,
because a `PATCH` sending one of a pair has to be judged against the row it is
being merged into. Without this, `{"motion_min_ratio": 0.9}` against a stored
max of `0.6` would pass validation and be refused by Postgres as a 500.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.locality import GenerationPolicy
from app.auth.deps import require_role
from app.core.config import settings
from app.db.session import get_db
from app.models.ai_config import SINGLETON_ID, AIConfig, default_row
from app.models.user import User, UserRole
from app.pipeline.ai_config import APPLIED_KEY
from app.pipeline.config_channel import publish_config_change
from app.pipeline.snapshots import HEARTBEAT_KEY
from app.schemas.ai_config import AIConfigOut, AIConfigUpdate
from app.utils.audit import audit_log, client_ip
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/ai-config", tags=["admin"])

#: Recorded against every change. Read alongside `UNMASK_REQUESTED` when asking
#: "what did somebody do to this system, and when".
CONFIG_ACTION = "AI_CONFIG_CHANGED"


async def _row(db: AsyncSession) -> AIConfig:
    """The single row, created from the shipped defaults if it is missing.

    Self-healing rather than 404: the row is seeded by migration 012, and a
    deployment restored from a dump taken before it would otherwise have an
    admin page that cannot be opened. The defaults are the same numbers the code
    has always used, so materialising them changes nothing.
    """
    row = (
        await db.execute(select(AIConfig).where(AIConfig.config_id == SINGLETON_ID))
    ).scalar_one_or_none()
    if row is None:
        log.warning("ai_config row was missing; recreating it from the shipped defaults")
        row = AIConfig(**default_row())
        db.add(row)
        await db.flush()
    return row


async def _applied(out: AIConfigOut) -> None:
    """Whether the running pipeline has applied what is stored (F2 scene 6).

    The pipeline records the version it applied (`APPLIED_KEY`) after each
    reload; a fresh heartbeat says it is running at all. Saved and applied are
    different claims, and the page says which is true.
    """
    redis = await get_redis()
    out.pipeline_running = await redis.exists(HEARTBEAT_KEY) == 1
    raw = await redis.get(APPLIED_KEY)
    if raw is None:
        return
    try:
        applied = json.loads(raw)
        out.pipeline_applied_at = datetime.fromisoformat(applied["at"])
        version = applied.get("version")
        out.pipeline_current = (
            out.pipeline_running
            and version is not None
            and datetime.fromisoformat(version) == out.updated_at
        )
    except (ValueError, KeyError, TypeError):
        return


def _as_out(row: AIConfig) -> AIConfigOut:
    out = AIConfigOut.model_validate(row)
    out.applied_today = sorted(AIConfig.live_fields())
    # FR-M12-13: *"the admin panel SHALL state in plain language exactly what is
    # transmitted."* Generated from the policy the code actually uses rather
    # than written into the template beside the switch — a sentence maintained
    # by hand next to a boolean drifts from it, and this is precisely the
    # sentence nobody should later discover was out of date.
    out.generation_locality = GenerationPolicy(
        cloud_generation_enabled=row.cloud_generation_enabled,
        cloud_configured=bool(settings.ASSISTANT_CLOUD_ENDPOINT),
    ).explain()
    return out


@router.get("", response_model=AIConfigOut)
async def read_ai_config(
    _: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AIConfigOut:
    """The live configuration, which fields currently reach the pipeline, and
    whether the running pipeline has applied it."""
    out = _as_out(await _row(db))
    await _applied(out)
    return out


@router.patch("", response_model=AIConfigOut)
async def update_ai_config(
    body: AIConfigUpdate,
    request: Request,
    user: Annotated[User, Depends(require_role(UserRole.ADMIN))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AIConfigOut:
    """Change one or more values. Applies to a running pipeline within 5 s.

    Order matters: validate, write, **audit, commit**, and only then publish.
    Publishing before the commit would let a pipeline re-read the row and find
    the old values — a change that reported success and did nothing, which is
    the failure this endpoint exists to remove.
    """
    row = await _row(db)
    changes = body.changes()

    # Merge first, then judge the result as a whole — see the module note.
    merged = {
        field: changes.get(field, getattr(row, field))
        for field in (
            "motion_min_ratio",
            "motion_max_ratio",
            "aggregator_k",
            "aggregator_n",
        )
    }
    if merged["motion_min_ratio"] >= merged["motion_max_ratio"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"motion_min_ratio ({merged['motion_min_ratio']}) must stay below "
                f"motion_max_ratio ({merged['motion_max_ratio']}); a band that does not "
                "open drops every frame"
            ),
        )
    if merged["aggregator_k"] > merged["aggregator_n"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"aggregator_k ({merged['aggregator_k']}) cannot exceed aggregator_n "
                f"({merged['aggregator_n']}); K of N would never be satisfied"
            ),
        )

    before = {field: getattr(row, field) for field in changes}
    for field, value in changes.items():
        setattr(row, field, value)
    row.updated_by = user.user_id

    await audit_log(
        db,
        action=CONFIG_ACTION,
        user_id=user.user_id,
        ip_address=client_ip(request),
        # Both sides, because "who lowered the motion threshold" is a question
        # asked *after* a missed incident, when the current value alone says
        # nothing about what it used to be.
        details={
            "before": {k: _plain(v) for k, v in before.items()},
            "after": {k: _plain(v) for k, v in changes.items()},
        },
    )
    await db.commit()
    await db.refresh(row)

    listeners = await publish_config_change(await get_redis(), "pipeline")
    log.info(
        "AI config changed by %s: %s — %d pipeline listener(s)",
        user.email,
        ", ".join(f"{k}={v}" for k, v in changes.items()),
        listeners,
    )
    out = _as_out(row)
    await _applied(out)
    return out


def _plain(value: object) -> object:
    """JSONB-safe. The columns are floats, ints and a bool today; this keeps a
    future non-primitive from writing something `JSONB` cannot store and taking
    the audit row down with it."""
    return value if isinstance(value, (int, float, bool, str, type(None))) else str(value)

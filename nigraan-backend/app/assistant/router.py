"""`POST /assistant/ask` and `GET /assistant/capabilities` — FR-M12-01/02/07/08.

**One endpoint, because there is one question.** An operator types something;
the router decides which skill it is; a templated question is answered from the
incident record and anything else is either handed to a skill that exists or
answered with a capability summary. Splitting it per skill would push the
routing decision onto the client, which is where FR-M12-01 specifically does not
want it — the client would then be the thing deciding what the assistant can do.

**No model is involved in this path at all**, which is FR-M12-05 rather than a
limitation: templated queries must work with the link down, so the resolver is
deterministic and the model, when it arrives at 6.3, improves *selection* only.
"""

from __future__ import annotations

import logging
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import service
from app.assistant.intent import KeywordResolver
from app.assistant.templates import capability_summary
from app.auth.deps import require_role
from app.db.session import get_db
from app.models.camera import Camera
from app.models.user import User, UserRole
from app.schemas.assistant import AnswerOut, AskRequest, CapabilitiesOut
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["assistant"])

#: Everyone who reads the incident record may ask about it. A field guard may
#: not: they are dispatched to a place, and the estate's aggregate history is
#: not part of that job.
_ASKERS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.SOCIETY_MANAGER, UserRole.ADMIN)

_resolver = KeywordResolver()


@router.get("/capabilities", response_model=CapabilitiesOut)
async def capabilities(
    _: Annotated[User, Depends(require_role(*_ASKERS))],
) -> CapabilitiesOut:
    """What it can answer — FR-M12-11's example chips come from here.

    Served from the same registry the router matches against, so the examples a
    user is shown cannot drift from the questions that actually work.
    """
    return CapabilitiesOut(capabilities=capability_summary())


@router.post("/ask", response_model=AnswerOut)
async def ask(
    body: AskRequest,
    request: Request,
    user: Annotated[User, Depends(require_role(*_ASKERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> AnswerOut:
    """Answer one question from the incident record.

    Rate limited **before** anything else runs (FR-M12-08): a limit applied
    after the query has executed has already spent what it was protecting.
    """
    await service.enforce_rate_limit(redis, user.user_id)

    # Camera names, so "the main gate" can become a `camera_id` bind value.
    # Read here rather than inside the resolver: the resolver is pure, which is
    # what lets it be tested against a fixed estate and swapped for a
    # model-backed one without either knowing about a database.
    cameras = {
        name: camera_id
        for camera_id, name in (await db.execute(select(Camera.camera_id, Camera.name))).all()
    }

    resolution = _resolver.resolve(body.question, cameras=cameras)
    log.info(
        "assistant: %r -> %s/%s (score %d)",
        body.question[: service.MAX_QUESTION],
        resolution.skill.value,
        resolution.template_id or "-",
        resolution.score,
    )

    result = await service.answer(
        db, user_id=user.user_id, question=body.question, resolution=resolution
    )
    return AnswerOut(
        intent=result.intent,
        template_id=result.template_id,
        explanation=result.explanation,
        columns=result.columns,
        rows=result.rows,
        row_count=result.row_count,
        parameters=result.parameters,
        capabilities=result.capabilities,
    )

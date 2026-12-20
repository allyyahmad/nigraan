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
import re
import uuid
from datetime import date
from typing import Annotated

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import reports, service
from app.assistant.intent import KeywordResolver, Resolution, Skill
from app.assistant.local_model import (
    FALLBACK_LIMITATION,
    build_narrator,
    expected_seconds,
)
from app.assistant.payloads import briefing_payload, narration_payload
from app.assistant.templates import capability_summary
from app.assistant.urdu import UrduNarrator, explain_ur
from app.auth.deps import require_role
from app.db.session import get_db, get_readonly_db
from app.models.assistant import AssistantQuery
from app.models.camera import Camera
from app.models.user import Language, User, UserRole
from app.schemas.assistant import (
    AnswerOut,
    AskRequest,
    BriefingOut,
    CapabilitiesOut,
    GenerationInfo,
    NarrationOut,
    ReportOut,
    UsageOut,
)
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

router = APIRouter(prefix="/assistant", tags=["assistant"])

#: Everyone who reads the incident record may ask about it. A field guard may
#: not: they are dispatched to a place, and the estate's aggregate history is
#: not part of that job.
_ASKERS = (UserRole.OPERATOR, UserRole.SECURITY_COMMAND, UserRole.SOCIETY_MANAGER, UserRole.ADMIN)

_resolver = KeywordResolver()
# **Built once, at import.** `build_narrator` may load a 2 GB model, and doing
# that per request would be the CPU contention R15 warns about with extra steps.
# The model itself is still loaded lazily on first use inside the narrator.
_narrator, _narrator_reason = build_narrator()


_urdu = UrduNarrator()

#: Said in the reader's language when no template fits (FR-M12-01, -09).
_UNKNOWN_UR = (
    "اس سوال سے اتنا قریبی کوئی سوال نہیں ملا کہ اندازہ لگائے بغیر جواب دیا جا سکے۔ "
    "یہ وہ سوالات ہیں جن کا جواب دیا جا سکتا ہے۔"
)


def _in_urdu(user: User) -> bool:
    """B15: the assistant answers in the reader's language (FR-M12-09)."""
    return user.language is Language.UR


def _urdu_generation() -> GenerationInfo:
    return GenerationInfo(
        generated_by=type(_urdu).__name__,
        reason="Urdu is written from rules; the on-device model writes English only.",
        expected_seconds=0.0,
        limitation=FALLBACK_LIMITATION,
    )


def _generation_info() -> GenerationInfo:
    """FR-M12-05's disclosures, assembled from the live narrator."""
    return GenerationInfo(
        generated_by=type(_narrator).__name__,
        reason=_narrator_reason,
        expected_seconds=expected_seconds(),
        limitation=FALLBACK_LIMITATION,
    )


@router.get("/capabilities", response_model=CapabilitiesOut)
async def capabilities(
    _: Annotated[User, Depends(require_role(*_ASKERS))],
) -> CapabilitiesOut:
    """What it can answer — FR-M12-11's example chips come from here.

    Served from the same registry the router matches against, so the examples a
    user is shown cannot drift from the questions that actually work.
    """
    return CapabilitiesOut(capabilities=capability_summary())


@router.get("/usage", response_model=UsageOut)
async def usage(
    user: Annotated[User, Depends(require_role(*_ASKERS))],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> UsageOut:
    """How much of FR-M12-08's hourly limit this reader has used, so the panel
    can say so before a question is refused rather than after."""
    key = service._RATE_KEY.format(user_id=user.user_id)
    used = int(await redis.get(key) or 0)
    ttl = await redis.ttl(key) if used else -1
    return UsageOut(
        used=min(used, service.RATE_LIMIT),
        limit=service.RATE_LIMIT,
        resets_in=ttl if ttl > 0 else None,
    )


@router.post("/ask", response_model=AnswerOut)
async def ask(
    body: AskRequest,
    request: Request,
    user: Annotated[User, Depends(require_role(*_ASKERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    # FR-M12-06 — the template executes through a `GRANT SELECT`-only role.
    # The audit row still goes through `db`: recording the question is not part
    # of answering it, and a read-only role must not be able to.
    query_db: Annotated[AsyncSession, Depends(get_readonly_db)],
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
        db,
        user_id=user.user_id,
        question=body.question,
        resolution=resolution,
        query_db=query_db,
    )
    explanation = result.explanation
    if _in_urdu(user):
        if result.intent == "QUERY":
            over = re.search(r", over (.+?)(?: filtered by .*)?\.$", result.explanation)
            explanation = explain_ur(
                result.template_id, over.group(1) if over else None, explanation
            )
        elif result.intent == "UNKNOWN":
            explanation = _UNKNOWN_UR
    return AnswerOut(
        intent=result.intent,
        template_id=result.template_id,
        explanation=explanation,
        columns=result.columns,
        rows=result.rows,
        row_count=result.row_count,
        parameters=result.parameters,
        capabilities=result.capabilities,
    )


@router.get("/narrate/{incident_id}", response_model=NarrationOut)
async def narrate(
    incident_id: uuid.UUID,
    user: Annotated[User, Depends(require_role(*_ASKERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[aioredis.Redis, Depends(get_redis)],
) -> NarrationOut:
    """FR-M12-03: a plain-English narrative of one incident.

    **The narrator is handed a payload and nothing else** — no session, no
    incident id it could look anything else up with. See `payloads.py`: that
    bound is the requirement, not an optimisation, and narration is the other
    door into the data that BDR-005 closed for the query skill.
    """
    await service.enforce_rate_limit(redis, user.user_id)

    payload = await narration_payload(db, incident_id)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No such incident")

    narrator = _urdu if _in_urdu(user) else _narrator
    text = narrator.narrate(payload)
    await service.record(
        db,
        user_id=user.user_id,
        question=f"narrate {incident_id}",
        resolution=Resolution(Skill.NARRATION, explanation="Incident narration"),
        bound={"incident_id": str(incident_id)},
        rows=None,
        response={"characters": len(text)},
        duration_ms=0,
    )
    return NarrationOut(
        incident_id=incident_id,
        narrative=text,
        generated_by=type(narrator).__name__,
        generation=_urdu_generation() if narrator is _urdu else _generation_info(),
    )


@router.get("/briefing", response_model=BriefingOut)
async def briefing(
    user: Annotated[User, Depends(require_role(*_ASKERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    fresh: bool = False,
) -> BriefingOut:
    """FR-M12-04: the overnight shift briefing.

    **Serves what Beat generated, rather than recomputing.** A handover is a
    shared document: two operators opening the dashboard ten minutes apart must
    read the same one, or neither can refer to it in a conversation. `fresh=true`
    forces a regeneration for the case where Beat has not run yet — a stack
    brought up mid-morning, or a demo.
    """
    # The scheduled briefing is written in English; a reader whose language is
    # Urdu gets the same numbers rendered in Urdu now, and is told it was not
    # the shared, scheduled one.
    if _in_urdu(user):
        payload = await briefing_payload(db)
        return BriefingOut(
            briefing=_urdu.brief(payload),
            generated_at=payload.generated_at,
            scheduled=False,
            generation=_urdu_generation(),
        )
    if not fresh:
        stored = (
            await db.execute(
                select(AssistantQuery)
                .where(AssistantQuery.intent == "BRIEFING")
                .order_by(desc(AssistantQuery.created_at))
                .limit(1)
            )
        ).scalar_one_or_none()
        if stored is not None and stored.response:
            return BriefingOut(
                briefing=str(stored.response.get("text", "")),
                generated_at=stored.created_at,
                scheduled=True,
                generation=_generation_info(),
            )

    payload = await briefing_payload(db)
    return BriefingOut(
        briefing=_narrator.brief(payload),
        generated_at=payload.generated_at,
        # Said plainly: this one was computed for this reader and another
        # reader may get different numbers a minute later.
        scheduled=False,
        generation=_generation_info(),
    )


# ── Reports: chosen from a list, so they always answer ────────────────────────


@router.get("/reports/day", response_model=ReportOut)
async def report_day(
    _user: Annotated[User, Depends(require_role(*_ASKERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    day: date = Query(..., description="The day, on the estate's clock (Pakistan time)."),
) -> ReportOut:
    """One day, midnight to midnight: what was raised, decided and answered, and by whom."""
    return await reports.day_report(db, day)


@router.get("/reports/camera", response_model=ReportOut)
async def report_camera(
    _user: Annotated[User, Depends(require_role(*_ASKERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
    camera_id: uuid.UUID,
    start: date,
    end: date,
) -> ReportOut:
    """One camera over a span of days (at most a month)."""
    if end < start:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "The last day comes before the first."
        )
    if (end - start).days + 1 > reports.MAX_CAMERA_DAYS:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            f"Choose {reports.MAX_CAMERA_DAYS} days or fewer.",
        )
    camera = await db.get(Camera, camera_id)
    if camera is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such camera.")
    return await reports.camera_report(db, camera_id, camera.name, start, end)


@router.get("/reports/incident/{incident_id}", response_model=ReportOut)
async def report_incident(
    incident_id: uuid.UUID,
    _user: Annotated[User, Depends(require_role(*_ASKERS))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ReportOut:
    """One incident: the narration, the figures, and every step with who took it."""
    payload = await narration_payload(db, incident_id)
    if payload is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such incident.")
    report = await reports.incident_report(db, incident_id, _narrator.narrate(payload))
    if report is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such incident.")
    return report

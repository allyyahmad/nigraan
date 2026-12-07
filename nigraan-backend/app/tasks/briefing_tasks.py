"""The scheduled shift briefing — FR-M12-04.

> Generate a **scheduled** daily briefing summarising overnight incidents by
> class and priority, dismissal rate, camera health, unresolved items and
> busiest zone, with comparison to the trailing 7-day average.

**Generated once and stored, not computed per reader.** Two operators opening
the dashboard ten minutes apart must see the same briefing — a handover is a
shared document, and one that quietly changes between readings is one that
cannot be referred to in a conversation. So Beat generates it at the shift
boundary and the endpoint serves what was generated.

**Stored in `assistant_queries`, not a table of its own.** A briefing is an
assistant output with a prompt, an intent and a response, which is exactly what
that table records; a second table would be the same five columns under a
different name. `intent = 'BRIEFING'` and a null `template_id` distinguish it.

`asyncio.run` with a fresh `NullPool` engine, for the reason the retention and
escalation tasks give: a Celery child is not a long-lived event loop, and a
pooled connection that outlives its loop is the bug.
"""

from __future__ import annotations

import asyncio
import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.assistant.local_model import build_narrator
from app.assistant.payloads import briefing_payload
from app.core.config import settings
from app.models.assistant import AssistantQuery
from app.tasks.celery_app import celery_app

log = logging.getLogger(__name__)

#: The briefing has no human author. A null `user_id` is not allowed on
#: `assistant_queries` — the rate limit is per user — so scheduled output is
#: attributed to a fixed, reserved id that belongs to no account. Deterministic
#: so every deployment agrees on it and a query can exclude or find it.
SYSTEM_AUTHOR = uuid.UUID("00000000-0000-0000-0000-000000000004")

BRIEFING_QUESTION = "scheduled overnight shift briefing"


async def email_briefing(db: AsyncSession, text: str, window_end) -> int:
    """FR-M12-04's "where configured, by email": the briefing to the alerting
    roles (`EMAIL_ALERT_ROLES`). One failed address does not stop the rest.
    Returns how many were sent."""
    from sqlalchemy import select

    from app.mail import messages, sender
    from app.models.user import User, UserRole

    if not settings.EMAIL_BRIEFING or not sender.configured():
        return 0
    roles = [UserRole(r) for r in settings.EMAIL_ALERT_ROLES if r in UserRole.__members__]
    if not roles:
        return 0
    addresses = sorted(
        {
            a.lower()
            for a in (
                await db.execute(
                    select(User.email).where(User.role.in_(roles), User.is_active.is_(True))
                )
            ).scalars()
            if a
        }
    )
    sent = 0
    for address in addresses:
        try:
            await sender.send(messages.briefing(to=address, text=text, window_end=window_end))
            sent += 1
        except sender.MailError as err:
            log.warning("could not email the briefing to %s: %s", address, err)
    return sent


async def _generate() -> tuple[str, int]:
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    try:
        async with factory() as db:
            payload = await briefing_payload(db)
            # **The scheduled half of FR-M12-05's "scheduled or
            # explicitly-requested".** This is the one generation that runs
            # without anybody waiting, which is exactly when spending CPU on the
            # local model is defensible — 06:00, off the back of a quiet shift.
            narrator, reason = build_narrator()
            text = narrator.brief(payload)
            log.info("briefing narrated by %s (%s)", type(narrator).__name__, reason)
            db.add(
                AssistantQuery(
                    user_id=SYSTEM_AUTHOR,
                    question=BRIEFING_QUESTION,
                    intent="BRIEFING",
                    template_id=None,
                    parameters={
                        "window_start": payload.window_start.isoformat(),
                        "window_end": payload.window_end.isoformat(),
                    },
                    row_count=payload.total,
                    response={
                        "text": text,
                        "total": payload.total,
                        "generated_by": type(narrator).__name__,
                    },
                )
            )
            await db.commit()
            await email_briefing(db, text, payload.window_end)
            return text, payload.total
    finally:
        await engine.dispose()


@celery_app.task(name="nigraan.generate_shift_briefing")
def generate_shift_briefing_task() -> dict[str, int]:
    """Beat's entry point. Returns what it found, for the task log."""
    text, total = asyncio.run(_generate())
    log.info("shift briefing generated: %d incidents overnight", total)
    return {"incidents": total, "characters": len(text)}

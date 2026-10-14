"""Running a chosen template, and recording that it ran — FR-M12-02/06/07/08.

This is the only place a template becomes a query, and it is deliberately small
so that what it does and does not do can be read in one sitting:

- it looks the `template_id` up in the **closed set**, whoever proposed it;
- it binds slot **values** through SQLAlchemy, never into the string;
- it logs the request, the decision, the values and the outcome (FR-M12-07);
- it counts the request against a per-user hourly budget (FR-M12-08).

**Validation happens after resolution and before execution, on purpose.** Task
6.3 will let a local model propose the template and the slots. A model that
names a template that does not exist, or supplies a crime class that is not in
the enum, must be refused *here* — not caught by the database, and not trusted
because the resolver is "ours". The checks below are written as if the
resolution came from somewhere untrustworthy, because eventually it will.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import bindparam, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant.intent import Resolution, Skill
from app.assistant.templates import TEMPLATES, QueryTemplate, capability_summary
from app.core.config import settings
from app.models.assistant import AssistantQuery
from app.models.incident import CrimeClass, IncidentStatus

log = logging.getLogger(__name__)

#: FR-M12-08. Per user, per hour.
RATE_LIMIT = 30
_RATE_KEY = "assistant:rate:{user_id}"

#: A question longer than this is not a question. Truncated at the boundary so
#: an enormous body cannot fill the audit table or the log line.
MAX_QUESTION = 500


@dataclass(frozen=True, slots=True)
class Answer:
    """What the caller gets back, and what is written to `assistant_queries`."""

    intent: str
    template_id: str | None
    explanation: str
    columns: list[str]
    rows: list[dict]
    row_count: int
    parameters: dict
    capabilities: list[dict] | None = None


async def enforce_rate_limit(redis, user_id: uuid.UUID) -> None:
    """FR-M12-08: 30 requests per hour per user.

    A counter with a TTL rather than a timestamp table, for the reason
    `auth/ratelimit.py` records: a key that expires **is** the window, where a
    column has to be swept by something that might not run.

    **Per user, not per IP.** The whole estate shares one or two addresses on
    site, so an IP budget would have the day shift exhaust the night shift's.
    """
    key = _RATE_KEY.format(user_id=user_id)
    used = await redis.incr(key)
    if used == 1:
        await redis.expire(key, 3600)
    if used > RATE_LIMIT:
        remaining = await redis.ttl(key)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"The assistant accepts {RATE_LIMIT} questions an hour. "
                f"Try again in {max(remaining, 0) // 60 + 1} minute(s)."
            ),
        )


def validated(resolution: Resolution) -> tuple[QueryTemplate, dict]:
    """The template and its bound values, or a 422 — never a guess.

    Written as if `resolution` came from a model, because at task 6.3 it will.
    """
    template = TEMPLATES.get(resolution.template_id or "")
    if template is None:
        # Not a 500: a resolver naming an unknown template is a bad *request*
        # for a query that does not exist, and the caller should see the closed
        # set rather than a stack trace.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No such query template: {resolution.template_id!r}",
        )

    bound: dict[str, object] = {}
    for slot in template.slots:
        value = resolution.slots.get(slot)

        if slot in ("start", "end"):
            if not isinstance(value, datetime):
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"{slot} must be a timestamp",
                )
        elif slot == "crime_class" and value is not None:
            # Checked against the enum, so a class the model invented never
            # reaches a query even as a bound value that matches nothing.
            if value not in {member.value for member in CrimeClass}:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unknown crime class: {value!r}",
                )
        elif slot == "status" and value is not None:
            if value not in {member.value for member in IncidentStatus}:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Unknown status: {value!r}",
                )
        elif slot in ("camera_id", "zone_id") and value is not None:
            if not isinstance(value, uuid.UUID):
                try:
                    value = uuid.UUID(str(value))
                except (ValueError, AttributeError) as err:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"{slot} must be a uuid",
                    ) from err
        elif slot == "limit":
            value = max(1, min(int(value or 10), 100))

        bound[slot] = value

    missing = [slot for slot in template.required if bound.get(slot) is None]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{template.template_id} needs {', '.join(missing)}",
        )
    return template, bound


async def run_template(
    db: AsyncSession, template: QueryTemplate, bound: dict
) -> tuple[list[str], list[dict]]:
    """Execute one template. **The only `execute` in the assistant.**

    `text(template.sql)` where `template.sql` is a module-level literal, with
    every value passed through `bindparams`. There is no path here by which a
    caller's string becomes part of the statement — which is the property
    BDR-005 trades an entire risk class for, and `test_assistant_templates.py`
    proves by walking this module's AST rather than by reading it.
    """
    statement = text(template.sql)
    if bound:
        statement = statement.bindparams(*(bindparam(k, v) for k, v in bound.items()))
    result = await db.execute(statement)
    columns = list(result.keys())
    rows = [dict(zip(columns, row, strict=True)) for row in result.all()]
    return columns, rows


async def record(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    question: str,
    resolution: Resolution,
    bound: dict | None,
    rows: list[dict] | None,
    response: dict | None,
    duration_ms: int,
    error: str | None = None,
) -> None:
    """FR-M12-07. Committed on its own, so a failed answer is still recorded.

    **Every request, including the unrecognised ones.** A table of successes
    would report a capability the assistant does not have, and the questions it
    could not answer are the ones worth reading.
    """
    entry = AssistantQuery(
        user_id=user_id,
        question=question[:MAX_QUESTION],
        intent=resolution.skill.value,
        template_id=resolution.template_id,
        parameters={k: _plain(v) for k, v in (bound or {}).items()} or None,
        row_count=len(rows) if rows is not None else None,
        response=response,
        duration_ms=duration_ms,
        error=error,
    )
    db.add(entry)
    await db.commit()


def _plain(value: object) -> object:
    """JSONB-safe. `datetime` and `UUID` are the two that actually occur, and a
    row that fails to serialise is an audit entry that does not exist."""
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


async def answer(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    question: str,
    resolution: Resolution,
    query_db: AsyncSession | None = None,
) -> Answer:
    """Resolve → validate → execute → record. The whole request, in order.

    **Two sessions, and the split is FR-M12-06.** `query_db` executes the
    template through a role holding `GRANT SELECT` only; `db` writes the audit
    row. Recording the question is not part of answering it, and a read-only
    role must not be able to — so the write that proves what was asked goes
    through the application role, and the read that could do damage does not.

    `query_db` defaults to `db` so every existing caller and test keeps
    working; the router passes the constrained session.
    """
    reader = query_db if query_db is not None else db
    started = time.monotonic()

    if resolution.skill is Skill.UNKNOWN:
        result = Answer(
            intent=resolution.skill.value,
            template_id=None,
            explanation=resolution.explanation,
            columns=[],
            rows=[],
            row_count=0,
            parameters={},
            capabilities=capability_summary(),
        )
        await record(
            db,
            user_id=user_id,
            question=question,
            resolution=resolution,
            bound=None,
            rows=None,
            response={"capabilities": len(result.capabilities or [])},
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        return result

    if resolution.skill is not Skill.QUERY:
        # Narration and briefing are tasks 6.2. Saying so is better than a
        # capability summary that implies they do not exist at all.
        raise HTTPException(
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            detail=(
                f"The {resolution.skill.value.lower()} skill is not built yet "
                "(task 6.2). Templated questions about the incident record work now."
            ),
        )

    template, bound = validated(resolution)
    try:
        columns, rows = await run_template(reader, template, bound)
    except Exception as err:
        # **Rollback before recording.** A failed statement poisons the
        # transaction, so the audit insert meant to record the failure fails
        # too — `InFailedSQLTransactionError` — and the one row that would have
        # explained what happened is the row that is lost. Plain rollback
        # rather than a savepoint: nothing else is in flight on this session,
        # and the query that failed is the only thing to undo.
        # Roll back the **reader**: that is the session whose statement
        # failed and poisoned its transaction. Rolling back `db` instead would
        # leave the reader broken and undo nothing that matters.
        await reader.rollback()
        await record(
            db,
            user_id=user_id,
            question=question,
            resolution=resolution,
            bound=bound,
            rows=None,
            response=None,
            duration_ms=int((time.monotonic() - started) * 1000),
            error=f"{type(err).__name__}: {err}",
        )
        log.exception("assistant template %s failed", template.template_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The query could not be run. It has been recorded.",
        ) from err

    duration_ms = int((time.monotonic() - started) * 1000)
    result = Answer(
        intent=resolution.skill.value,
        template_id=template.template_id,
        explanation=resolution.explanation,
        columns=columns,
        rows=rows,
        row_count=len(rows),
        parameters={k: _plain(v) for k, v in bound.items()},
    )
    await record(
        db,
        user_id=user_id,
        question=question,
        resolution=resolution,
        bound=bound,
        rows=rows,
        response={"row_count": len(rows), "columns": columns},
        duration_ms=duration_ms,
    )
    if duration_ms > settings.ASSISTANT_SLOW_MS:
        # R15: the assistant shares a CPU budget with the detection pipeline.
        log.warning("assistant template %s took %d ms", template.template_id, duration_ms)
    return result


__all__ = ["Answer", "RATE_LIMIT", "answer", "enforce_rate_limit", "run_template", "validated"]

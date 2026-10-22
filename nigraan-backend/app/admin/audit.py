"""The audit log browser — B4, FR-M13-06.

Every privileged action and sign-in event is a row in `audit_logs`
(FR-M01-03); this is how an administrator reads them: by date range, action
and actor, a page at a time, and as CSV for a committee or an investigation.
Exporting is itself audited, since the export leaves the system.
"""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.db.session import get_db
from app.models.user import AuditLog, User, UserRole
from app.utils.audit import audit_log, client_ip

router = APIRouter(prefix="/admin/audit-logs", tags=["admin"])

Admin = Annotated[User, Depends(require_role(UserRole.ADMIN))]
Db = Annotated[AsyncSession, Depends(get_db)]
#: The most rows one CSV carries; narrow the dates for more.
EXPORT_LIMIT = 50_000


class AuditEntry(BaseModel):
    log_id: uuid.UUID
    ts: datetime
    action: str
    actor_id: uuid.UUID | None
    actor_name: str | None
    actor_email: str | None
    ip_address: str | None
    details: dict | None


class AuditPage(BaseModel):
    total: int
    items: list[AuditEntry]


def _filtered(
    query: Select,
    since: datetime | None,
    until: datetime | None,
    action: str | None,
    actor: uuid.UUID | None,
) -> Select:
    if since is not None:
        query = query.where(AuditLog.ts >= since)
    if until is not None:
        query = query.where(AuditLog.ts < until)
    if action:
        query = query.where(AuditLog.action == action)
    if actor is not None:
        query = query.where(AuditLog.user_id == actor)
    return query


def _rows(query: Select) -> Select:
    return query.outerjoin(User, User.user_id == AuditLog.user_id).order_by(AuditLog.ts.desc())


def _entry(log: AuditLog, user: User | None) -> AuditEntry:
    return AuditEntry(
        log_id=log.log_id,
        ts=log.ts,
        action=log.action,
        actor_id=log.user_id,
        actor_name=user.full_name if user else None,
        actor_email=user.email if user else None,
        ip_address=log.ip_address,
        details=log.details,
    )


@router.get("", response_model=AuditPage)
async def list_audit_logs(
    admin: Admin,
    db: Db,
    since: datetime | None = None,
    until: datetime | None = None,
    action: str | None = None,
    actor: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditPage:
    """A page of the log, newest first, with how many rows match in all."""
    total = await db.scalar(
        _filtered(select(func.count()).select_from(AuditLog), since, until, action, actor)
    )
    rows = (
        await db.execute(
            _rows(_filtered(select(AuditLog, User), since, until, action, actor))
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return AuditPage(total=int(total or 0), items=[_entry(log, user) for log, user in rows])


@router.get("/actions", response_model=list[str])
async def audit_actions(admin: Admin, db: Db) -> list[str]:
    """Every action name the log holds, for the filter."""
    return list(
        (await db.execute(select(AuditLog.action).distinct().order_by(AuditLog.action))).scalars()
    )


@router.get(
    "/export",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}, "description": "The matching rows as CSV"}},
)
async def export_audit_logs(
    request: Request,
    admin: Admin,
    db: Db,
    since: datetime | None = None,
    until: datetime | None = None,
    action: str | None = None,
    actor: uuid.UUID | None = None,
) -> Response:
    """The matching rows as CSV, newest first, at most `EXPORT_LIMIT` of them."""
    rows = (
        await db.execute(
            _rows(_filtered(select(AuditLog, User), since, until, action, actor)).limit(
                EXPORT_LIMIT
            )
        )
    ).all()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["time (UTC)", "action", "actor", "actor email", "address", "details"])
    for log, user in rows:
        writer.writerow(
            [
                log.ts.isoformat(),
                log.action,
                user.full_name if user else "",
                user.email if user else "",
                log.ip_address or "",
                json.dumps(log.details, ensure_ascii=False, sort_keys=True) if log.details else "",
            ]
        )
    await audit_log(
        db,
        action="AUDIT_LOG_EXPORTED",
        user_id=admin.user_id,
        ip_address=client_ip(request),
        details={
            "rows": len(rows),
            "since": since.isoformat() if since else None,
            "until": until.isoformat() if until else None,
            "action": action,
            "actor": str(actor) if actor else None,
        },
    )
    await db.commit()
    return Response(
        content=out.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="nigraan-audit-log.csv"'},
    )

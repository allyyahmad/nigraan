"""The System screen's email card: how this server sends email, and a test.

The test goes to the administrator's own address, never one typed in, so the
button cannot be used to send mail from the estate's domain to anyone else.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import require_role
from app.core.config import link_base, settings
from app.db.session import get_db
from app.mail import messages, sender
from app.models.user import User, UserRole
from app.schemas.accounts import EmailSetup, EmailTestResult
from app.utils.audit import audit_log, client_ip

router = APIRouter(prefix="/admin/email", tags=["admin"])

Admin = Annotated[User, Depends(require_role(UserRole.ADMIN))]
Db = Annotated[AsyncSession, Depends(get_db)]


@router.get("", response_model=EmailSetup)
async def email_setup(admin: Admin) -> EmailSetup:
    return EmailSetup(**sender.describe(), link_base=link_base(settings))


@router.post("/test", response_model=EmailTestResult)
async def send_test(request: Request, admin: Admin, db: Db) -> EmailTestResult:
    try:
        await sender.send(messages.setup_check(to=admin.email, name=admin.full_name))
        result = EmailTestResult(sent=True, to=admin.email)
    except sender.MailError as err:
        result = EmailTestResult(sent=False, to=admin.email, problem=str(err))
    await audit_log(
        db,
        action="EMAIL_TEST_SENT",
        user_id=admin.user_id,
        ip_address=client_ip(request),
        details={"sent": result.sent, "problem": result.problem},
    )
    await db.commit()
    return result

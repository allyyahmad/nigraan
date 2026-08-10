"""
Audit logging helper.

Usage:
    await audit_log(db, action="LOGIN", user_id=user.user_id,
                    ip_address=request.client.host,
                    details={"email": user.email})
"""

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import AuditLog


async def audit_log(
    db: AsyncSession,
    action: str,
    user_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Insert an AuditLog row and flush (does NOT commit — caller owns transaction)."""
    entry = AuditLog(
        log_id=uuid.uuid4(),
        user_id=user_id,
        action=action,
        ip_address=ip_address,
        ts=datetime.now(timezone.utc),
        details=details,
    )
    db.add(entry)
    await db.flush()

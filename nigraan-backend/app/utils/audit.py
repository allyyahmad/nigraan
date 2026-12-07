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

from fastapi import Request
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


def client_ip(request: Request) -> str | None:
    """Best-effort caller address for the audit trail.

    Trusts `X-Forwarded-For` because the edge server sits behind a reverse
    proxy on the premises. That header is client-supplied and therefore
    spoofable — acceptable for an audit note on a LAN, and **not** acceptable
    as an input to any authorisation decision. Nothing here makes one.
    """
    from app.core.config import settings

    # Behind a proxy that names the caller in a header it controls
    # (`CLIENT_IP_HEADER`, e.g. Cloudflare's `CF-Connecting-IP`), that header
    # and only that one: the rate limit is keyed on this address.
    trusted = settings.CLIENT_IP_HEADER.strip()
    if trusted:
        named = request.headers.get(trusted)
        if named:
            return named.split(",")[0].strip()
        return request.client.host if request.client else None
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None

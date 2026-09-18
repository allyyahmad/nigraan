"""`GET /admin/exports` — FR-M10-09b's reported size, task 5.11.

> The export directory SHALL have a **bounded retention (default 180 days)**
> with automatic cleanup, and **its total size SHALL be reported** in the M13
> status page. An unbounded nightly writer on the same disk as the database is
> a slow-motion outage.

**The size is the half that is easy to skip**, and it is the half that catches
the outage. Retention alone bounds the export in *time*; nothing bounds it in
*bytes*, so a busy estate can fill a disk well inside 180 days and the first
symptom is Postgres failing to write. A number on a status page is what turns
that into something somebody notices in advance.

**`ADMIN` only, read-only, and the volume is mounted `:ro` behind it.** The
nightly task is the only thing that should ever write a training set — an
export an API request can alter is a dataset nobody can trust.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.deps import require_role
from app.core.config import settings
from app.export.service import KEEP_DAYS, SOURCES, total_bytes
from app.models.user import User, UserRole
from app.schemas.export import ExportStatusOut

router = APIRouter(prefix="/admin/exports", tags=["admin"])


def _scan() -> tuple[list[str], int]:
    """Blocking, and called through `to_thread`. See the handler's note."""
    root = Path(settings.EXPORT_ROOT)
    days = (
        sorted((p.name for p in root.iterdir() if p.is_dir()), reverse=True)
        if root.exists()
        else []
    )
    return days, total_bytes()


@router.get("", response_model=ExportStatusOut)
async def export_status(
    _admin: Annotated[User, Depends(require_role(UserRole.ADMIN))],
) -> ExportStatusOut:
    """What the export directory holds, and how much disk it is using.

    **The filesystem walk runs in a thread.** `total_bytes` is an `rglob` over
    a directory that grows for 180 days; doing that on the event loop stalls
    every other request on this process for its duration. Ruff's ASYNC240
    caught the direct `iterdir` here — it could not see the same blocking walk
    inside `total_bytes`, which is why both are moved together rather than only
    the one that was flagged.
    """
    days, size = await asyncio.to_thread(_scan)

    return ExportStatusOut(
        exports=days,
        newest=days[0] if days else None,
        total_bytes=size,
        total_mb=round(size / 1e6, 2),
        keep_days=KEEP_DAYS,
        sources=list(SOURCES),
        root=settings.EXPORT_ROOT,
    )

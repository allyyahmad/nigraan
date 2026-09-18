"""Response shape for `GET /admin/exports` — FR-M10-09b."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ExportStatusOut(BaseModel):
    """What the active-learning export directory holds.

    `total_bytes` is the field FR-M10-09b actually asks for; `total_mb` exists
    because a status page reads better in megabytes and rounding it client-side
    invites two surfaces to round differently.
    """

    exports: list[str] = Field(description="Export dates, newest first")
    newest: str | None
    total_bytes: int = Field(description="FR-M10-09b — the size an unbounded writer would grow")
    total_mb: float
    keep_days: int
    sources: list[str] = Field(
        description="FR-M10-09's three label sources; an export missing positives is refused"
    )
    root: str

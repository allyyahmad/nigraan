"""Response shape for `GET /admin/backups` — FR-M13-08."""

from __future__ import annotations

from pydantic import BaseModel, Field


class BackupStatusOut(BaseModel):
    """What the secondary disk holds, and whether to worry about it.

    `stale` is computed here rather than left to the client, so the web console
    and the mobile app cannot disagree about when a backup has been missed —
    and so "no backups at all" reads as stale rather than as an empty list
    somebody has to interpret.
    """

    snapshots: list[str] = Field(description="Snapshot dates, newest first")
    newest: str | None = Field(description="The most recent snapshot, if any")
    age_hours: float | None = Field(description="How old the newest snapshot is")
    stale: bool = Field(description="True when the newest is missing or overdue")
    evidence_included: bool = Field(
        description="FR-M13-08a — whether MinIO objects are mirrored alongside the dump"
    )
    keep_daily: int
    keep_weekly: int
    root: str

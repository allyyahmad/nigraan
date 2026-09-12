"""Coverage-gap contracts — FR-M02-04b."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.coverage import GapCause


class CoverageGapOut(BaseModel):
    """One period during which a camera was not watching at full rate.

    `gap_end` is null while the gap is still open, which is the state an
    operator most needs to see — "we are blind *now*" rather than "we were".
    """

    gap_id: uuid.UUID
    camera_id: uuid.UUID
    gap_start: datetime
    gap_end: datetime | None
    cause: GapCause
    created_at: datetime

    model_config = {"from_attributes": True}


class CoverageAnswer(BaseModel):
    """The answer to "were we blind here?" for one window.

    Deliberately more than a list. The question is asked while reviewing an
    incident — "was the adjacent camera dark when this happened?" — and a bare
    array makes the reader do the arithmetic that decides it.
    """

    window_start: datetime
    window_end: datetime
    camera_id: uuid.UUID | None

    #: True if any gap overlapped the window at all. The headline.
    blind: bool
    #: Seconds of the window covered by at least one gap, per camera summed.
    blind_seconds: float
    #: How many of those gaps are still open.
    ongoing: int

    gaps: list[CoverageGapOut]

"""M10 analytics contracts — FR-M10-03."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from app.models.metrics import GatekeeperStage


class FunnelStage(BaseModel):
    """One stage of the cascade over the requested window."""

    stage: GatekeeperStage
    # Both, always. "Bouncer 2 passed 10%" says nothing without knowing what
    # reached Bouncer 2, and a funnel is only readable end to end.
    frames_in: int
    frames_passed: int
    # Precomputed so the chart, the report and the CLI cannot each divide
    # differently and disagree about the same number.
    pass_rate: float = Field(ge=0.0, le=1.0)


class FunnelResponse(BaseModel):
    window_hours: int
    camera_id: uuid.UUID | None
    shadow_mode: bool

    frames_in: int
    reaching_tier1: int
    # SC-3's headline: target < 0.10.
    reaching_tier1_ratio: float = Field(ge=0.0, le=1.0)

    # In cascade order. Stages with no data are absent rather than zeroed —
    # a zeroed stage looks identical to a broken one.
    stages: list[FunnelStage]

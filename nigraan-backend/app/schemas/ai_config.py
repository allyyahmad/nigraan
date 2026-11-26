"""AI pipeline configuration payloads — FR-M13-05.

The ranges here duplicate the `CHECK` constraints on `ai_config`, and that is
intentional. The database is the backstop for every writer; this is the one that
can answer **422 with a field name** instead of an opaque `IntegrityError`, and
an operator who typed `1.5` into a threshold deserves to be told which box.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


class AIConfigOut(BaseModel):
    """The live configuration, plus which of it currently reaches anything."""

    model_config = ConfigDict(from_attributes=True)

    motion_min_ratio: float
    motion_max_ratio: float
    person_conf_threshold: float
    chaos_threshold: float

    tier1_confidence: float
    aggregator_k: int
    aggregator_n: int
    weapon_detector_stride: int
    low_light_enabled: bool
    reid_similarity_threshold: float
    reid_embedding_interval_seconds: float

    #: FR-M12-13's admin switch — off unless somebody turned it on.
    cloud_generation_enabled: bool = False
    #: FR-M12-13: *"state in plain language exactly what is transmitted."*
    #: Derived from the policy rather than written beside it, so it cannot drift
    #: from what the code actually sends.
    generation_locality: str = ""

    updated_at: datetime
    updated_by: uuid.UUID | None = None

    #: Names of the fields a change to which reaches a running pipeline **now**.
    #: Sent so the admin surface can mark the rest as pending rather than
    #: offering eleven controls of which four do something — which is the kind
    #: of screen this project has already had to pull apart once.
    applied_today: list[str] = Field(default_factory=list)

    #: Whether a pipeline is running (its heartbeat is fresh), whether it has
    #: applied the configuration as stored now, and when it last applied one.
    pipeline_running: bool = False
    pipeline_current: bool = False
    pipeline_applied_at: datetime | None = None


class AIConfigUpdate(BaseModel):
    """A partial update. Every field optional; at least one required.

    **No `config_id`.** There is one row and the endpoint knows which.
    """

    motion_min_ratio: float | None = Field(default=None, ge=0.0, lt=1.0)
    motion_max_ratio: float | None = Field(default=None, gt=0.0, le=1.0)
    person_conf_threshold: float | None = Field(default=None, gt=0.0, le=1.0)
    chaos_threshold: float | None = Field(default=None, ge=0.0, le=1.0)

    tier1_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    aggregator_k: int | None = Field(default=None, ge=1, le=100)
    aggregator_n: int | None = Field(default=None, ge=1, le=100)
    # FR-M03-09's duty cycle: 1 in N Bouncer-2 passes. Bounded so a change
    # cannot uncap the CPU budget (WORKFLOW G5) — 1 runs it on every pass.
    weapon_detector_stride: int | None = Field(default=None, ge=1, le=30)
    low_light_enabled: bool | None = None
    reid_similarity_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    reid_embedding_interval_seconds: float | None = Field(default=None, gt=0.0, le=60.0)
    cloud_generation_enabled: bool | None = None

    @model_validator(mode="after")
    def _at_least_one(self) -> AIConfigUpdate:
        if not self.model_fields_set:
            raise ValueError("no fields to update")
        return self

    def changes(self) -> dict[str, object]:
        """Only what the caller actually sent.

        `model_fields_set` rather than `exclude_none`, so a field can be set to
        a falsy value — `low_light_enabled=False` is a real instruction and
        `exclude_none` would keep it while `exclude_defaults` would drop it.
        """
        return {name: getattr(self, name) for name in self.model_fields_set}

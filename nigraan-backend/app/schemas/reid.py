"""Response shapes for the suspect trail — FR-M04-04/04a, task 5.10."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CandidateOut(BaseModel):
    """One person who was in frame when the incident was raised.

    **No score.** These are not matches against anything — they are everybody
    the camera saw, and the operator is choosing among them. A number here
    would imply the system had already formed an opinion about which of them is
    the suspect, which is exactly what FR-M04-04a forbids.
    """

    model_config = ConfigDict(from_attributes=True)

    sighting_id: uuid.UUID
    person_id: uuid.UUID
    camera_id: uuid.UUID
    ts: datetime
    bbox: list | None = Field(description="[x, y, w, h] in the frame this crop came from")
    snapshot_url: str | None
    is_new_identity: bool = Field(
        description="True when this sighting started a new identity rather than joining one"
    )


class TrailPointOut(BaseModel):
    """One stop on a trail."""

    model_config = ConfigDict(from_attributes=True)

    sighting_id: uuid.UUID
    camera_id: uuid.UUID
    ts: datetime
    #: **Always shown, never rounded away.** A 0.76 link and a 0.98 link are
    #: different claims about a person, and a surface that hides the number
    #: presents them as the same.
    score: float
    is_subject: bool


class TrailOut(BaseModel):
    """A chosen person's movements, and the gaps in them."""

    incident_id: uuid.UUID
    subject_sighting_id: uuid.UUID
    threshold: float = Field(description="The cosine floor every link had to clear")
    window_minutes: int
    #: One plain sentence — also what FR-M12-03's narrator is given, so the
    #: dashboard and the briefing describe the same movement the same way.
    summary: str
    points: list[TrailPointOut]
    #: FR-M04-06. Periods where no camera saw the subject for longer than the
    #: configured gap: **"we were not watching", not "they were not moving."**
    blind_spots: list[dict]

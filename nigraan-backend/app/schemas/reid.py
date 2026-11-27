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


class RoutePreviewOut(BaseModel):
    """Where a suggested person's route has got to, before anyone opens it.

    Worked out on the server when the suggestions are asked for, so an operator
    choosing whom to follow can see at a glance who has moved on. The full trail,
    with its second check, is drawn only for the person the operator picks.
    """

    cameras: int = Field(description="Cameras this person was matched on, the alert's included")
    last_camera_id: uuid.UUID | None = None
    last_seen: datetime | None = None
    moved: bool = Field(description="Last seen on a different camera from the alert's")


class SuggestedSubjectOut(CandidateOut):
    """A person the system proposes to follow, with why.

    A person of interest in the incident: someone involved at the moment it was
    raised. It is not a finding of guilt, and the model cannot tell an aggressor
    from a victim. **A suggestion, not a choice (FR-M04-04a)**: the operator picks
    whom to follow, from these or anyone else in frame.
    """

    rank: int = Field(description="1 is the system's first choice")
    contacts: int = Field(description="How many other people were in contact with this one")
    reason: str
    route: RoutePreviewOut | None = None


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


class TrailStopOut(BaseModel):
    """One stop on the route: an unbroken stay on one camera."""

    camera_id: uuid.UUID
    first_seen: datetime
    last_seen: datetime
    sightings: int
    best_score: float | None
    snapshot_url: str | None
    has_subject: bool


class PossibleStopOut(BaseModel):
    """D70: look-alikes on another camera, for the operator to judge. Not a move."""

    camera_id: uuid.UUID
    first_seen: datetime
    last_seen: datetime
    sightings: int
    #: The live model's best score for this run.
    quick_score: float
    #: The stronger model's second opinion, or `None` if it could not run.
    check_score: float | None
    snapshot_url: str | None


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
    #: The route, in order. What a person reads; `points` is the detail behind it.
    stops: list[TrailStopOut] = []
    #: What a link to another camera had to clear, and how many did not (D68).
    cross_camera_threshold: float = 0.0
    weak_links_hidden: int = 0
    #: D70: possibly seen on other cameras, best first, and how many look-alikes
    #: the second check turned down.
    possible: list[PossibleStopOut] = []
    possible_ruled_out: int = 0
    verify_threshold: float = 0.0
    #: The model that made the second check, or `None` when none is installed.
    verifier: str | None = None

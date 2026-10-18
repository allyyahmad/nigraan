"""Duty and position payloads — FR-M11-03, FR-M08-02, closing D33."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.user import DutyStatus


class DutyUpdate(BaseModel):
    """What a guard sends when they go on or off shift.

    **No `guard_id`.** The mock the guard app is written against has one, and
    task 4.9 is scheduled to stop sending it — a body-supplied identity would
    let any guard put another on duty, or take them off it mid-incident. The
    server reads the subject from the token.
    """

    status: DutyStatus
    #: Optional first fix, so going on duty and reporting a position is one
    #: request rather than two — the guard app does both at the same moment.
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)


class PositionUpdate(BaseModel):
    """A GPS ping. FR-M08-02 expects one every 30 seconds while on duty."""

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class PushToken(BaseModel):
    """The phone's push address, for FR-M11-01's FCM dispatch. `None` forgets it."""

    token: str | None = Field(default=None, max_length=512)


class DutyState(BaseModel):
    """A guard's own view of their shift."""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    full_name: str
    duty_status: DutyStatus
    duty_changed_at: datetime | None = None
    last_lat: float | None = None
    last_lng: float | None = None
    last_position_at: datetime | None = None
    #: Whether the stored fix is recent enough to rank by distance. Computed
    #: with the same rule dispatch uses, so a guard cannot see "located" here
    #: while the dispatcher treats them as unlocated.
    position_fresh: bool = False


class GuardOnDuty(BaseModel):
    """What M08 draws on the map — FR-M08-02's badges."""

    user_id: uuid.UUID
    full_name: str
    badge_number: str | None = None
    duty_status: DutyStatus
    lat: float | None = None
    lng: float | None = None
    last_position_at: datetime | None = None
    position_fresh: bool = False
    #: Seconds since the last fix. Sent rather than left to the client to
    #: compute, because the client's clock is not the server's and a badge that
    #: claims freshness it does not have is worse than no badge.
    position_age_seconds: float | None = None


class NearestGuard(BaseModel):
    """FR-M08-04 / FR-M07-16's pre-selection, with its own caveat attached."""

    user_id: uuid.UUID
    full_name: str
    duty_status: DutyStatus
    metres: float | None = None
    #: False when no on-duty guard had a usable fix, so the pick is "someone on
    #: shift" rather than "the nearest". The operator surface shows the
    #: difference rather than presenting a guess as a measurement.
    by_distance: bool = False


class NearestGuardResponse(BaseModel):
    camera_id: uuid.UUID
    nearest: NearestGuard | None = None
    candidates: list[NearestGuard] = Field(default_factory=list)


class PanicRequest(BaseModel):
    """FR-M11-07's button press.

    **No `user_id`.** The guard is the token, for the same reason the duty
    endpoints take none: a body-supplied identity would let anyone raise a
    CRITICAL incident in somebody else's name.
    """

    #: Optional. An incident needs a camera to be mapped, dispatched to and
    #: given evidence — but **the guard should not have to know which camera
    #: covers where they are standing**, and making this required is what
    #: wiring the real app to this endpoint exposed. The server resolves it:
    #: nearest camera to the position sent, else to the guard's last stored
    #: fix, else their current assignment's camera.
    camera_id: uuid.UUID | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    #: FR-M11-08's offline queue replays. One press must not become two
    #: CRITICAL incidents.
    client_action_id: str | None = Field(default=None, max_length=255)


class PanicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    panic_id: uuid.UUID
    user_id: uuid.UUID
    incident_id: uuid.UUID | None = None
    lat: float | None = None
    lng: float | None = None
    ts: datetime


class GuardIncident(BaseModel):
    """An incident as the guard app needs it — FR-M11-03, FR-M11-04.

    **`allowed_transitions` comes from the server's own state machine**, so the
    app never keeps a second copy. See `state_machine.transitions_for`: the copy
    the guard app carried had already lost FR-M06-17's decline path.
    """

    model_config = ConfigDict(from_attributes=True)

    incident_id: uuid.UUID
    camera_id: uuid.UUID
    crime_class: str
    priority: str
    status: str
    source: str
    detection_time: datetime
    guard_id: uuid.UUID | None = None
    allowed_transitions: list[str] = Field(default_factory=list)
    # Where to go (F3, scene 5): a guard cannot read `/cameras`, and an
    # assignment that names no place sends them to ask on the radio.
    camera_name: str | None = None
    camera_area: str | None = None
    lat: float | None = None
    lng: float | None = None

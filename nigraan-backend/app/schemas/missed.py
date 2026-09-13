"""What the operator reports, and what comes back — FR-M07-08, task 4.7."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.incident import CrimeClass

#: How far back a report may reach. Generous against the ~75 s buffer, because
#: **the record is worth having even when the clip is not**: an operator
#: remembering yesterday's missed break-in is still measuring recall, and
#: refusing the report to protect a clip that was never going to exist would
#: discard the more valuable half.
MAX_BACKDATE = timedelta(days=7)


class MissedDetectionCreate(BaseModel):
    """FR-M07-08: camera, approximate time (defaulting to now), and class."""

    camera_id: uuid.UUID
    #: Optional, defaulting to now — the requirement says so, and an operator
    #: reporting something they have just watched should not have to type a
    #: timestamp to do it.
    event_ts: datetime | None = None
    crime_class: CrimeClass

    @field_validator("event_ts")
    @classmethod
    def _must_be_in_the_past(cls, value: datetime | None) -> datetime | None:
        """**A miss is something that already happened.**

        A future timestamp would ask the buffer for frames that do not exist and
        would file a training example against footage nobody has seen. A few
        seconds of clock skew between an operator's browser and the server is
        ordinary, though, so the boundary is tolerant rather than exact.
        """
        if value is None:
            return None
        moment = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
        now = datetime.now(timezone.utc)
        if moment > now + timedelta(minutes=5):
            raise ValueError("event_ts is in the future")
        if moment < now - MAX_BACKDATE:
            raise ValueError(f"event_ts is more than {MAX_BACKDATE.days} days ago")
        return moment

    @field_validator("crime_class")
    @classmethod
    def _must_name_what_was_seen(cls, value: CrimeClass) -> CrimeClass:
        """`UNCLASSIFIED` and `CAMERA_OFFLINE` are members of the enum and are
        not answers here.

        The first is what the *system* says when it cannot tell; an operator
        reporting a miss watched the thing happen and can name it, and a
        training example labelled "something" teaches nothing. The second is a
        system fact the pipeline raises for itself (FR-M02-04a) and is not an
        event anybody witnessed.
        """
        if value in (CrimeClass.UNCLASSIFIED, CrimeClass.CAMERA_OFFLINE):
            raise ValueError(f"{value.value} is not something an operator can report as missed")
        return value


class MissedDetectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    missed_id: uuid.UUID
    camera_id: uuid.UUID
    user_id: uuid.UUID
    event_ts: datetime
    crime_class: CrimeClass
    reported_at: datetime
    #: Pre-signed and time-limited when a clip exists, exactly like an
    #: incident's — never the storage key. `None` while extraction is still in
    #: flight, and `None` for good if the buffer had already moved on.
    clip_url: str | None = None
    #: Whether M10's active-learning export has collected this row yet.
    exported: bool = False
    #: Whether the pipeline is expected to produce a clip, judged from the
    #: camera's live buffer at the moment of reporting. Advisory: it answers
    #: "will there be a clip?" before the operator goes looking for one.
    clip_expected: bool = False


class MissedDetectionPage(BaseModel):
    items: list[MissedDetectionOut] = Field(default_factory=list)
    total: int

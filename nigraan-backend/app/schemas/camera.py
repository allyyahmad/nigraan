import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from app.models.camera import CameraStatus


class CameraOut(BaseModel):
    camera_id: uuid.UUID
    name: str
    gps_lat: float
    gps_lng: float
    #: The estate area this camera watches — free text since D36, where it was
    #: a foreign key into `zones` that meant something else. The operator
    #: surface rendered that id as a truncated UUID; a name is what it was for.
    area: str | None
    frame_skip: int
    status: CameraStatus
    last_heartbeat: datetime | None
    prefer_substream: bool
    #: Whether a sub-stream address is stored; the address itself, like the
    #: main one, is never sent back (FR-M02-05).
    has_substream: bool
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


def _name(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("A name is needed.")
    return value


class CameraCreate(BaseModel):
    """A new camera (B3). The addresses are write-only: encrypted on the way
    in and never returned (FR-M02-05)."""

    name: str = Field(..., min_length=1, max_length=255)
    rtsp_url: str = Field(..., min_length=1, max_length=1024)
    rtsp_substream_url: str | None = Field(None, max_length=1024)
    gps_lat: float = Field(..., ge=-90, le=90)
    gps_lng: float = Field(..., ge=-180, le=180)
    area: str | None = Field(None, max_length=255)
    prefer_substream: bool = False

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str) -> str:
        return _name(value)


class CameraUpdate(BaseModel):
    """Only the fields sent change. An address sent replaces the stored one; a
    sub-stream address sent empty removes it."""

    name: str | None = Field(None, min_length=1, max_length=255)
    rtsp_url: str | None = Field(None, min_length=1, max_length=1024)
    rtsp_substream_url: str | None = Field(None, max_length=1024)
    gps_lat: float | None = Field(None, ge=-90, le=90)
    gps_lng: float | None = Field(None, ge=-180, le=180)
    area: str | None = Field(None, max_length=255)
    prefer_substream: bool | None = None
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def _clean_name(cls, value: str | None) -> str | None:
        return None if value is None else _name(value)


class ConnectionTest(BaseModel):
    rtsp_url: str = Field(..., min_length=1, max_length=1024)


class ConnectionResult(BaseModel):
    """Test Connection's answer: the picture and its size, or what went wrong."""

    ok: bool
    message: str
    width: int | None = None
    height: int | None = None
    #: The frame as a `data:image/jpeg` URL, scaled to 640 wide at most.
    snapshot: str | None = None

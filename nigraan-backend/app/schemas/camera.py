import uuid
from datetime import datetime

from pydantic import BaseModel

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
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class CameraCreate(BaseModel):
    name: str
    rtsp_url_encrypted: str
    gps_lat: float
    gps_lng: float
    area: str | None = None
    frame_skip: int = 3
    prefer_substream: bool = False

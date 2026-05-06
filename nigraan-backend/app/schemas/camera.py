import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.camera import CameraStatus


class CameraOut(BaseModel):
    camera_id: uuid.UUID
    name: str
    gps_lat: float
    gps_lng: float
    zone_id: str | None
    frame_skip: int
    status: CameraStatus
    last_heartbeat: datetime | None
    is_ptz_capable: bool
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class CameraCreate(BaseModel):
    name: str
    rtsp_url_encrypted: str
    gps_lat: float
    gps_lng: float
    zone_id: str | None = None
    frame_skip: int = 3
    is_ptz_capable: bool = False

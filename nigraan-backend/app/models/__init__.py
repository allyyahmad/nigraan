"""SQLAlchemy model registry.

Importing every model here is what populates `Base.metadata`, which is what
`alembic/env.py` reads for autogenerate. A model that is not imported here is
invisible to migrations — it will not be created, and autogenerate will happily
propose dropping its table if one already exists.
"""

from app.models.camera import Camera, CameraStatus
from app.models.coverage import CoverageGap, GapCause
from app.models.incident import (
    CrimeClass,
    Incident,
    IncidentEvent,
    IncidentPriority,
    IncidentStatus,
)
from app.models.metrics import GatekeeperMetric, GatekeeperStage, MissedDetection
from app.models.user import AuditLog, User, UserRole
from app.models.zone import Zone

__all__ = [
    "User",
    "UserRole",
    "AuditLog",
    "Camera",
    "CameraStatus",
    "Incident",
    "IncidentEvent",
    "CrimeClass",
    "IncidentPriority",
    "IncidentStatus",
    # Phase 1 task 1.2 — D10, D11, D16
    "Zone",
    "CoverageGap",
    "GapCause",
    "GatekeeperMetric",
    "GatekeeperStage",
    "MissedDetection",
]

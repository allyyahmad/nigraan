"""SQLAlchemy model registry.

Importing every model here is what populates `Base.metadata`, which is what
`alembic/env.py` reads for autogenerate. A model that is not imported here is
invisible to migrations — it will not be created, and autogenerate will happily
propose dropping its table if one already exists.
"""

from app.models.account_link import AccountLink, LinkPurpose
from app.models.ai_config import AIConfig
from app.models.assistant import AssistantQuery
from app.models.camera import Camera, CameraStatus
from app.models.coverage import CoverageGap, GapCause
from app.models.evidence import EvidenceRecord
from app.models.incident import (
    CrimeClass,
    DismissalReason,
    GuardOutcome,
    Incident,
    IncidentEvent,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
)
from app.models.metrics import GatekeeperMetric, GatekeeperStage, MissedDetection
from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.models.panic import PanicAlert, PanicSource
from app.models.person import Person, PersonSighting
from app.models.shadow import ShadowAlert
from app.models.user import AuditLog, Language, User, UserRole
from app.models.zone import Zone

__all__ = [
    "AccountLink",
    "LinkPurpose",
    "ShadowAlert",
    "Person",
    "PersonSighting",
    "AIConfig",
    "AssistantQuery",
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
    # Realigned to the ERD by migration 003 — D2, D4, D9, D19
    "IncidentSource",
    "DismissalReason",
    "GuardOutcome",
    "Language",
    # Phase 1 task 1.2 — D10, D11, D16
    "Zone",
    "CoverageGap",
    "GapCause",
    "EvidenceRecord",
    "GatekeeperMetric",
    "GatekeeperStage",
    "MissedDetection",
    "Notification",
    "NotificationChannel",
    "NotificationStatus",
    "PanicAlert",
    "PanicSource",
]

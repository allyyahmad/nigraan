"""
Incident state machine.

Defines the legal transitions and which roles may trigger each one.
Raises HTTP 409 on illegal transitions (per spec).
"""
from fastapi import HTTPException, status

from app.models.incident import IncidentStatus
from app.models.user import UserRole

# (current_status, target_status) → set of allowed roles
TRANSITIONS: dict[tuple[IncidentStatus, IncidentStatus], set[UserRole]] = {
    (IncidentStatus.DETECTED, IncidentStatus.PENDING_VERIFICATION): {
        UserRole.ADMIN,
        UserRole.OPERATOR,
        UserRole.SECURITY_COMMAND,
    },
    (IncidentStatus.PENDING_VERIFICATION, IncidentStatus.VERIFIED): {
        UserRole.OPERATOR,
    },
    (IncidentStatus.PENDING_VERIFICATION, IncidentStatus.DISMISSED): {
        UserRole.OPERATOR,
    },
    (IncidentStatus.VERIFIED, IncidentStatus.DISPATCHED): {
        UserRole.SECURITY_COMMAND,
    },
    (IncidentStatus.DISPATCHED, IncidentStatus.ACKNOWLEDGED): {
        UserRole.FIELD_GUARD,
    },
    (IncidentStatus.ACKNOWLEDGED, IncidentStatus.ON_SCENE): {
        UserRole.FIELD_GUARD,
    },
    (IncidentStatus.ON_SCENE, IncidentStatus.RESOLVED): {
        UserRole.FIELD_GUARD,
    },
}


def assert_transition(
    current: IncidentStatus,
    target: IncidentStatus,
    actor_role: UserRole,
) -> None:
    """
    Validate that the transition from `current` → `target` is legal for
    `actor_role`.

    Raises:
        HTTP 409 — transition not defined in the state machine.
        HTTP 403 — transition is valid but role is not permitted.
    """
    allowed_roles = TRANSITIONS.get((current, target))

    if allowed_roles is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Transition {current.value} → {target.value} is not a "
                "valid state machine step"
            ),
        )

    if actor_role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Role {actor_role.value} is not permitted to perform "
                f"{current.value} → {target.value}"
            ),
        )

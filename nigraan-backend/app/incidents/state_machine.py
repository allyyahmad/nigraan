"""Incident state machine — the legal transitions and who may make them.

Transcribed from the state diagram in SRS_v2 §6 (and its twin in WORKFLOW_v2),
which is the authoritative edge list. FR-M06-03 and FR-M06-03a give the rules in
prose; where prose and diagram could be read differently, the diagram wins
because it is exhaustive.

    DETECTED ─┬─> PENDING_VERIFICATION ─┬─> VERIFIED ─┬─> DISPATCHED ─> ACKNOWLEDGED
              │                         │             │       │              │
              └─> VERIFIED (CRITICAL)   └─> DISMISSED  └─> DISMISSED          v
                                                              ^            ON_SCENE
                                              (guard rejects) │               │
                                        VERIFIED <────────────┘               v
                                                                          RESOLVED

**Illegal transitions return 409; forbidden roles return 403.** The distinction
matters to a client: 409 means "not from here", which retrying will never fix,
and 403 means "not by you", which a different user could.
"""

from fastapi import HTTPException, status

from app.models.incident import IncidentStatus
from app.models.user import UserRole

# Roles that hold control-room authority. FR-M06-03a: the operator is on-site
# continuously and holds the video context, so requiring a frequently off-site
# second party to relay a judgement they just made adds latency without adding
# information. Security Command retains dispatch, reassignment and override.
_CONTROL_ROOM = {UserRole.OPERATOR, UserRole.SECURITY_COMMAND}

# (current, target) → roles permitted to make the move.
TRANSITIONS: dict[tuple[IncidentStatus, IncidentStatus], set[UserRole]] = {
    # ── Entry ─────────────────────────────────────────────────────────────────
    # Both entries are made by the system at creation, not by a user acting on
    # an existing incident. ADMIN appears because the seeding and test-fixture
    # route posts incidents directly; no human takes these paths in production.
    (IncidentStatus.DETECTED, IncidentStatus.PENDING_VERIFICATION): {
        UserRole.ADMIN,
        *_CONTROL_ROOM,
    },
    # CRITICAL fast path (FR-M06-02a): human review happens *after* dispatch,
    # not before.
    (IncidentStatus.DETECTED, IncidentStatus.VERIFIED): {
        UserRole.ADMIN,
        *_CONTROL_ROOM,
    },
    # ── Triage ────────────────────────────────────────────────────────────────
    # Either control-room role, per FR-M06-02a's HIGH tier: an incident sits in
    # both queues at once and "either role may verify or dismiss it".
    (IncidentStatus.PENDING_VERIFICATION, IncidentStatus.VERIFIED): set(_CONTROL_ROOM),
    (IncidentStatus.PENDING_VERIFICATION, IncidentStatus.DISMISSED): set(_CONTROL_ROOM),
    # ── Dispatch ──────────────────────────────────────────────────────────────
    (IncidentStatus.VERIFIED, IncidentStatus.DISPATCHED): set(_CONTROL_ROOM),
    # Recall / stand-down. FR-M06-02b requires an auto-dispatch to be reversible
    # by a human in one action, from either side of it.
    (IncidentStatus.VERIFIED, IncidentStatus.DISMISSED): set(_CONTROL_ROOM),
    (IncidentStatus.DISPATCHED, IncidentStatus.DISMISSED): set(_CONTROL_ROOM),
    # ── Field ─────────────────────────────────────────────────────────────────
    (IncidentStatus.DISPATCHED, IncidentStatus.ACKNOWLEDGED): {UserRole.FIELD_GUARD},
    # The guard declines the assignment — wrong guard, already elsewhere, cannot
    # attend. It returns to VERIFIED so somebody else can be sent, rather than
    # being dismissed: the incident is still real, only the assignment failed.
    (IncidentStatus.DISPATCHED, IncidentStatus.VERIFIED): {UserRole.FIELD_GUARD},
    (IncidentStatus.ACKNOWLEDGED, IncidentStatus.ON_SCENE): {UserRole.FIELD_GUARD},
    (IncidentStatus.ON_SCENE, IncidentStatus.RESOLVED): {UserRole.FIELD_GUARD},
    # ── Reopen ────────────────────────────────────────────────────────────────
    # FR-M06-13: DISMISSED is not terminal for 24 hours. ADMIN is included here
    # and nowhere else operational, because the requirement names all three
    # roles explicitly — a mis-click on a real crime must be recoverable, and
    # restricting who can undo it narrows the recovery path for no benefit.
    #
    # The window itself is enforced by the endpoint, which knows when the
    # dismissal happened; this table only says the edge exists and who may
    # take it.
    (IncidentStatus.DISMISSED, IncidentStatus.PENDING_VERIFICATION): {
        UserRole.ADMIN,
        *_CONTROL_ROOM,
    },
}

# Targets that require a bounded reason. Dismissal feeds the active-learning
# export (FR-M07-06) and a rejection has to say why the guard could not attend.
REQUIRES_REASON = {IncidentStatus.DISMISSED}

# Terminal states. RESOLVED is genuinely final; DISMISSED is not, for 24 hours.
TERMINAL = {IncidentStatus.RESOLVED}


def allowed_targets(current: IncidentStatus, actor_role: UserRole) -> set[IncidentStatus]:
    """Every state `actor_role` may move an incident in `current` to.

    Exists so a client can render only the actions a user can actually take,
    instead of offering buttons that return 403.
    """
    return {
        target
        for (frm, target), roles in TRANSITIONS.items()
        if frm is current and actor_role in roles
    }


def assert_transition(
    current: IncidentStatus,
    target: IncidentStatus,
    actor_role: UserRole,
) -> None:
    """Validate `current → target` for `actor_role`.

    Raises:
        409 — the edge does not exist. Retrying will never help.
        403 — the edge exists but not for this role. Someone else could.
    """
    allowed_roles = TRANSITIONS.get((current, target))

    if allowed_roles is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Transition {current.value} → {target.value} is not a valid state machine step"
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


def transitions_for(status: IncidentStatus, role: UserRole) -> list[IncidentStatus]:
    """Every status this role may move an incident to from here.

    **Exists so no client has to keep its own copy of the table.** The guard app
    carried one — `GUARD_TRANSITIONS`, a hand-written subset — and it had
    already drifted: it offered `DISPATCHED → ACKNOWLEDGED` and omitted
    `DISPATCHED → VERIFIED` entirely, which is FR-M06-17's decline path. A guard
    who could not attend had no way to say so, because a duplicated rule had
    quietly lost one.

    Ordered, so a client rendering buttons gets a stable sequence rather than a
    set that reshuffles between requests.
    """
    allowed = [
        target
        for (source, target), roles in TRANSITIONS.items()
        if source is status and role in roles
    ]
    return sorted(allowed, key=lambda s: s.value)

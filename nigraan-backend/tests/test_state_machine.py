"""The incident state machine — FR-M06-03, FR-M06-03a, FR-M06-02a/02b.

This file is deliberately exhaustive. The state machine is the one place where a
quiet mistake is expensive in both directions: a **missing** edge blocks real
work at three in the morning, and a **spurious** one lets a role take an action
the design says it may not. Neither shows up in a happy-path test.

So the tests below do not sample. They walk the entire
`status × status × role` product — 320 combinations — and assert the outcome
against the table, and separately assert the table itself against the state
diagram transcribed from SRS_v2 §6.

The most important test here is `test_the_table_matches_the_specification`.
Everything else could pass while the table quietly disagreed with the document.
"""

import itertools

import pytest
from fastapi import HTTPException

from app.incidents.state_machine import (
    TERMINAL,
    TRANSITIONS,
    allowed_targets,
    assert_transition,
)
from app.models.incident import IncidentStatus
from app.models.user import UserRole

OP = UserRole.OPERATOR
SC = UserRole.SECURITY_COMMAND
FG = UserRole.FIELD_GUARD
AD = UserRole.ADMIN
SM = UserRole.SOCIETY_MANAGER

S = IncidentStatus
CONTROL = {OP, SC}

# Transcribed by hand from the state diagram in SRS_v2 §6, which WORKFLOW_v2 §
# repeats identically. Written out in full rather than derived from the
# implementation — a test that computes its expectation from the code under test
# proves only that the code equals itself.
SPEC_EDGES: dict[tuple[IncidentStatus, IncidentStatus], set[UserRole]] = {
    (S.DETECTED, S.PENDING_VERIFICATION): {AD, OP, SC},
    (S.DETECTED, S.VERIFIED): {AD, OP, SC},
    (S.PENDING_VERIFICATION, S.VERIFIED): CONTROL,
    (S.PENDING_VERIFICATION, S.DISMISSED): CONTROL,
    (S.VERIFIED, S.DISPATCHED): CONTROL,
    (S.VERIFIED, S.DISMISSED): CONTROL,
    (S.DISPATCHED, S.ACKNOWLEDGED): {FG},
    (S.DISPATCHED, S.VERIFIED): {FG},
    (S.DISPATCHED, S.DISMISSED): CONTROL,
    (S.ACKNOWLEDGED, S.ON_SCENE): {FG},
    (S.ON_SCENE, S.RESOLVED): {FG},
    # FR-M06-13 names all three roles in prose. The diagram shows the edge but
    # not who may take it, which is why this one is read from the requirement
    # rather than the picture.
    (S.DISMISSED, S.PENDING_VERIFICATION): {AD, OP, SC},
}


# ── The table against the document ────────────────────────────────────────────


def test_the_table_matches_the_specification():
    """The single most load-bearing assertion in this file.

    If the implementation and the state diagram ever diverge, this fails and
    names the exact edge — rather than the divergence surfacing months later as
    a guard who cannot acknowledge a dispatch.
    """
    assert set(TRANSITIONS) == set(SPEC_EDGES), (
        f"edges only in code: {sorted(map(str, set(TRANSITIONS) - set(SPEC_EDGES)))}\n"
        f"edges only in spec: {sorted(map(str, set(SPEC_EDGES) - set(TRANSITIONS)))}"
    )
    for edge, roles in SPEC_EDGES.items():
        assert TRANSITIONS[edge] == roles, f"{edge}: {TRANSITIONS[edge]} != {roles}"


# ── The exhaustive matrix ─────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "current,target,role",
    list(itertools.product(list(IncidentStatus), list(IncidentStatus), list(UserRole))),
)
def test_every_combination_behaves_as_the_table_says(current, target, role):
    """All 8 x 8 x 5 combinations, with no sampling.

    409 means "not from here" and can never be fixed by retrying. 403 means "not
    by you" and someone else could. A client acts on that difference, so the two
    are asserted separately rather than as "an error".
    """
    roles = SPEC_EDGES.get((current, target))

    if roles is None:
        with pytest.raises(HTTPException) as exc:
            assert_transition(current, target, role)
        assert exc.value.status_code == 409
    elif role in roles:
        # Raises on failure, so completing without an exception is the assertion.
        assert_transition(current, target, role)
    else:
        with pytest.raises(HTTPException) as exc:
            assert_transition(current, target, role)
        assert exc.value.status_code == 403


# ── Named requirements ────────────────────────────────────────────────────────


def test_the_operator_may_dispatch():
    """FR-M06-03a, and the reason it exists.

    The operator is on-site, holds the video context and has just made the
    verification call. Relaying that through a frequently off-site second party
    adds latency without adding information. This was corrected in the documents
    long before it was corrected in the code.
    """
    assert OP in TRANSITIONS[(S.VERIFIED, S.DISPATCHED)]
    assert SC in TRANSITIONS[(S.VERIFIED, S.DISPATCHED)]


def test_dismissal_is_reachable_from_exactly_three_states():
    """FR-M06-03. Two of the three are the recall path (FR-M06-02b)."""
    sources = {frm for (frm, to) in TRANSITIONS if to is S.DISMISSED}
    assert sources == {S.PENDING_VERIFICATION, S.VERIFIED, S.DISPATCHED}


def test_a_critical_incident_can_enter_at_verified():
    """FR-M06-02a — review happens after dispatch, not before."""
    assert (S.DETECTED, S.VERIFIED) in TRANSITIONS


def test_a_guard_may_reject_an_assignment_back_to_verified():
    """The incident is still real; only the assignment failed.

    It must not land in DISMISSED — that would discard a genuine incident
    because one guard could not attend.
    """
    assert TRANSITIONS[(S.DISPATCHED, S.VERIFIED)] == {FG}
    assert (S.DISPATCHED, S.DISMISSED) in TRANSITIONS
    assert TRANSITIONS[(S.DISPATCHED, S.DISMISSED)] == CONTROL


def test_a_dismissal_can_be_reopened():
    """FR-M06-13 — DISMISSED is not terminal for 24 hours.

    The window itself is the endpoint's job; the table only says the edge exists
    and that all three named roles may take it.
    """
    assert TRANSITIONS[(S.DISMISSED, S.PENDING_VERIFICATION)] == {AD, OP, SC}


def test_resolved_is_the_only_terminal_state():
    assert TERMINAL == {S.RESOLVED}
    assert not [frm for (frm, _) in TRANSITIONS if frm is S.RESOLVED]
    assert [frm for (frm, _) in TRANSITIONS if frm is S.DISMISSED]


# ── Structural guarantees ─────────────────────────────────────────────────────


def test_no_transition_is_a_self_loop():
    """The 60 s and 90 s escalations are *events*, not status changes.

    The diagram draws them as self-loops for readability. Modelling them as
    transitions would let a timeout be mistaken for progress.
    """
    assert not [(f, t) for (f, t) in TRANSITIONS if f is t]


def test_every_status_is_reachable_from_detected():
    """An unreachable state is dead code that reads as a feature."""
    reachable, frontier = {S.DETECTED}, [S.DETECTED]
    while frontier:
        current = frontier.pop()
        for frm, to in TRANSITIONS:
            if frm is current and to not in reachable:
                reachable.add(to)
                frontier.append(to)
    assert reachable == set(IncidentStatus), f"unreachable: {set(IncidentStatus) - reachable}"


def test_a_society_manager_may_make_no_transition():
    """They read analytics; they do not run the control room."""
    assert not [roles for roles in TRANSITIONS.values() if SM in roles]


def test_a_guard_may_only_make_field_transitions():
    """No guard may verify, dismiss or dispatch."""
    guard_edges = {(f, t) for (f, t), roles in TRANSITIONS.items() if FG in roles}
    assert guard_edges == {
        (S.DISPATCHED, S.ACKNOWLEDGED),
        (S.DISPATCHED, S.VERIFIED),
        (S.ACKNOWLEDGED, S.ON_SCENE),
        (S.ON_SCENE, S.RESOLVED),
    }
    assert not [(f, t) for (f, t) in guard_edges if t is S.DISMISSED]


def test_admin_holds_no_triage_or_dispatch_authority():
    """ADMIN may create and may reopen — never verify, dismiss or dispatch.

    An administrator manages users and cameras; putting someone with no video
    context into the decision path would be wrong. Reopening is the deliberate
    exception, named by FR-M06-13: recovering a mis-click on a real crime is a
    recovery action, not a judgement, and narrowing who can perform it narrows
    the recovery path for no benefit.
    """
    admin_edges = {(f, t) for (f, t), roles in TRANSITIONS.items() if AD in roles}
    assert admin_edges == {
        (S.DETECTED, S.PENDING_VERIFICATION),
        (S.DETECTED, S.VERIFIED),
        (S.DISMISSED, S.PENDING_VERIFICATION),
    }
    for target in (S.VERIFIED, S.DISMISSED, S.DISPATCHED):
        assert AD not in TRANSITIONS.get((S.PENDING_VERIFICATION, target), set())
    assert AD not in TRANSITIONS[(S.VERIFIED, S.DISPATCHED)]


# ── allowed_targets, which drives what a client renders ───────────────────────


def test_allowed_targets_agrees_with_the_table():
    """A UI built on this must never offer a button that returns 403."""
    for current, role in itertools.product(list(IncidentStatus), list(UserRole)):
        expected = {t for (f, t), roles in SPEC_EDGES.items() if f is current and role in roles}
        assert allowed_targets(current, role) == expected


def test_allowed_targets_is_empty_for_a_resolved_incident():
    for role in UserRole:
        assert allowed_targets(S.RESOLVED, role) == set()

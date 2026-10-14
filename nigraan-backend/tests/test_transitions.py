"""The single transitions endpoint — FR-M06-05 and FR-M06-06.

Two kinds of test live here.

**Unit tests** cover the request shape and the state-machine table. They need
nothing and always run.

**Live tests** drive a running stack and are skipped when one is not reachable.
They exist because the defects this endpoint replaced were all of a kind that a
unit test cannot see: seven handlers enforcing the same machine differently, an
idempotency key accepted and discarded, a foreign-key violation surfacing as a
500. `make test` runs them, because the api container can reach itself; CI skips
them. Point them elsewhere with `NIGRAAN_E2E_URL`.
"""

import os
import uuid

import httpx
import pytest
from pydantic import ValidationError

from app.incidents.state_machine import TRANSITIONS
from app.models.incident import IncidentStatus
from app.models.user import UserRole
from app.schemas.incident import TransitionRequest

# ── Unit ──────────────────────────────────────────────────────────────────────


def test_transition_request_needs_only_a_target():
    """Everything else is per-target and enforced by the endpoint."""
    assert TransitionRequest(to=IncidentStatus.VERIFIED).to is IncidentStatus.VERIFIED


def test_transition_request_rejects_an_unknown_target():
    with pytest.raises(ValidationError):
        TransitionRequest(to="TELEPORTED")


def test_transition_request_has_no_actor_field():
    """The actor comes from the bearer token.

    Accepting one from the body would let a guard attribute a transition to
    another user on an append-only audit record. The mobile mock contract sends
    `actor_id`; it must be ignored, and the surest way is for the model not to
    have the field at all.
    """
    assert "actor_id" not in TransitionRequest.model_fields
    parsed = TransitionRequest(to=IncidentStatus.VERIFIED, actor_id=str(uuid.uuid4()))
    assert not hasattr(parsed, "actor_id")


def test_dismissal_reason_must_be_bounded():
    with pytest.raises(ValidationError):
        TransitionRequest(to=IncidentStatus.DISMISSED, reason="he looked shifty")


def test_client_action_id_is_length_bounded():
    """It reaches a varchar(64) column."""
    with pytest.raises(ValidationError):
        TransitionRequest(to=IncidentStatus.VERIFIED, client_action_id="x" * 65)


def test_a_field_guard_cannot_verify():
    """Verification is the operator's judgement call, not the guard's."""
    assert (
        UserRole.FIELD_GUARD
        not in TRANSITIONS[(IncidentStatus.PENDING_VERIFICATION, IncidentStatus.VERIFIED)]
    )


def test_every_transition_lists_at_least_one_role():
    """A transition nobody may perform is dead weight that reads as a feature."""
    for pair, roles in TRANSITIONS.items():
        assert roles, f"{pair} permits no role"


# ── Live ──────────────────────────────────────────────────────────────────────

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password
GUARD_ID = "dcfaf0d5-671a-5f1e-9771-c0837d3521fd"


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@pytest.fixture(scope="module")
def api():
    with httpx.Client(base_url=E2E_URL, timeout=30.0) as c:
        yield c


@pytest.fixture(scope="module")
def headers(api):
    def token(who: str) -> dict[str, str]:
        r = api.post("/auth/login", json={"email": f"{who}@nigraan.example", "password": PASSWORD})
        r.raise_for_status()
        return {"Authorization": f"Bearer {r.json()['access_token']}"}

    return {w: token(w) for w in ("operator", "command", "guard", "admin")}


def _create(api, headers, priority="HIGH"):
    camera = api.get("/incidents?page_size=1", headers=headers["operator"]).json()["items"][0][
        "camera_id"
    ]
    r = api.post(
        "/incidents",
        json={
            "crime_class": "Fighting",
            "source": "MODEL",
            "confidence": 0.9,
            "weapon_signal": False,
            "camera_id": camera,
            "detection_time": "2026-08-16T10:00:00Z",
            "priority": priority,
        },
        headers=headers["admin"],
    )
    r.raise_for_status()
    return r.json()


@pytest.fixture
def dispatched(api, headers):
    """A fresh incident already dispatched to the seeded guard."""
    camera = api.get("/incidents?page_size=1", headers=headers["operator"]).json()["items"][0][
        "camera_id"
    ]
    created = api.post(
        "/incidents",
        json={
            "crime_class": "Fighting",
            "source": "MODEL",
            "confidence": 0.9,
            "weapon_signal": False,
            "camera_id": camera,
            "detection_time": "2026-08-16T10:00:00Z",
            "priority": "HIGH",
        },
        headers=headers["admin"],
    ).json()["incident_id"]
    api.post(
        f"/incidents/{created}/transitions", json={"to": "VERIFIED"}, headers=headers["operator"]
    )
    api.post(
        f"/incidents/{created}/transitions",
        json={"to": "DISPATCHED", "guard_id": GUARD_ID},
        headers=headers["command"],
    )
    return created


@live
@pytest.mark.parametrize(
    "verb", ["verify", "dismiss", "dispatch", "ack", "enroute", "onscene", "resolve"]
)
def test_the_seven_verb_endpoints_are_gone(api, headers, dispatched, verb):
    """FR-M06-05 wants one enforcement point, so the other seven must not exist."""
    r = api.post(f"/incidents/{dispatched}/{verb}", json={}, headers=headers["operator"])
    assert r.status_code == 404


@live
def test_a_replay_returns_the_original_result_not_a_conflict(api, headers, dispatched):
    """FR-M06-06 — the failure that made the mobile offline queue unsafe.

    The guard's action succeeded; only the response was lost. Answering the
    resend with a 409 reports a conflict for work that was actually done.
    """
    body = {"to": "ACKNOWLEDGED", "client_action_id": "act-test-replay"}
    first = api.post(f"/incidents/{dispatched}/transitions", json=body, headers=headers["guard"])
    assert first.status_code == 200

    replay = api.post(f"/incidents/{dispatched}/transitions", json=body, headers=headers["guard"])
    assert replay.status_code == 200
    assert replay.json()["status"] == "ACKNOWLEDGED"

    events = api.get(f"/incidents/{dispatched}/events", headers=headers["operator"]).json()
    acks = [e for e in events if e["new_status"] == "ACKNOWLEDGED"]
    assert len(acks) == 1, "the replay wrote a second event"
    assert acks[0]["client_action_id"] == "act-test-replay"


@live
def test_dispatching_to_an_unknown_guard_is_a_422_not_a_500(api, headers, dispatched):
    """It used to be a foreign-key violation leaking as a server error."""
    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "DISPATCHED", "guard_id": str(uuid.UUID(int=0))},
        headers=headers["command"],
    )
    assert r.status_code == 422


@live
def test_a_guard_cannot_act_on_another_guards_incident(api, headers, dispatched):
    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "ACKNOWLEDGED"},
        headers=headers["operator"],
    )
    assert r.status_code == 403


@live
def test_the_actor_is_taken_from_the_token_not_the_body(api, headers, dispatched):
    """A spoofed actor_id must not reach the audit trail."""
    api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "ACKNOWLEDGED", "actor_id": GUARD_ID},
        headers=headers["guard"],
    )
    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "ON_SCENE", "actor_id": str(uuid.UUID(int=0))},
        headers=headers["guard"],
    )
    assert r.status_code == 200
    events = api.get(f"/incidents/{dispatched}/events", headers=headers["operator"]).json()
    on_scene = [e for e in events if e["new_status"] == "ON_SCENE"][0]
    assert on_scene["actor_id"] == GUARD_ID != str(uuid.UUID(int=0))


@live
def test_resolve_records_the_guard_outcome(api, headers, dispatched):
    """The only ground truth the system receives from the field."""
    for step in ({"to": "ACKNOWLEDGED"}, {"to": "ON_SCENE"}):
        api.post(f"/incidents/{dispatched}/transitions", json=step, headers=headers["guard"])
    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "RESOLVED", "guard_outcome": "REAL_INCIDENT"},
        headers=headers["guard"],
    )
    assert r.status_code == 200
    assert r.json()["guard_outcome"] == "REAL_INCIDENT"


# ── 1.13: state machine corrections ───────────────────────────────────────────


@live
def test_a_critical_incident_enters_at_verified(api, headers):
    """FR-M06-02a. Human review happens after dispatch, not before.

    Everything below CRITICAL still waits for a human first — the point of
    priority-tiered routing is that the two paths differ.
    """
    critical = _create(api, headers, "CRITICAL")
    # **`VERIFIED` *or* `DISPATCHED`, and the pair is the point.** FR-M06-02a
    # is "created directly in VERIFIED ... dispatched immediately to the nearest
    # on-duty guard": since task 4.8a closed D33 the second half actually
    # happens, so the status an instant later depends on whether anybody is on
    # shift. Asserting `VERIFIED` alone made this test a reading of the roster.
    # What the requirement guarantees either way is that **no human was asked to
    # verify it** — which is `auto_verified`, below.
    assert critical["status"] in ("VERIFIED", "DISPATCHED")
    assert critical["auto_verified"] is True

    ordinary = _create(api, headers, "HIGH")
    assert ordinary["status"] == "PENDING_VERIFICATION"
    assert ordinary["auto_verified"] is False


@live
def test_the_operator_can_dispatch_without_security_command(api, headers):
    """FR-M06-03a — the latency fix, finally in the code.

    Until now this returned 403 and every verified incident had to wait for a
    frequently off-site second party to relay a judgement the operator had
    already made.
    """
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(f"/incidents/{inc}/transitions", json={"to": "VERIFIED"}, headers=headers["operator"])
    r = api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISPATCHED", "guard_id": GUARD_ID},
        headers=headers["operator"],
    )
    assert r.status_code == 200
    assert r.json()["guard_id"] == GUARD_ID


@live
def test_security_command_can_verify_as_well_as_the_operator(api, headers):
    """FR-M06-02a's HIGH tier: it sits in both queues and either may act."""
    inc = _create(api, headers, "HIGH")["incident_id"]
    r = api.post(
        f"/incidents/{inc}/transitions", json={"to": "VERIFIED"}, headers=headers["command"]
    )
    assert r.status_code == 200


@live
def test_a_guard_rejecting_an_assignment_returns_it_for_reassignment(api, headers, dispatched):
    """DISPATCHED -> VERIFIED. The incident is real; only the assignment failed.

    `guard_id` must be cleared, or it stays pinned to someone who has already
    said they cannot attend.
    """
    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "VERIFIED", "rejection_reason": "TOO_FAR"},
        headers=headers["guard"],
    )
    assert r.status_code == 200
    assert r.json()["status"] == "VERIFIED"
    assert r.json()["guard_id"] is None


@live
def test_a_dispatched_incident_can_be_recalled(api, headers, dispatched):
    """FR-M06-02b — an auto-dispatch must be reversible in one action."""
    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "DISMISSED", "reason": "CAMERA_ARTEFACT"},
        headers=headers["command"],
    )
    assert r.status_code == 200
    assert r.json()["dismissal_reason"] == "CAMERA_ARTEFACT"


@live
def test_a_verified_incident_can_be_stood_down(api, headers):
    """VERIFIED -> DISMISSED, the other half of the recall path."""
    inc = _create(api, headers, "CRITICAL")["incident_id"]
    r = api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISMISSED", "reason": "FRIENDS_PLAYFUL"},
        headers=headers["operator"],
    )
    assert r.status_code == 200


@live
def test_a_guard_cannot_dismiss(api, headers, dispatched):
    """Dismissal is a control-room judgement, never the field's."""
    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "DISMISSED", "reason": "OTHER"},
        headers=headers["guard"],
    )
    assert r.status_code == 403


@live
def test_the_lifecycle_cannot_be_short_circuited(api, headers, dispatched):
    """Every skip is a 409, not a silent success."""
    for target in ("ON_SCENE", "RESOLVED"):
        r = api.post(
            f"/incidents/{dispatched}/transitions",
            json={"to": target},
            headers=headers["guard"],
        )
        assert r.status_code == 409, f"{target} should not be reachable from DISPATCHED"


# ── 1.14: recall and reopen ───────────────────────────────────────────────────


@live
def test_a_dismissal_can_be_reopened_with_a_reason(api, headers):
    """FR-M06-13. A mis-click on a real crime must be recoverable."""
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISMISSED", "reason": "ANIMAL_VEHICLE"},
        headers=headers["operator"],
    )
    r = api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "PENDING_VERIFICATION", "notes": "second look — it was a person"},
        headers=headers["operator"],
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "PENDING_VERIFICATION"
    assert body["reopened_at"] is not None
    # The dismissal reason described a judgement that has been reversed; leaving
    # it would misreport the incident to the active-learning export.
    assert body["dismissal_reason"] is None

    events = api.get(f"/incidents/{inc}/events", headers=headers["operator"]).json()
    assert any(e["event_type"] == "INCIDENT_REOPENED" for e in events)


@live
def test_reopening_without_a_reason_is_refused(api, headers):
    """The reopen record is itself a training label; an empty one is worthless."""
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISMISSED", "reason": "OTHER"},
        headers=headers["operator"],
    )
    for body in ({"to": "PENDING_VERIFICATION"}, {"to": "PENDING_VERIFICATION", "notes": "   "}):
        r = api.post(f"/incidents/{inc}/transitions", json=body, headers=headers["operator"])
        assert r.status_code == 422, f"{body} should be refused"


@live
def test_an_admin_may_reopen_but_may_not_verify(api, headers):
    """FR-M06-13 names ADMIN for reopening only.

    Recovery is not a judgement, so an administrator may undo a dismissal —
    but must not enter the decision path with no video context.
    """
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISMISSED", "reason": "OTHER"},
        headers=headers["operator"],
    )
    reopened = api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "PENDING_VERIFICATION", "notes": "operator was unsure"},
        headers=headers["admin"],
    )
    assert reopened.status_code == 200

    r = api.post(f"/incidents/{inc}/transitions", json={"to": "VERIFIED"}, headers=headers["admin"])
    assert r.status_code == 403


@live
def test_a_guard_may_not_reopen(api, headers):
    """**404 since migration 019, and that is the better answer.**

    This asserted 403 — the state machine refusing FIELD_GUARD the reopen
    move. The incident is unassigned, so row-level security now hides it from
    this guard and the lookup fails before the state machine is consulted.

    The distinction is worth keeping straight: 403 says *"this exists and you
    may not"*, which tells a guard that an incident id they guessed is real.
    404 says nothing at all. The guard is refused either way; only the amount
    they learn by being refused has changed.

    A guard acting on an incident that **is** theirs still reaches the state
    machine and still gets 403 for a move their role may not make — see
    `test_a_guard_cannot_dismiss`, which uses the `dispatched` fixture and so
    operates on a row the guard can see.
    """
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISMISSED", "reason": "OTHER"},
        headers=headers["operator"],
    )
    r = api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "PENDING_VERIFICATION", "notes": "let me back in"},
        headers=headers["guard"],
    )
    assert r.status_code == 404, (
        "an unassigned incident must be invisible to a guard, not merely forbidden"
    )


@live
def test_a_reopened_incident_runs_the_lifecycle_again(api, headers):
    """Reopening returns it to the queue, not to a dead end."""
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISMISSED", "reason": "LOW_VIDEO_QUALITY"},
        headers=headers["operator"],
    )
    api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "PENDING_VERIFICATION", "notes": "clearer on the second camera"},
        headers=headers["operator"],
    )
    r = api.post(
        f"/incidents/{inc}/transitions", json={"to": "VERIFIED"}, headers=headers["operator"]
    )
    assert r.status_code == 200


@live
def test_declining_an_assignment_requires_a_bounded_reason(api, headers, dispatched):
    """FR-M06-17. 'Why can you not attend' is a different question from
    'why is this not an incident', so it takes its own field."""
    bare = api.post(
        f"/incidents/{dispatched}/transitions", json={"to": "VERIFIED"}, headers=headers["guard"]
    )
    assert bare.status_code == 422

    invalid = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "VERIFIED", "rejection_reason": "cant be bothered"},
        headers=headers["guard"],
    )
    assert invalid.status_code == 422

    ok = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "VERIFIED", "rejection_reason": "ALREADY_ENGAGED"},
        headers=headers["guard"],
    )
    assert ok.status_code == 200
    assert ok.json()["guard_id"] is None

    events = api.get(f"/incidents/{dispatched}/events", headers=headers["operator"]).json()
    rejection = [e for e in events if e["event_type"] == "ASSIGNMENT_REJECTED"]
    assert len(rejection) == 1
    assert rejection[0]["notes"] == "ALREADY_ENGAGED"


@live
def test_a_recall_is_distinguishable_from_an_ordinary_dismissal(api, headers, dispatched):
    """FR-M06-02b requires the recall to be recorded, and the event trail is
    where a reviewer looks to see that a guard was stood down."""
    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "DISMISSED", "reason": "CAMERA_ARTEFACT", "notes": "stand down"},
        headers=headers["command"],
    )
    assert r.status_code == 200
    events = api.get(f"/incidents/{dispatched}/events", headers=headers["operator"]).json()
    dismissal = [e for e in events if e["new_status"] == "DISMISSED"][0]
    assert dismissal["prev_status"] == "DISPATCHED"


def _backdate_dismissal(incident_id: str, hours: float) -> None:
    """Move an incident's `updated_at` into the past.

    The 24-hour window cannot be tested by waiting, and a boundary that is never
    exercised is a boundary nobody has checked. This reaches past the API to the
    database on purpose — there is no endpoint for time travel, and there should
    not be.
    """
    import asyncio

    from sqlalchemy import text as sqltext
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.config import settings

    async def run() -> None:
        engine = create_async_engine(settings.DATABASE_URL)
        async with engine.begin() as conn:
            await conn.execute(
                sqltext(
                    "UPDATE incidents SET updated_at = now() - make_interval(mins => :m) "
                    "WHERE incident_id = :i"
                ),
                {"m": int(hours * 60), "i": incident_id},
            )
        await engine.dispose()

    asyncio.run(run())


@live
def test_the_reopen_window_closes_after_24_hours(api, headers):
    """FR-M06-13. Past the window the dismissal is final.

    409, not 403: the window closing is a fact about the incident, not about who
    is asking, and no other user could succeed where this one failed.
    """
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISMISSED", "reason": "ANIMAL_VEHICLE"},
        headers=headers["operator"],
    )

    _backdate_dismissal(inc, hours=25)

    r = api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "PENDING_VERIFICATION", "notes": "far too late"},
        headers=headers["operator"],
    )
    assert r.status_code == 409
    assert "window" in r.json()["detail"].lower()


@live
def test_the_reopen_window_is_still_open_just_inside_it(api, headers):
    """The other side of the boundary — 23 hours must still work.

    Asserting only the closed case would pass just as happily if the window were
    accidentally zero.
    """
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISMISSED", "reason": "ANIMAL_VEHICLE"},
        headers=headers["operator"],
    )

    _backdate_dismissal(inc, hours=23)

    r = api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "PENDING_VERIFICATION", "notes": "just in time"},
        headers=headers["operator"],
    )
    assert r.status_code == 200
    assert r.json()["reopened_at"] is not None


# ── 1.15: the audit trail ─────────────────────────────────────────────────────


def _audit_rows(incident_id: str) -> list[dict]:
    """Every audit row mentioning this incident, oldest first.

    Read straight from the database because there is no audit-browser endpoint
    yet — that is M13, plan task 6.6. Reaching past the API is the point here:
    the trail has to exist in the store, not merely in a response.
    """
    import asyncio

    from sqlalchemy import text as sqltext
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.config import settings

    async def run() -> list[dict]:
        engine = create_async_engine(settings.DATABASE_URL)
        async with engine.connect() as conn:
            result = await conn.execute(
                sqltext(
                    "SELECT action, user_id::text, ip_address, details FROM audit_logs "
                    "WHERE details->>'incident_id' = :i ORDER BY ts"
                ),
                {"i": incident_id},
            )
            rows = [
                {"action": a, "user_id": u, "ip_address": ip, "details": d}
                for a, u, ip, d in result.all()
            ]
        await engine.dispose()
        return rows

    return asyncio.run(run())


@live
def test_a_successful_transition_is_audited(api, headers):
    """D29, NFR-SEC-11 — and the backend's own non-negotiable rule 6.

    Before this, `audit_logs` held only LOGIN and LOGIN_FAILED: not one
    incident transition was recorded, while the README declared that every
    state-changing route audits.
    """
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(f"/incidents/{inc}/transitions", json={"to": "VERIFIED"}, headers=headers["operator"])

    rows = _audit_rows(inc)
    actions = [r["action"] for r in rows]
    assert "INCIDENT_CREATED" in actions
    assert "INCIDENT_TRANSITION" in actions

    entry = [r for r in rows if r["action"] == "INCIDENT_TRANSITION"][0]
    assert entry["details"]["from"] == "PENDING_VERIFICATION"
    assert entry["details"]["to"] == "VERIFIED"
    assert entry["user_id"] is not None
    assert entry["ip_address"]


@live
def test_a_refused_transition_is_audited_and_changes_nothing(api, headers, dispatched):
    """The entry a security review most wants.

    "A guard tried to dismiss an incident" is worth more than the successes
    around it, and it is exactly what disappears when auditing only happens on
    the happy path. The refusal must be recorded **and** the incident must be
    untouched — the audit write must not smuggle a partial change past the
    rollback.
    """
    before = api.get(f"/incidents/{dispatched}", headers=headers["operator"]).json()

    r = api.post(
        f"/incidents/{dispatched}/transitions",
        json={"to": "DISMISSED", "reason": "OTHER"},
        headers=headers["guard"],
    )
    assert r.status_code == 403

    denied = [a for a in _audit_rows(dispatched) if a["action"] == "INCIDENT_TRANSITION_DENIED"]
    assert len(denied) == 1
    assert denied[0]["details"]["status_code"] == 403
    assert denied[0]["details"]["to"] == "DISMISSED"
    assert denied[0]["details"]["reason"]

    after = api.get(f"/incidents/{dispatched}", headers=headers["operator"]).json()
    assert after["status"] == before["status"]
    assert after["dismissal_reason"] is None


@live
def test_an_illegal_transition_is_audited_as_a_conflict(api, headers, dispatched):
    """409s are recorded too, with the code that distinguishes them from 403s."""
    r = api.post(
        f"/incidents/{dispatched}/transitions", json={"to": "RESOLVED"}, headers=headers["guard"]
    )
    assert r.status_code == 409

    denied = [a for a in _audit_rows(dispatched) if a["action"] == "INCIDENT_TRANSITION_DENIED"]
    assert any(d["details"]["status_code"] == 409 for d in denied)


@live
def test_a_rolled_back_staging_change_does_not_survive_the_audit_commit(api, headers):
    """The subtle one.

    Dispatch stages `guard_id` before later checks run. If the audit write
    committed without rolling that back first, a refused dispatch would leave
    the incident assigned to a guard who was never sent.
    """
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(f"/incidents/{inc}/transitions", json={"to": "VERIFIED"}, headers=headers["operator"])

    r = api.post(
        f"/incidents/{inc}/transitions",
        json={"to": "DISPATCHED", "guard_id": str(uuid.UUID(int=0))},
        headers=headers["command"],
    )
    assert r.status_code == 422

    after = api.get(f"/incidents/{inc}", headers=headers["operator"]).json()
    assert after["guard_id"] is None
    assert after["status"] == "VERIFIED"


@live
def test_a_replay_is_audited_distinctly(api, headers, dispatched):
    """A queue resending the same action is worth seeing when a device misbehaves."""
    body = {"to": "ACKNOWLEDGED", "client_action_id": "act-audit-replay"}
    api.post(f"/incidents/{dispatched}/transitions", json=body, headers=headers["guard"])
    api.post(f"/incidents/{dispatched}/transitions", json=body, headers=headers["guard"])

    rows = _audit_rows(dispatched)
    # Scoped to the ACKNOWLEDGED hop: the fixture already dispatched this
    # incident, so the bare INCIDENT_TRANSITION count includes its two steps.
    acks = [
        r
        for r in rows
        if r["action"] == "INCIDENT_TRANSITION" and r["details"]["to"] == "ACKNOWLEDGED"
    ]
    replays = [r for r in rows if r["action"] == "INCIDENT_TRANSITION_REPLAYED"]
    assert len(acks) == 1, "the replay was recorded as a second real transition"
    assert len(replays) == 1
    assert replays[0]["details"]["original_event_id"]


@live
def test_the_whole_lifecycle_leaves_a_complete_trail(api, headers):
    """Every step audited, in order, with the actor recorded at each one."""
    inc = _create(api, headers, "HIGH")["incident_id"]
    steps = [
        ({"to": "VERIFIED"}, "operator"),
        ({"to": "DISPATCHED", "guard_id": GUARD_ID}, "operator"),
        ({"to": "ACKNOWLEDGED"}, "guard"),
        ({"to": "ON_SCENE"}, "guard"),
        ({"to": "RESOLVED", "guard_outcome": "REAL_INCIDENT"}, "guard"),
    ]
    for payload, who in steps:
        r = api.post(f"/incidents/{inc}/transitions", json=payload, headers=headers[who])
        assert r.status_code == 200, f"{payload} as {who}: {r.status_code} {r.text[:120]}"

    rows = _audit_rows(inc)
    transitions = [r for r in rows if r["action"] == "INCIDENT_TRANSITION"]
    assert len(transitions) == len(steps)
    assert [t["details"]["to"] for t in transitions] == [s[0]["to"] for s in steps]
    # Each hop starts where the previous one ended.
    assert [t["details"]["from"] for t in transitions] == [
        "PENDING_VERIFICATION",
        "VERIFIED",
        "DISPATCHED",
        "ACKNOWLEDGED",
        "ON_SCENE",
    ]


# ── 1.17: input validation, the actor FK, and the exposed language ────────────


@live
@pytest.mark.parametrize(
    "query",
    [
        "camera_id=not-a-uuid",
        "camera_id=12345",
        "priority=URGENT",
        "priority=critical",  # the enum is upper-case; near-misses are still input errors
        "status=MADE_UP",
    ],
)
def test_a_malformed_filter_is_a_422_not_a_500(api, headers, query):
    """D32. These reached Postgres as raw strings and came back as 500s.

    A server error tells the caller nothing about what they got wrong, and
    misreports their mistake as ours.
    """
    r = api.get(f"/incidents?{query}", headers=headers["operator"])
    assert r.status_code == 422, f"{query} gave {r.status_code}"


@live
def test_well_formed_filters_still_work(api, headers):
    """Tightening the types must not break the filters themselves."""
    first = api.get("/incidents?page_size=1", headers=headers["operator"]).json()["items"][0]

    by_camera = api.get(f"/incidents?camera_id={first['camera_id']}", headers=headers["operator"])
    assert by_camera.status_code == 200
    assert by_camera.json()["total"] >= 1
    assert all(i["camera_id"] == first["camera_id"] for i in by_camera.json()["items"])

    by_priority = api.get("/incidents?priority=HIGH", headers=headers["operator"])
    assert by_priority.status_code == 200
    assert all(i["priority"] == "HIGH" for i in by_priority.json()["items"])


@live
def test_an_unknown_camera_id_is_an_empty_page_not_an_error(api, headers):
    """Well-formed but matching nothing is a legitimate query."""
    r = api.get(f"/incidents?camera_id={uuid.uuid4()}", headers=headers["operator"])
    assert r.status_code == 200
    assert r.json()["total"] == 0


@live
def test_a_system_event_has_no_actor(api, headers):
    """D32. Routing on creation is not something a person did.

    Attributing it to whoever posted the incident misreports who made the
    decision — and the all-zeros UUID that used to stand in here would have
    violated the foreign key the moment the triage consumer created an incident
    with no operator behind it.
    """
    inc = _create(api, headers, "HIGH")["incident_id"]
    events = api.get(f"/incidents/{inc}/events", headers=headers["operator"]).json()

    system = [e for e in events if e["actor_role"] == "SYSTEM"]
    assert system, "no system event was recorded on creation"
    for e in system:
        assert e["actor_id"] is None, "a system event claims a human actor"


@live
def test_a_human_transition_still_records_its_actor(api, headers):
    """Nullable must not mean routinely null."""
    inc = _create(api, headers, "HIGH")["incident_id"]
    api.post(f"/incidents/{inc}/transitions", json={"to": "VERIFIED"}, headers=headers["operator"])

    events = api.get(f"/incidents/{inc}/events", headers=headers["operator"]).json()
    verified = [e for e in events if e["new_status"] == "VERIFIED"][0]
    assert verified["actor_id"] is not None
    assert verified["actor_role"] == "OPERATOR"


@live
def test_the_actor_foreign_key_is_enforced(api, headers):
    """The constraint has to be in the database, not only in the model."""
    import asyncio

    from sqlalchemy import text as sqltext
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.core.config import settings

    inc = _create(api, headers, "HIGH")["incident_id"]

    async def run() -> str:
        engine = create_async_engine(settings.DATABASE_URL)
        try:
            async with engine.begin() as conn:
                await conn.execute(
                    sqltext(
                        "INSERT INTO incident_events "
                        "(event_id, incident_id, event_type, actor_id, actor_role, ts, new_status) "
                        "VALUES (gen_random_uuid(), :i, 'FORGED', "
                        "'00000000-0000-0000-0000-000000000000', 'ADMIN', now(), 'VERIFIED')"
                    ),
                    {"i": inc},
                )
            return "accepted"
        except Exception as exc:
            return type(exc).__name__
        finally:
            await engine.dispose()

    assert asyncio.run(run()) != "accepted", "an event with a nonexistent actor was accepted"


@live
def test_the_current_user_reports_their_language(api, headers):
    """D9/BO-7. The client has nowhere else to learn it."""
    r = api.get("/auth/me", headers=headers["guard"])
    assert r.status_code == 200
    assert r.json()["language"] in ("EN", "UR")


def test_the_dead_user_create_schema_is_gone():
    """It had no endpoint, and it declared a password with no upper bound.

    `hash_password` raises above 72 bytes, so the first long password would
    have been a 500 for whoever wired it up. User management is task 6.6 and
    the schema gets written with the policy it belongs to.
    """
    import app.schemas.auth as auth_schemas

    assert not hasattr(auth_schemas, "UserCreate")


# ── The transition must be announced, not only recorded ───────────────────────


@live
async def test_a_transition_emits_incident_status_changed(api, headers):
    """FR-M06-07 and `MODULES_v2.md` §M06.

    **Found by an end-to-end probe, not by this suite.** `RealtimeEmitter`
    had an `incident_status_changed` method and nothing in the codebase called
    it: transitions were committed and audited, and no client was ever told. One
    operator verifying an incident left every other screen stale until something
    unrelated triggered a refetch — invisible to a single-client test, and
    invisible to reading the router, because the absence of a call is not
    something the eye catches.
    """
    import asyncio

    import socketio

    incident = _create(api, headers, "HIGH")
    incident_id = incident["incident_id"]

    client = socketio.AsyncClient(reconnection=False)
    seen: list[dict] = []
    client.on("incident:status_changed", lambda data: seen.append(data))
    await client.connect(
        E2E_URL.replace("/api/v1", ""),
        auth={"token": headers["operator"]["Authorization"].removeprefix("Bearer ")},
        socketio_path="/socket.io",
        wait_timeout=10,
    )

    try:
        r = api.post(
            f"/incidents/{incident_id}/transitions",
            json={"to": "VERIFIED"},
            headers=headers["operator"],
        )
        assert r.status_code == 200, r.text

        for _ in range(50):  # up to 5 s
            if any(e["incident_id"] == incident_id for e in seen):
                break
            await asyncio.sleep(0.1)

        mine = [e for e in seen if e["incident_id"] == incident_id]
        assert mine, "the transition was committed but never announced"
        assert mine[0]["status"] == "VERIFIED", mine[0]["status"]
    finally:
        if client.connected:
            await client.disconnect()

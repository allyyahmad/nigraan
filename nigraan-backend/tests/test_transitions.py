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

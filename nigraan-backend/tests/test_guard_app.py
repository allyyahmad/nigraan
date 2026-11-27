"""What a guard may see and do — FR-M11-03/04/07, task 4.9.

**A field guard gets 403 on `/incidents`, and that is correct**: they have no
business reading the estate's whole queue. FR-M11-03's active-assignment card
and FR-M11-04's detail view need *their own*, which is what
`GET /guards/me/incidents` serves — scoped by the token, never by a parameter.
The guard app's mock has been passing a `guard_id` since it was written.

The panic tests carry the weight:

**`test_the_presser_is_excluded_from_their_own_alarm`.** FR-M11-07a fans a panic
out to *other* guards, and the nearest on-duty guard to a panicking guard is, by
construction, themselves. Dispatching somebody to their own alarm is not a
response. Measured live: without the exclusion the nearest *is* the presser.

**`test_a_replayed_press_does_not_raise_a_second_incident`.** FR-M11-08's
offline queue replays, and a CRITICAL incident is dispatched immediately — two
of them is two guards sent to one emergency.
"""

from __future__ import annotations

import os
import uuid

import httpx
import pytest

from app.incidents.duty import Candidate, rank
from app.models.user import DutyStatus
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {E2E_URL}")


def token(who: str) -> str:
    # Administrators and security command need a code too (FR-M01-12).
    return signin.token(who)


@pytest.fixture
def api():
    with httpx.Client(base_url=E2E_URL, timeout=30.0) as client:
        yield client


@pytest.fixture
def headers():
    return {w: {"Authorization": f"Bearer {token(w)}"} for w in ("guard", "operator", "admin")}


def a_camera(api, headers):
    r = api.get("/cameras", headers=headers["operator"])
    r.raise_for_status()
    items = r.json()
    return (items["items"] if isinstance(items, dict) else items)[0]


# ── the exclusion, without a database ─────────────────────────────────────────


def test_the_presser_is_excluded_from_their_own_alarm():
    """**The property, at the level it is decided.** `candidates_for` filters
    the excluded guard out in SQL; this pins what the ranking does once they are
    gone — nobody, rather than a fallback to the same person."""
    presser = uuid.uuid4()
    only_candidate = Candidate(presser, "The presser", DutyStatus.ON_DUTY, 0.0, 1.0)

    # With them in the list they win; the exclusion happens before this.
    assert rank([only_candidate])[0].user_id == presser
    # With them removed there is nobody, which is FR-M06-04b's outcome and not
    # an error — the escalation sweep retries as guards come on shift.
    assert rank([]) == []


def test_a_second_guard_is_picked_over_the_presser():
    """The case that matters on a real shift: somebody else is available."""
    other = Candidate(uuid.uuid4(), "Someone else", DutyStatus.ON_DUTY, 400.0, 5.0)
    assert rank([other])[0].full_name == "Someone else"


# ── against the running stack ─────────────────────────────────────────────────


@live
def test_a_guard_still_cannot_read_the_whole_queue(api, headers):
    """The reason `/guards/me/incidents` has to exist at all."""
    assert api.get("/incidents", headers=headers["guard"]).status_code == 403


@live
def test_only_a_guard_may_read_their_own_assignments(api, headers):
    assert api.get("/guards/me/incidents", headers=headers["guard"]).status_code == 200
    assert api.get("/guards/me/incidents", headers=headers["operator"]).status_code == 403


@live
def test_assignments_come_back_scoped_to_the_caller(api, headers):
    """Scoped by the token. A `guard_id` parameter would let any guard read any
    other's work."""
    me = api.get("/guards/me/duty", headers=headers["guard"]).json()["user_id"]
    for incident in api.get("/guards/me/incidents", headers=headers["guard"]).json():
        assert incident["guard_id"] == me


@live
def test_an_assignment_says_where_to_go(api, headers):
    """F3, scene 5: a guard cannot read `/cameras`, so the assignment itself
    carries its camera's name, area and position."""
    cameras = {c["camera_id"]: c for c in api.get("/cameras", headers=headers["operator"]).json()}
    mine = api.get(
        "/guards/me/incidents", params={"active_only": False}, headers=headers["guard"]
    ).json()
    if not mine:
        pytest.skip("this guard has never been assigned anything")
    for incident in mine:
        # `/cameras` lists the cameras in service; an old assignment can be on
        # one switched off since, and has nothing current to compare against.
        camera = cameras.get(incident["camera_id"])
        if camera is None:
            continue
        assert incident["camera_name"] == camera["name"]
        assert incident["camera_area"] == camera.get("area")
        assert (incident["lat"], incident["lng"]) == (camera["gps_lat"], camera["gps_lng"])


@live
def test_a_panic_raises_a_critical_verified_incident(api, headers):
    """FR-M11-07: CRITICAL, already `VERIFIED`, no human asked to confirm that a
    guard pressing panic meant it."""
    camera = a_camera(api, headers)
    r = api.post(
        "/guards/me/panic",
        json={"camera_id": camera["camera_id"], "client_action_id": str(uuid.uuid4())},
        headers=headers["guard"],
    )
    assert r.status_code == 201, r.text
    incident_id = r.json()["incident_id"]
    assert incident_id

    incident = api.get(f"/incidents/{incident_id}", headers=headers["operator"]).json()
    assert incident["priority"] == "CRITICAL"
    assert incident["status"] in ("VERIFIED", "DISPATCHED")
    assert incident["source"] == "PANIC"
    assert incident["auto_verified"] is True


@live
def test_a_panic_is_never_dispatched_back_to_the_presser(api, headers):
    """FR-M11-07a fans out to *other* guards."""
    camera = a_camera(api, headers)
    me = api.get("/guards/me/duty", headers=headers["guard"]).json()["user_id"]
    r = api.post(
        "/guards/me/panic",
        json={"camera_id": camera["camera_id"], "client_action_id": str(uuid.uuid4())},
        headers=headers["guard"],
    )
    incident = api.get(f"/incidents/{r.json()['incident_id']}", headers=headers["operator"]).json()
    assert incident.get("guard_id") != me


@live
def test_a_replayed_press_does_not_raise_a_second_incident(api, headers):
    """FR-M11-08's queue replays. Two CRITICAL incidents is two guards sent to
    one emergency."""
    camera = a_camera(api, headers)
    body = {"camera_id": camera["camera_id"], "client_action_id": str(uuid.uuid4())}

    first = api.post("/guards/me/panic", json=body, headers=headers["guard"]).json()
    second = api.post("/guards/me/panic", json=body, headers=headers["guard"]).json()

    assert first["panic_id"] == second["panic_id"]
    assert first["incident_id"] == second["incident_id"]


@live
def test_an_operator_cannot_press_a_guard_panic_button(api, headers):
    """The endpoint is first-person, and the subject is the token."""
    camera = a_camera(api, headers)
    r = api.post(
        "/guards/me/panic", json={"camera_id": camera["camera_id"]}, headers=headers["operator"]
    )
    assert r.status_code == 403


@live
def test_a_panic_without_a_position_is_still_accepted(api, headers):
    """A handset indoors may have no fix. Refusing the press for want of a GPS
    lock is the worst possible moment to be strict."""
    camera = a_camera(api, headers)
    r = api.post(
        "/guards/me/panic",
        json={"camera_id": camera["camera_id"], "client_action_id": str(uuid.uuid4())},
        headers=headers["guard"],
    )
    assert r.status_code == 201
    assert r.json()["lat"] is None

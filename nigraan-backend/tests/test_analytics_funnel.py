"""The gatekeeper funnel endpoint — FR-M10-03, task 3.8.

The funnel is where SC-2 and SC-3 stop being claims: "fewer than 10 % of frames
reach Tier-1" is either a measured number or a sentence in a proposal. So the
tests here are about the *shape* of the answer rather than about particular
counts, which depend on what the cameras happened to be looking at.

Two properties carry the weight:

- **The funnel narrows.** Every stage's `frames_in` equals the previous stage's
  `frames_passed`. If that ever fails, `frames_in` is being recorded per drop
  rather than per frame reaching a stage, and the whole chart is fiction while
  still looking like a funnel.
- **Live and shadow counters never mix** (FR-M10-07). A chart averaging two
  configurations describes neither.
"""

from __future__ import annotations

import os

import httpx
import pytest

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

FUNNEL = "/analytics/gatekeeper-funnel"
CASCADE = ["FRAME_SKIP", "MOTION", "PERSON", "CHAOS"]
#: The whole funnel as the API returns it: the cascade, then the learned path.
FUNNEL_STAGES = [*CASCADE, "TIER1", "TIER2"]


def token(who: str) -> str:
    # Administrators and security command need a code too (FR-M01-12).
    return signin.token(who)


@pytest.fixture
def api():
    with httpx.Client(base_url=E2E_URL, timeout=20.0) as client:
        yield client


@pytest.fixture
def headers():
    return {
        who: {"Authorization": f"Bearer {token(who)}"}
        for who in ("operator", "admin", "guard", "manager")
    }


@live
def test_the_funnel_answers(api, headers):
    r = api.get(FUNNEL, headers=headers["operator"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["window_hours"] == 24
    assert body["shadow_mode"] is False


@live
def test_stages_come_back_in_cascade_order(api, headers):
    """Out of order it is not a funnel, it is four numbers."""
    stages = [s["stage"] for s in api.get(FUNNEL, headers=headers["operator"]).json()["stages"]]
    assert stages == [s for s in FUNNEL_STAGES if s in stages]


@live
def test_the_funnel_narrows(api, headers):
    """**The property that makes the chart mean anything.** Each stage's
    `frames_in` must equal the previous stage's `frames_passed` — otherwise
    `frames_in` is counting drops rather than arrivals, and every stage would
    show its own rejects as its input while still drawing a plausible funnel.
    """
    # The cascade only: TIER1 counts motion stacks scored and TIER2 escalations
    # (`GatekeeperMetrics.record_learned`), not frames, so they cannot equal
    # CHAOS's frames passed and are not held to it.
    stages = [
        s
        for s in api.get(FUNNEL, headers=headers["operator"]).json()["stages"]
        if s["stage"] in CASCADE
    ]
    if len(stages) < 2:
        pytest.skip("the pipeline has not produced two stages of data yet")

    for earlier, later in zip(stages, stages[1:], strict=False):
        assert later["frames_in"] == earlier["frames_passed"], (
            f"{later['stage']} took in {later['frames_in']} but "
            f"{earlier['stage']} only passed {earlier['frames_passed']}"
        )


@live
def test_pass_rates_are_consistent_with_the_counts(api, headers):
    """Returned rather than left to the client to divide, so the dashboard and
    the report cannot disagree about the same number."""
    for stage in api.get(FUNNEL, headers=headers["operator"]).json()["stages"]:
        if stage["frames_in"]:
            expected = stage["frames_passed"] / stage["frames_in"]
            assert abs(stage["pass_rate"] - expected) < 1e-9


@live
def test_the_headline_ratio_matches_the_stage_counts(api, headers):
    """SC-3 is measured on `reaching_tier1_ratio`."""
    body = api.get(FUNNEL, headers=headers["operator"]).json()
    if not body["frames_in"]:
        pytest.skip("no frames recorded yet")
    assert abs(body["reaching_tier1_ratio"] - body["reaching_tier1"] / body["frames_in"]) < 1e-9
    assert 0.0 <= body["reaching_tier1_ratio"] <= 1.0


@live
def test_a_stage_with_no_data_is_absent_rather_than_zeroed(api, headers):
    """A stage showing 0 in and 0 out reads exactly like a stage that is broken.
    Absent reads as "no data", which is what it is."""
    stages = api.get(FUNNEL, headers=headers["operator"]).json()["stages"]
    assert all(s["frames_in"] > 0 for s in stages)


@live
def test_shadow_counters_are_not_in_the_live_funnel(api, headers):
    """FR-M10-07 runs a candidate alongside the live pipeline. Mixing the two
    gives a weighted average of two configurations that describes neither."""
    live_body = api.get(FUNNEL, headers=headers["operator"]).json()
    shadow_body = api.get(FUNNEL, params={"shadow_mode": True}, headers=headers["operator"]).json()
    assert shadow_body["shadow_mode"] is True
    # Nothing runs in shadow mode by default, so the live funnel must not be
    # answering for both.
    assert shadow_body["frames_in"] == 0
    assert live_body["frames_in"] >= shadow_body["frames_in"]


@live
def test_filtering_by_camera_never_exceeds_the_whole(api, headers):
    cameras = api.get("/cameras", headers=headers["operator"]).json()
    total = api.get(FUNNEL, headers=headers["operator"]).json()["frames_in"]
    one = api.get(
        FUNNEL, params={"camera_id": cameras[0]["camera_id"]}, headers=headers["operator"]
    ).json()["frames_in"]
    assert one <= total


@live
def test_an_absurd_window_is_refused_rather_than_scanned(api, headers):
    assert api.get(FUNNEL, params={"hours": 0}, headers=headers["operator"]).status_code == 422
    assert api.get(FUNNEL, params={"hours": 99999}, headers=headers["operator"]).status_code == 422


@live
def test_a_guard_cannot_read_the_funnel(api, headers):
    """Pipeline internals are an operations question. A guard's surface is the
    incident they are walking towards."""
    assert api.get(FUNNEL, headers=headers["guard"]).status_code == 403


@live
def test_the_funnel_needs_authentication(api):
    """401, not 403 — a missing credential is not a permission problem."""
    assert api.get(FUNNEL).status_code == 401

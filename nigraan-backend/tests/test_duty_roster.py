"""Who is on duty, and who is nearest — drift item **D33**, task 4.8a.

D33 sat open for three phases and its row recorded three blocked requirements.
Auditing M08 for task 4.8 found **six**, across three modules: FR-M06-02a's
CRITICAL fast path, FR-M06-04a's escalation auto-assign, FR-M08-02/03/04's guard
badges and nearest-guard pre-selection, and FR-M07-16's dispatch from the
operator surface. All of them waited on a `USER` table with no shift state and
no position.

The tests that carry the weight:

**`test_a_stale_fix_is_not_a_position`.** A guard eight hours into a shift whose
phone last pinged forty minutes ago is on duty — but ranking them "nearest" from
that fix is a guess wearing the clothes of a measurement, and it sends somebody
to the wrong gate.

**`test_a_free_guard_outranks_a_busy_one_even_when_further`.** `ON_SCENE` means
already at an incident. FR-M11-05 says such a guard must be able to *decline*,
which is not the same as being the default pick while a colleague stands idle.

**`test_haversine_is_not_transposed`.** Latitude and longitude swapped, or
degrees handed to `sin` unconverted, produce a number that looks like a distance
and orders guards wrongly — and nothing downstream can tell.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.incidents.duty import (
    DUTY_ROSTER_AVAILABLE,
    POSITION_FRESH_SECONDS,
    Candidate,
    haversine_metres,
    rank,
)
from app.models.user import DutyStatus

NOW = datetime(2026, 9, 13, 22, 0, tzinfo=timezone.utc)


def candidate(
    *,
    metres: float | None = 100.0,
    duty: DutyStatus = DutyStatus.ON_DUTY,
    name: str = "Guard",
    age: float | None = 10.0,
) -> Candidate:
    return Candidate(
        user_id=uuid.uuid4(),
        full_name=name,
        duty_status=duty,
        metres=metres,
        position_age=age,
    )


# ── the seam is closed ────────────────────────────────────────────────────────


def test_the_roster_now_exists():
    """Read by the escalation sweep so its log can tell "no roster was ever
    built" from "everyone is off shift" — which look identical from outside and
    mean very different things."""
    assert DUTY_ROSTER_AVAILABLE is True


# ── distance ──────────────────────────────────────────────────────────────────


def test_haversine_is_not_transposed():
    """One degree of latitude is ~111 km anywhere; one degree of longitude is
    ~111 km only at the equator. At Islamabad's latitude it is ~96 km, and a
    transposition would return the wrong one of those."""
    lat, lng = 33.6844, 73.0479  # Islamabad
    north = haversine_metres(lat, lng, lat + 1.0, lng)
    east = haversine_metres(lat, lng, lat, lng + 1.0)

    assert 110_000 < north < 112_000, f"a degree of latitude is ~111 km, got {north:.0f} m"
    assert 92_000 < east < 94_000, f"a degree of longitude at 33.7° is ~93 km, got {east:.0f} m"
    assert north > east, "transposed arguments would make these equal or reversed"


def test_the_same_point_is_zero_metres_away():
    assert haversine_metres(33.6844, 73.0479, 33.6844, 73.0479) == pytest.approx(0.0, abs=1e-6)


def test_estate_scale_distances_are_sane():
    """The scale this actually runs at: a gate and a car park a couple of
    hundred metres apart, not continents."""
    metres = haversine_metres(33.6844, 73.0479, 33.6862, 73.0479)
    assert 195 < metres < 205, f"~0.0018° of latitude is ~200 m, got {metres:.0f} m"


# ── ranking ───────────────────────────────────────────────────────────────────


def test_the_nearest_located_guard_wins():
    far, near = candidate(metres=500.0, name="Far"), candidate(metres=40.0, name="Near")
    assert rank([far, near])[0].full_name == "Near"


def test_a_located_guard_outranks_an_unlocated_one():
    """**An unknown position cannot be compared.** Putting it first would make
    the ordering depend on who happened to have signal, and a guard 30 m away
    would lose to one whose phone has not reported since the shift began."""
    lost = candidate(metres=None, name="Unlocated", age=None)
    found = candidate(metres=800.0, name="Located")
    assert rank([lost, found])[0].full_name == "Located"


def test_a_free_guard_outranks_a_busy_one_even_when_further():
    """`ON_SCENE` is a guard already at an incident. FR-M11-05 says they must be
    able to decline another — which is not the same as being the default choice
    while a colleague is free."""
    busy = candidate(metres=20.0, duty=DutyStatus.ON_SCENE, name="Busy")
    free = candidate(metres=900.0, duty=DutyStatus.ON_DUTY, name="Free")
    assert rank([busy, free])[0].full_name == "Free"


def test_a_busy_guard_is_still_offered_when_nobody_is_free():
    """Returning nobody while somebody is on shift would flag the incident
    unassignable in front of an operator who can see a guard on the map."""
    busy = candidate(duty=DutyStatus.ON_SCENE, name="Busy")
    assert rank([busy])[0].full_name == "Busy"


def test_ranking_is_deterministic_between_equals():
    """Two guards at the same distance must not swap places between requests —
    an operator watching the pre-selection flicker learns not to trust it."""
    shared = uuid.uuid4()
    a = Candidate(shared, "A", DutyStatus.ON_DUTY, 100.0, 5.0)
    b = Candidate(uuid.uuid4(), "B", DutyStatus.ON_DUTY, 100.0, 5.0)
    assert [c.user_id for c in rank([a, b])] == [c.user_id for c in rank([b, a])]


def test_an_empty_roster_ranks_to_nothing():
    assert rank([]) == []


# ── freshness ─────────────────────────────────────────────────────────────────


def test_a_stale_fix_is_not_a_position():
    """**The one to read.** A guard on shift whose last ping is older than the
    window is still assignable — they are at work — but the distance computed
    from that fix is fiction, so they rank as unlocated."""
    assert POSITION_FRESH_SECONDS == 180
    stale = candidate(metres=None, age=POSITION_FRESH_SECONDS + 1, name="Stale")
    fresh = candidate(metres=600.0, age=5.0, name="Fresh")

    ordered = rank([stale, fresh])

    assert ordered[0].full_name == "Fresh"
    assert not stale.located, "an old fix must not present as a location"


def test_a_fix_inside_the_window_counts():
    assert candidate(metres=12.0, age=POSITION_FRESH_SECONDS - 1).located


def test_the_freshness_window_tolerates_a_few_missed_pings():
    """FR-M08-02 pings every 30 s. The window has to survive a phone in a pocket
    behind a wall without trusting a fix from the start of the shift."""
    assert POSITION_FRESH_SECONDS >= 30 * 3
    assert POSITION_FRESH_SECONDS < 30 * 60


def test_the_stale_cutoff_moves_with_now():
    from app.incidents.duty import stale_after

    assert stale_after(NOW) == NOW - timedelta(seconds=POSITION_FRESH_SECONDS)

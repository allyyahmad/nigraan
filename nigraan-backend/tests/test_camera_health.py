"""Camera loss as a security event — FR-M02-04/04a/04b, task 4.4a.

Closes drift item **D37**: `StreamReader` had measured HEALTHY / DEGRADED /
OFFLINE since 3.4a and nothing acted on it, so the state lived in a Redis key
with a 35-second TTL and an estate could go blind with no trace.

Two things carry the weight here.

**The priority rule, because the code got it wrong in the quietest way.** A
camera going dark fell through to the confidence ladder, and `confidence = 0.0`
— correct, no model ran — put it at LOW, which routes to **no rooms at all**.
FR-M02-04a says MEDIUM, or HIGH when the camera covers a currently-active zone,
and "a red tile that nobody is looking at, at 03:00, is not a response".

**The overlap arithmetic, because the wrong version reports full coverage.** A
gap that began before the window and is still open covers it entirely; a query
matching only gaps *inside* the window returns nothing and answers "we could
see". That is the answer that gets somebody hurt.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.cameras.coverage import overlap_seconds
from app.incidents.priority import assign_priority, base_priority, rooms_for
from app.models.camera import CameraStatus
from app.models.coverage import GapCause
from app.models.incident import CrimeClass, IncidentPriority, IncidentSource
from app.pipeline.events import DetectionEvent
from app.pipeline.health import _GAP_CAUSE

NOW = datetime(2026, 9, 11, 3, 0, tzinfo=timezone.utc)


def offline_event(**over) -> DetectionEvent:
    return DetectionEvent(
        camera_id=uuid.uuid4(),
        source=IncidentSource.SYSTEM,
        crime_class=CrimeClass.CAMERA_OFFLINE,
        confidence=0.0,
        detection_time=NOW,
        **over,
    )


# -- FR-M02-04a: the priority of a camera going dark -------------------------


def test_a_camera_going_dark_is_medium_by_default():
    """SRS FR-M02-04a states the value; this pins it."""
    assert base_priority(offline_event()) is IncidentPriority.MEDIUM


def test_it_is_high_when_the_camera_covers_a_currently_active_zone():
    """**Currently** active, not merely configured. A perimeter camera failing
    during its night window is a different fact from the same camera failing at
    noon."""
    assert base_priority(offline_event(), zone_active=True) is IncidentPriority.HIGH


def test_it_never_lands_at_low():
    """**The defect this test exists for.** Before the rule was added, a camera
    loss fell through to the confidence ladder — and `confidence = 0.0`, which
    is correct because no model ran, put it at LOW."""
    for active in (False, True):
        assert assign_priority(offline_event(), zone_active=active) is not IncidentPriority.LOW


def test_it_always_reaches_somebody():
    """LOW routes to zero rooms (FR-M06-02a's "silent log, no surface"), and an
    incident nobody is told about is not a security event."""
    assert rooms_for(base_priority(offline_event())) != ()
    assert rooms_for(base_priority(offline_event(), zone_active=True)) != ()


def test_the_active_zone_case_reaches_security_command():
    """FR-M02-04a: "notify Security Command through the standard fan-out"."""
    rooms = rooms_for(base_priority(offline_event(), zone_active=True))
    assert "role:SECURITY_COMMAND" in rooms


def test_zero_confidence_still_means_zero_for_everything_else():
    """The rule is scoped to `CAMERA_OFFLINE`. A model detection that scored 0.0
    is a weak prediction and must stay LOW — widening the exception would route
    every failed detection to an operator."""
    weak = DetectionEvent(
        camera_id=uuid.uuid4(),
        source=IncidentSource.MODEL,
        crime_class=CrimeClass.FIGHTING,
        confidence=0.0,
        detection_time=NOW,
    )
    assert base_priority(weak) is IncidentPriority.LOW


def test_a_weapon_signal_still_bumps_it():
    """The bump is applied after the base, so the new branch must not bypass it
    (BDR-007: raises one level, never fires alone)."""
    assert assign_priority(offline_event(weapon_signal=True)) is IncidentPriority.HIGH, (
        "MEDIUM + one level is HIGH"
    )


# -- The gap cause mapping ---------------------------------------------------


def test_both_unhealthy_states_open_a_gap():
    """FR-M02-04b asks "were we blind here?", and a camera at 60 % frame rate
    makes the footage thin even though it is still watching."""
    assert _GAP_CAUSE[CameraStatus.OFFLINE] is GapCause.OFFLINE
    assert _GAP_CAUSE[CameraStatus.DEGRADED] is GapCause.DEGRADED


def test_healthy_is_not_a_gap_cause():
    """A gap opened for a healthy camera would make every restart look like a
    coverage loss."""
    assert CameraStatus.HEALTHY not in _GAP_CAUSE


# -- FR-M02-04b: the overlap arithmetic --------------------------------------

WINDOW_START = datetime(2026, 9, 11, 2, 0, tzinfo=timezone.utc)
WINDOW_END = datetime(2026, 9, 11, 3, 0, tzinfo=timezone.utc)


def test_a_gap_entirely_inside_the_window():
    seconds = overlap_seconds(
        WINDOW_START + timedelta(minutes=10),
        WINDOW_START + timedelta(minutes=20),
        WINDOW_START,
        WINDOW_END,
    )
    assert seconds == 600


def test_a_gap_that_began_before_the_window_is_clipped_to_it():
    """**The mistake that answers "we could see".** A containment query returns
    nothing for this gap; overlap returns the part that matters."""
    seconds = overlap_seconds(
        WINDOW_START - timedelta(hours=5),
        WINDOW_START + timedelta(minutes=15),
        WINDOW_START,
        WINDOW_END,
    )
    assert seconds == 900


def test_a_gap_that_ends_after_the_window_is_clipped_too():
    seconds = overlap_seconds(
        WINDOW_END - timedelta(minutes=10),
        WINDOW_END + timedelta(hours=3),
        WINDOW_START,
        WINDOW_END,
    )
    assert seconds == 600


def test_a_gap_spanning_the_whole_window_covers_all_of_it():
    seconds = overlap_seconds(
        WINDOW_START - timedelta(days=1),
        WINDOW_END + timedelta(days=1),
        WINDOW_START,
        WINDOW_END,
    )
    assert seconds == 3600


def test_an_open_gap_is_clamped_to_now_not_to_infinity():
    """`gap_end IS NULL` means still blind — up to *now*, not forever.

    **The window has to extend into the future for this to mean anything.** The
    first version of this test used a window ending in the past, where the
    clamp to `now` and a clamp to `datetime.max` both collapse to the window's
    own end: it passed whether the code was right or wrong. Measured against a
    window that has not finished yet, an unbounded open gap claims coverage of
    time that has not happened.
    """
    now = datetime.now(timezone.utc)
    started = now - timedelta(minutes=10)
    window_end = now + timedelta(hours=1)

    seconds = overlap_seconds(started, None, started, window_end)

    assert seconds == pytest.approx(600, abs=5), "an open gap should reach `now`"
    assert seconds < 3600, "and not the end of a window that has not arrived"


def test_a_gap_entirely_before_the_window_contributes_nothing():
    seconds = overlap_seconds(
        WINDOW_START - timedelta(hours=3),
        WINDOW_START - timedelta(hours=2),
        WINDOW_START,
        WINDOW_END,
    )
    assert seconds == 0.0


def test_a_gap_touching_the_boundary_contributes_nothing():
    """Half-open `[start, end)`: a gap ending exactly when the window opens did
    not overlap it."""
    assert (
        overlap_seconds(WINDOW_START - timedelta(hours=1), WINDOW_START, WINDOW_START, WINDOW_END)
        == 0.0
    )

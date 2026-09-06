"""Zone payload validation.

These are the guards that keep a malformed zone out of the database. They earn
tests because the failure they prevent is silent: Intrusion is a deterministic
predicate, not a model output (BDR-003), so a zone with bad geometry or bad
hours produces a steady stream of false alerts with no confidence score to
filter them by. That is risk M03-R6, and this is where it is cheapest to catch.
"""

import pytest
from pydantic import ValidationError

from app.models.incident import IncidentPriority
from app.schemas.zone import ZoneCreate, ZoneSchedule, ZoneUpdate

TRIANGLE = [(0.1, 0.1), (0.9, 0.1), (0.5, 0.9)]


# ── ZoneSchedule ──────────────────────────────────────────────────────────────


def test_accepts_an_overnight_window():
    """22:00-06:00 must be expressible as one window, not two.

    The overnight shift is the most likely thing anyone configures, so
    end_time < start_time is deliberately legal.
    """
    s = ZoneSchedule(days=[1, 2, 3], start_time="22:00", end_time="06:00")
    assert s.wraps_midnight is True


def test_daytime_window_does_not_wrap():
    s = ZoneSchedule(days=[0], start_time="08:00", end_time="17:00")
    assert s.wraps_midnight is False


def test_days_are_sorted_on_the_way_in():
    """So two schedules meaning the same thing compare equal."""
    assert ZoneSchedule(days=[3, 1, 2], start_time="01:00", end_time="02:00").days == [1, 2, 3]


@pytest.mark.parametrize("bad", ["9:00", "24:00", "12:60", "0900", "12:00:00", ""])
def test_rejects_malformed_times(bad):
    with pytest.raises(ValidationError):
        ZoneSchedule(days=[1], start_time=bad, end_time="10:00")


def test_rejects_day_out_of_range():
    with pytest.raises(ValidationError):
        ZoneSchedule(days=[7], start_time="01:00", end_time="02:00")


def test_rejects_repeated_days():
    with pytest.raises(ValidationError):
        ZoneSchedule(days=[1, 1], start_time="01:00", end_time="02:00")


def test_rejects_a_window_covering_no_days():
    with pytest.raises(ValidationError):
        ZoneSchedule(days=[], start_time="01:00", end_time="02:00")


# ── Polygon ───────────────────────────────────────────────────────────────────


def test_accepts_a_triangle():
    assert ZoneCreate(name="Main gate", polygon=TRIANGLE).polygon == TRIANGLE


def test_rejects_fewer_than_three_vertices():
    """Two points enclose no area, so they cannot contain a ground point."""
    with pytest.raises(ValidationError):
        ZoneCreate(name="Main gate", polygon=TRIANGLE[:2])


@pytest.mark.parametrize("bad_vertex", [(1.5, 0.1), (-0.1, 0.1), (0.1, 1.5), (0.1, -0.1)])
def test_rejects_coordinates_outside_the_frame(bad_vertex):
    """Normalised means 0.0-1.0. Outside that is a region with no pixels."""
    with pytest.raises(ValidationError):
        ZoneCreate(name="Main gate", polygon=[bad_vertex, (0.9, 0.1), (0.5, 0.9)])


def test_rejects_duplicate_consecutive_vertices():
    """A zero-length edge gives Shapely a degenerate ring."""
    with pytest.raises(ValidationError):
        ZoneCreate(name="Main gate", polygon=[(0.1, 0.1), (0.1, 0.1), (0.9, 0.1), (0.5, 0.9)])


def test_rejects_an_explicitly_closed_ring():
    """The ring closes implicitly; repeating the first vertex is a dead edge."""
    with pytest.raises(ValidationError):
        ZoneCreate(name="Main gate", polygon=[*TRIANGLE, TRIANGLE[0]])


# ── Defaults and updates ──────────────────────────────────────────────────────


def test_a_new_zone_has_no_active_windows():
    """Empty means never active, not always active.

    A zone is inert until someone says when it applies — the safe direction to
    fail, since the opposite would alert on every person from the moment of
    creation.
    """
    z = ZoneCreate(name="Main gate", polygon=TRIANGLE)
    assert z.active_schedule == []
    assert z.default_priority is IncidentPriority.MEDIUM
    assert z.is_guard_zone is False


def test_update_may_omit_the_polygon():
    assert ZoneUpdate(name="Renamed").polygon is None


def test_update_still_validates_a_polygon_it_is_given():
    """The optional field must not become an unvalidated one."""
    with pytest.raises(ValidationError):
        ZoneUpdate(polygon=[(2.0, 0.1), (0.9, 0.1), (0.5, 0.9)])

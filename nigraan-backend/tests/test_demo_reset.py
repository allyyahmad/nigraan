"""The demo reset's history (`app/demo_reset.py`): believable, and the same every run.

Only the planner is tested here; it is pure. The reset itself truncates the
whole estate, which no test should do to a shared database.
"""

from __future__ import annotations

from datetime import timedelta

from app.demo_reset import CAMERAS, MISSED, NOW, PKT, ROSTER, SCENARIOS, missed_at, plan_history
from app.models.incident import IncidentPriority, IncidentSource, IncidentStatus
from app.models.user import UserRole


def test_the_history_is_the_same_every_run():
    first, second = plan_history(), plan_history()
    assert [(p.key, p.detected, p.status) for p in first] == [
        (p.key, p.detected, p.status) for p in second
    ]


def test_ninety_days_of_closed_incidents_and_nothing_open():
    plans = plan_history()
    assert 300 < len(plans) < 600
    assert {p.status for p in plans} == {IncidentStatus.RESOLVED, IncidentStatus.DISMISSED}
    assert min(p.detected for p in plans) > NOW - timedelta(days=91)
    # Nothing in the last hour, so the live queue starts empty.
    assert max(p.detected for p in plans) < NOW - timedelta(hours=1)


def test_every_trail_is_a_chain_of_statuses_in_time_order():
    for plan in plan_history():
        status = "DETECTED"
        offsets = [e[5] for e in plan.events]
        assert offsets == sorted(offsets), plan.key
        for kind, prev, new, _role, _actor, _ in plan.events:
            assert prev == status, (plan.key, kind)
            status = new
        assert status == plan.status.value, plan.key


def test_people_and_outcomes_match_the_status():
    for plan in plan_history():
        if plan.status is IncidentStatus.RESOLVED:
            assert plan.guard and plan.outcome, plan.key
            assert plan.dismissal is None
        else:
            assert plan.dismissal is not None and plan.guard is None, plan.key
        for kind, _prev, _new, role, actor, _ in plan.events:
            if role == "SYSTEM":
                assert actor is None, (plan.key, kind)
            if role == "FIELD_GUARD":
                assert actor == plan.guard, (plan.key, kind)


def test_criticals_are_verified_and_dispatched_by_the_system():
    criticals = [p for p in plan_history() if p.priority is IncidentPriority.CRITICAL]
    assert len(criticals) == 5
    for plan in criticals:
        assert plan.auto_verified
        assert [e[0] for e in plan.events[:2]] == ["AUTO_VERIFIED", "AUTO_DISPATCHED"]
        if plan.source is IncidentSource.PANIC:
            assert plan.panic_by and plan.guard != plan.panic_by


def test_zone_intrusions_fall_inside_their_schedules():
    windows = {s.zone: s.hours for s in SCENARIOS if s.zone}
    for plan in plan_history():
        if plan.zone:
            start, end = windows[plan.zone]
            hour = plan.detected.astimezone(PKT).hour
            assert hour >= start or hour < end, (plan.key, hour)


def test_missed_reports_are_past_by_operators_on_the_estates_cameras():
    """FR-M10-09's positives: the export will not run without one, and the AI
    review shows them. Each is inside the history, by an operator, on a camera
    the reset keeps, and reported after it happened."""
    assert MISSED, "an estate with no reported miss cannot be exported"
    operators = {key for key, _, _, role, *_ in ROSTER if role is UserRole.OPERATOR}
    cameras = {key for key, *_ in CAMERAS}
    for days_ago, hour, minute, camera, _klass, reporter, later in MISSED:
        at = missed_at(days_ago, hour, minute)
        assert NOW - timedelta(days=90) < at < NOW
        assert at.astimezone(PKT).hour == hour
        assert reporter in operators and camera in cameras and later > 0


# ── The recorded demo's estate (`--real`) ────────────────────────────────────

import pytest  # noqa: E402

from app.demo_reset import REAL_FOLD, REAL_FOOTAGE, _estate, fold, real_cameras  # noqa: E402

TWO = {
    "DEMO_CAMERA_1_URL": "rtsp://10.0.0.5:8080/h264_ulaw.sdp",
    "DEMO_CAMERA_2_URL": "rtsp://10.0.0.6:8080/h264_ulaw.sdp",
    "DEMO_CAMERA_2_NAME": "Park gate",
}


def test_the_real_cameras_come_from_the_environment_with_names_by_default():
    gate, park = real_cameras(TWO)
    assert (gate.key, gate.name, gate.url) == ("cam-01", "Main gate", TWO["DEMO_CAMERA_1_URL"])
    assert (park.key, park.name) == ("cam-05", "Park gate")


def test_the_first_camera_is_required_and_only_rtsp_is_accepted():
    with pytest.raises(SystemExit, match="DEMO_CAMERA_1_URL"):
        real_cameras({})
    with pytest.raises(SystemExit, match="rtsp://"):
        real_cameras({"DEMO_CAMERA_1_URL": "http://10.0.0.5:8080/video"})


def test_every_history_camera_folds_onto_the_recorded_estate():
    two = real_cameras(TWO)
    assert {fold(key, two) for key, *_ in CAMERAS} == {"cam-01", "cam-05", REAL_FOOTAGE[0]}
    # With one real camera, the park's history goes to the gate instead.
    one = real_cameras({"DEMO_CAMERA_1_URL": TWO["DEMO_CAMERA_1_URL"]})
    assert {fold(key, one) for key, *_ in CAMERAS} == {"cam-01", REAL_FOOTAGE[0]}
    assert set(REAL_FOLD) == {key for key, *_ in CAMERAS}


def test_the_footage_camera_starts_switched_off_and_the_real_ones_live():
    rows = {row[0]: row for row in _estate(real_cameras(TWO))}
    assert set(rows) == {"cam-01", "cam-05", REAL_FOOTAGE[0]}
    assert rows["cam-01"][5] == TWO["DEMO_CAMERA_1_URL"] and rows["cam-01"][6] is True
    assert rows[REAL_FOOTAGE[0]][1] == "Recorded footage" and rows[REAL_FOOTAGE[0]][6] is False


def test_the_simulator_estate_is_unchanged_without_real_cameras():
    rows = _estate(None)
    assert [row[0] for row in rows] == [key for key, *_ in CAMERAS]
    assert all(row[6] for row in rows), "the six simulator cameras are all live"

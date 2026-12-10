"""The Reports tab: a day, a camera, one incident, from fixed queries and fixed sentences."""

from __future__ import annotations

import os
from datetime import date, datetime, timezone

import httpx
import pytest

from app.assistant.reports import day_window, duration, incident_name
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


def headers(who: str) -> dict:
    return {"Authorization": f"Bearer {signin.token(who)}"}


# ── words ─────────────────────────────────────────────────────────────────────


def test_durations_read_as_a_person_would_say_them():
    assert duration(None) == "None yet"
    assert duration(42.4) == "42 s"
    assert duration(250) == "4 min 10 s"
    assert duration(3900) == "1 h 05 min"


def test_a_guards_panic_is_named_a_panic_button():
    assert incident_name("UNCLASSIFIED", "PANIC") == "Panic button"
    assert incident_name("UNCLASSIFIED", "MODEL") == "Unclassified anomaly"
    assert incident_name("CAMERA_OFFLINE", "SYSTEM") == "Camera offline"
    assert incident_name("Robbery", "MODEL") == "Robbery"


def test_a_day_is_midnight_to_midnight_on_the_estates_clock():
    start, end = day_window(date(2026, 12, 10))
    # Pakistan is UTC+5: the estate's midnight is 19:00 UTC the evening before.
    assert start == datetime(2026, 12, 9, 19, 0, tzinfo=timezone.utc)
    assert (end - start).total_seconds() == 24 * 3600


# ── the routes ────────────────────────────────────────────────────────────────


def _camera() -> dict:
    body = httpx.get(f"{E2E_URL}/cameras", headers=headers("operator"), timeout=20).json()
    items = body["items"] if isinstance(body, dict) else body
    if not items:
        pytest.skip("no cameras")
    return items[0]


@live
def test_a_day_report_has_its_summary_figures_and_tables():
    r = httpx.get(
        f"{E2E_URL}/assistant/reports/day",
        params={"day": date.today().isoformat()},
        headers=headers("operator"),
        timeout=60,
    )
    assert r.status_code == 200, r.text
    report = r.json()
    assert report["kind"] == "day" and report["title"].startswith("Day report: ")
    assert report["summary"]
    assert [f["label"] for f in report["figures"]][0] == "Incidents raised"
    assert {"By type and priority", "Hour by hour", "By camera", "Guards"} <= {
        s["title"] for s in report["sections"]
    }


@live
def test_a_quiet_day_says_so_rather_than_showing_zeros():
    r = httpx.get(
        f"{E2E_URL}/assistant/reports/day",
        params={"day": "2020-01-01"},
        headers=headers("operator"),
        timeout=60,
    )
    assert r.status_code == 200, r.text
    assert r.json()["summary"] == "No incidents were raised on Wednesday 1 January 2020."


@live
def test_a_camera_report_names_the_camera_and_refuses_a_backwards_span():
    camera = _camera()
    ok = httpx.get(
        f"{E2E_URL}/assistant/reports/camera",
        params={"camera_id": camera["camera_id"], "start": "2026-12-01", "end": "2026-12-07"},
        headers=headers("operator"),
        timeout=60,
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["title"] == f"Camera report: {camera['name']}"

    backwards = httpx.get(
        f"{E2E_URL}/assistant/reports/camera",
        params={"camera_id": camera["camera_id"], "start": "2026-12-07", "end": "2026-12-01"},
        headers=headers("operator"),
        timeout=60,
    )
    assert backwards.status_code == 422
    assert backwards.json()["detail"] == "The last day comes before the first."

    too_long = httpx.get(
        f"{E2E_URL}/assistant/reports/camera",
        params={"camera_id": camera["camera_id"], "start": "2026-10-01", "end": "2026-12-07"},
        headers=headers("operator"),
        timeout=60,
    )
    assert too_long.status_code == 422


@live
def test_an_incident_report_carries_the_narration_and_every_step():
    body = httpx.get(
        f"{E2E_URL}/incidents", params={"page_size": 1}, headers=headers("operator"), timeout=20
    ).json()
    if not body["items"]:
        pytest.skip("no incidents")
    incident = body["items"][0]
    r = httpx.get(
        f"{E2E_URL}/assistant/reports/incident/{incident['incident_id']}",
        headers=headers("operator"),
        timeout=60,
    )
    assert r.status_code == 200, r.text
    report = r.json()
    assert report["incident_id"] == incident["incident_id"]
    assert incident["incident_id"] in report["summary"], "the narration cites the incident"
    assert report["sections"][0]["title"] == "What happened, step by step"


@live
@pytest.mark.parametrize(("who", "expected"), [("manager", 200), ("guard", 403)])
def test_reports_are_for_the_control_room_and_management_not_guards(who: str, expected: int):
    r = httpx.get(
        f"{E2E_URL}/assistant/reports/day",
        params={"day": date.today().isoformat()},
        headers=headers(who),
        timeout=60,
    )
    assert r.status_code == expected

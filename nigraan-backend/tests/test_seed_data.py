"""The seed data must be valid before it reaches the database.

These are cheap table checks, and they exist because the first version of the
seed produced five accounts that **could not log in**: the addresses were at
`@nigraan.local`, and `email-validator` rejects `.local` as an RFC 6762
special-use name. `make demo` reported success, the rows were written, and the
failure only appeared at the login screen.

Nothing here touches a database.
"""

import pytest
from email_validator import EmailNotValidError, validate_email
from pydantic import ValidationError

from app.models.incident import IncidentPriority, IncidentStatus
from app.schemas.zone import ZoneCreate, ZoneSchedule
from app.seed import CAMERAS, INCIDENTS, TRAIL, USERS, ZONES


@pytest.mark.parametrize("email", [u[1] for u in USERS])
def test_every_seeded_email_is_actually_valid(email):
    """`.local`, `.test` and `.invalid` are all refused. `.example` is not."""
    try:
        validate_email(email, check_deliverability=False)
    except EmailNotValidError as exc:
        pytest.fail(f"{email} would be rejected at login: {exc}")


def test_seeded_emails_are_unique():
    emails = [u[1] for u in USERS]
    assert len(set(emails)) == len(emails)


def test_one_account_per_role():
    """Every role-gated route needs an account, or it cannot be demonstrated."""
    roles = [u[3] for u in USERS]
    assert len(set(roles)) == len(roles) == 5


def test_every_incident_status_is_represented():
    """A queue, its filters and its empty states need more than one shape of row."""
    seeded = {row[6] for row in INCIDENTS}
    missing = set(IncidentStatus) - seeded
    assert not missing, f"no seeded incident has status: {sorted(s.value for s in missing)}"


def test_every_status_has_a_trail_defined():
    """Otherwise seeding raises KeyError partway through."""
    for row in INCIDENTS:
        assert row[6] in TRAIL


def test_incidents_reference_real_cameras_and_zones():
    """A typo here becomes a foreign-key violation mid-seed."""
    cameras = {c[0] for c in CAMERAS}
    zones = {z[0] for z in ZONES}
    for row in INCIDENTS:
        assert row[1] in cameras, f"incident {row[0]} references unknown camera {row[1]}"
        if row[2] is not None:
            assert row[2] in zones, f"incident {row[0]} references unknown zone {row[2]}"


def test_zones_reference_real_cameras():
    """**The direction that is load-bearing, since migration 018 (D36).**

    This file used to assert the opposite — that every `cameras.zone_id` named
    a real zone — and that column is gone. It was the estate-area label, and
    naming it after the zone table made two different relationships look like
    one; a polygon is stored in normalised coordinates of *one* camera's frame,
    so `zones.camera_id` is the link that carries meaning.

    Kept rather than deleted, because the invariant is real: a zone bound to no
    camera, or to a camera that does not exist, is a polygon nothing can
    evaluate — and FR-M02-04a reads exactly this link to decide whether a
    camera going dark is MEDIUM or HIGH.
    """
    cameras = {c[0] for c in CAMERAS}
    for zone in ZONES:
        assert zone[2] in cameras, f"zone {zone[0]} is drawn in unknown camera {zone[2]}"


def test_every_camera_carries_an_area_label():
    """`cameras.area` replaced `cameras.zone_id` and is free text.

    Free text is easy to leave empty, and an empty one is what the old column
    held for the three cameras with no zone polygon — which is the confusion
    the rename exists to end. A camera is always *somewhere*, whether or not
    anything is restricted there.
    """
    for cam in CAMERAS:
        assert isinstance(cam[4], str) and cam[4].strip(), (
            f"camera {cam[0]} has no area label; every camera watches somewhere"
        )


def test_an_area_is_shared_by_more_than_one_camera():
    """The cardinality the single `zone_id` had backwards.

    Two cameras on one stretch of wall share an **area**; they cannot share a
    **polygon**, because it is normalised to one frame. The seed has to
    exercise the sharing, or the schema merely permits something nothing does.

    **Nothing is asserted about zones per camera.** A camera may legitimately
    hold several polygons with different windows — the gate post armed around
    the clock, a park zone waking at 23:00 — and FR-M02-04a has to consider all
    of them, which is what `cameras.zone_id` could not express. That case is
    arranged and checked in `test_camera_zone_binding.py`; pinning the seed to
    one polygon per frame here would assert the *absence* of the thing D36's
    fix exists to handle.
    """
    areas = [c[4] for c in CAMERAS]
    assert len(areas) != len(set(areas)), "no two seeded cameras share an area"


def test_seeded_zone_geometry_and_hours_pass_their_own_validators():
    """The seed must satisfy the same rules the API enforces.

    Otherwise the demo contains a zone the zone editor would refuse to save.
    """
    for key, name, _camera, polygon, (start, end), priority, is_guard in ZONES:
        try:
            ZoneCreate(
                name=name,
                polygon=[tuple(p) for p in polygon],
                active_schedule=[
                    ZoneSchedule(days=[0, 1, 2, 3, 4, 5, 6], start_time=start, end_time=end)
                ],
                default_priority=priority,
                is_guard_zone=is_guard,
            )
        except ValidationError as exc:
            pytest.fail(f"seeded zone {key!r} is invalid: {exc}")


def test_incident_keys_are_unique():
    """Keys derive the deterministic UUIDs; a duplicate silently overwrites."""
    keys = [row[0] for row in INCIDENTS]
    assert len(set(keys)) == len(keys)


def test_no_seeded_critical_sits_in_pending_verification():
    """FR-M06-02a routes CRITICAL straight to VERIFIED.

    A seeded CRITICAL in PENDING_VERIFICATION is a state the running system
    cannot produce, so the demo would be showing something impossible. This
    caught exactly that when the routing rule landed.
    """
    impossible = [
        row[0]
        for row in INCIDENTS
        if row[5] is IncidentPriority.CRITICAL and row[6] is IncidentStatus.PENDING_VERIFICATION
    ]
    assert not impossible, f"CRITICAL incidents stuck before verification: {impossible}"


def test_seeded_weapon_signals_never_stand_alone_at_critical():
    """BDR-007: a weapon raises priority by one level and never reaches
    CRITICAL without a corroborating detection."""
    for row in INCIDENTS:
        if row[8].get("weapon_signal") and row[5] is IncidentPriority.CRITICAL:
            assert row[8].get("confidence", 0) >= 0.9, (
                f"incident {row[0]} is CRITICAL on a weapon signal with weak corroboration"
            )

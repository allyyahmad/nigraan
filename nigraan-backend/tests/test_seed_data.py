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

from app.models.incident import IncidentStatus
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


def test_cameras_reference_real_zones():
    zones = {z[0] for z in ZONES}
    for cam in CAMERAS:
        if cam[4] is not None:
            assert cam[4] in zones, f"camera {cam[0]} references unknown zone {cam[4]}"


def test_seeded_zone_geometry_and_hours_pass_their_own_validators():
    """The seed must satisfy the same rules the API enforces.

    Otherwise the demo contains a zone the zone editor would refuse to save.
    """
    for key, name, polygon, (start, end), priority, is_guard in ZONES:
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

"""Seed data for the standing demo. Plan task 1.7.

    python -m app.seed              # seed if empty, otherwise do nothing
    python -m app.seed --reset      # wipe seeded data and reseed
    python -m app.seed --empty      # wipe, and leave only the administrator (B16)

**Idempotent on purpose.** `make demo` runs this every time, and a demo that
breaks the second time it is run is worse than no demo. Re-running without
`--reset` is a no-op that exits 0.

**IDs are deterministic.** Every row's primary key is a UUIDv5 over a fixed
namespace and a stable key, so incident `05` is the same UUID after every
reseed. That is what lets a demo script name a specific incident, and lets the
frontend's fixtures line up with real rows.

The twelve incidents cover **all eight statuses** and all four `IncidentSource`
values, because a queue, its filters and its empty states cannot be
demonstrated — or reviewed — against one shape of row. The awkward ones are
deliberate: they are the cases a UI gets wrong.

The data tables below are wrapped in `# fmt: off`. They are tabular by nature
and the formatter expands each row to seven lines, which costs more in
readability than the consistency is worth.

Credentials are development-only and printed on seed. They must never exist in
a real deployment.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, text

from app.auth.service import hash_password
from app.core.crypto import encrypt_url
from app.db.session import SessionLocal
from app.models.camera import Camera, CameraStatus
from app.models.coverage import CoverageGap, GapCause
from app.models.incident import (
    CrimeClass,
    DismissalReason,
    GuardOutcome,
    Incident,
    IncidentEvent,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
)
from app.models.user import Language, User, UserRole
from app.models.zone import Zone

# Fixed namespace, so seeded ids are stable across reseeds.
NS = uuid.UUID("6f9619ff-8b86-d011-b42d-00c04fc964ff")

DEV_PASSWORD = "nigraan-dev-1234"  # noqa: S105 — development seed, printed on completion

# FR-M01-12: administrators and security command give an authenticator code at
# sign-in. The two development accounts share this **published** secret, so a
# developer adds it to an authenticator app once and the browser and API tests
# compute the same codes (`tests/signin.py`, `nigraan-frontend/e2e/fixtures.ts`).
# Like the password above it is never valid anywhere real; an account made on
# the accounts screen sets up its own at its first sign-in.
DEV_TOTP_SECRET = "NIGRAANDEVSEEDTOTPKEY234567ABCDE"  # noqa: S105 — published on purpose
#: The accounts enrolled with it.
DEV_TOTP_ACCOUNTS = ("admin", "command")

NOW = datetime.now(timezone.utc)

ALL_DAYS = [0, 1, 2, 3, 4, 5, 6]


def sid(kind: str, key: str) -> uuid.UUID:
    return uuid.uuid5(NS, f"{kind}:{key}")


def ago(**kw) -> datetime:
    return NOW - timedelta(**kw)


# fmt: off

# ── Zones ─────────────────────────────────────────────────────────────────────
# Polygons are normalised to the camera frame, not to the earth.
#
# The perimeter window wraps midnight in a single entry — which is exactly why
# `end_time < start_time` is legal rather than a validation error. The gate post
# is a guard zone: it suppresses weapon signals for whoever is inside it during
# a registered shift (FR-M03-10), so a guard's own sidearm does not escalate
# every alert on their patrol route.

# A zone's polygon is in **normalised coordinates of one camera's frame**, so
# each names the camera it was drawn on. Two cameras pointing at the same stretch
# of wall see different parts of it; one polygon cannot be right in both frames.
#
# That is why the estate-area label two cameras legitimately share is a
# different thing, and since migration **018** it is a different column with a
# different name: `cameras.area`, free text and no foreign key. **D36 is
# closed**, so the zones below are inserted with their camera already set and
# the second pass this seed used to need is gone.
ZONES = [
    # key                name                            camera    polygon                                                         schedule             priority                   guard
    ("perimeter-north",  "North wall perimeter",       "cam-03", [[.05, .55], [.95, .50], [.95, .95], [.05, .95]],               ("22:00", "06:00"),  IncidentPriority.HIGH,     False),
    ("main-gate-post",   "Main gate guard post",       "cam-01", [[.30, .40], [.70, .40], [.70, .85], [.30, .85]],               ("00:00", "23:59"),  IncidentPriority.LOW,      True),
    ("park-after-hours", "Children's park after hours","cam-05", [[.20, .30], [.80, .35], [.75, .90], [.15, .85]],               ("23:00", "05:00"),  IncidentPriority.MEDIUM,   False),
]

# ── Cameras ───────────────────────────────────────────────────────────────────
# Islamabad sector coordinates. Two are unhealthy on purpose — the camera-health
# surface and the coverage-gap record both need something to show.

# Where the RTSP simulator is reachable from inside the compose network.
# Overridable so a developer running the backend on the host can point the seed
# at the published port instead.
RTSP_HOST = os.environ.get("RTSP_HOST", "rtsp:8554")

# `area` is what the society calls the part of the estate a camera watches, and
# **every camera has one** — including the three with no zone polygon drawn in
# their frame. That is the difference the old `zone_id` could not express: a
# camera can be somewhere without anything being restricted there.
CAMERAS = [
    # key       name                   lat       lng       area                        status                    substream
    ("cam-01", "Main gate entry",    33.6844,  73.0479,  "Main gate",                CameraStatus.HEALTHY,     False),
    # The exit across the gate from the entry, ~60 m off: at ~20 m their
    # pins overlapped on the command map and neither could be tapped surely.
    ("cam-02", "Main gate exit",     33.6847,  73.0485,  "Main gate",                CameraStatus.HEALTHY,     False),
    ("cam-03", "North wall west",    33.6851,  73.0470,  "North wall perimeter",   CameraStatus.HEALTHY,     True),
    ("cam-04", "North wall east",    33.6852,  73.0492,  "North wall perimeter",   CameraStatus.HEALTHY,     True),
    ("cam-05", "Children's park",      33.6838,  73.0486,  "Children's park",          CameraStatus.HEALTHY,     False),
    ("cam-06", "Community hall",       33.6833,  73.0475,  "Community hall",           CameraStatus.HEALTHY,     False),
    ("cam-07", "Street 4 junction",    33.6829,  73.0468,  "Street 4",                 CameraStatus.DEGRADED,    True),
    ("cam-08", "Rear service lane",    33.6856,  73.0463,  "Rear service lane",        CameraStatus.OFFLINE,     False),
]

# ── Users ─────────────────────────────────────────────────────────────────────
# One per role, so every role-gated route can be exercised without inventing an
# account mid-demo. All EN: Urdu is deferred until the guard app is localised.
#
# `.example`, not `.local`. RFC 6762 reserves `.local` for mDNS and
# `email-validator` rejects it outright — the first version of this seed
# produced five accounts that could not log in. `.test` and `.invalid` are
# refused for the same reason. `.example` is reserved by RFC 2606 for exactly
# this, passes validation, and can never collide with a domain somebody owns.

#
# Badge numbers are the database's (FR-M13-02a, migration 021): staff numbers
# in the order the accounts are created, so the administrator, who sets up the
# estate, is NG-0001. `--reset` restarts the count with the accounts.

USERS = [
    # key         email                       full name        role
    ("admin",     "admin@nigraan.example",      "Sana Malik",    UserRole.ADMIN),
    ("operator",  "operator@nigraan.example",   "Ayesha Khan",   UserRole.OPERATOR),
    ("command",   "command@nigraan.example",    "Bilal Ahmed",   UserRole.SECURITY_COMMAND),
    ("guard",     "guard@nigraan.example",      "Imran Shah",    UserRole.FIELD_GUARD),
    ("manager",   "manager@nigraan.example",    "Tariq Javed",   UserRole.SOCIETY_MANAGER),
]

# ── Incidents ─────────────────────────────────────────────────────────────────
# Notes on the deliberately awkward rows:
#
#   04  Weapon signal — raises priority by one level (MEDIUM to HIGH here),
#       never raises an alert alone, and never reaches CRITICAL unaided
#       (BDR-007). It stays HIGH for a second reason: FR-M06-02a routes every
#       CRITICAL straight to VERIFIED, so a CRITICAL sitting in
#       PENDING_VERIFICATION is a state the system cannot produce.
#   05  CRITICAL fast path — created already VERIFIED, human review after
#       rather than before. The UI must offer Recall while auto_verified
#       (FR-M06-02a/02b).
#   07  A panic press says "help", not what is happening, so UNCLASSIFIED is
#       the honest class and CRITICAL the honest priority.
#   09  A zone rule and the classifier both fired for one occurrence and were
#       deduplicated into one row carrying both (FR-M03-18) — one event in the
#       world should be one row on the operator's screen.
#   10  Replayed from a consumer backlog after a partition; must not be
#       presented as live (FR-M06-14).
#   12  Camera loss is a security event, not a maintenance ticket
#       (FR-M02-04a), and nobody was on duty to send — recorded rather than
#       retried silently (FR-M06-04b).

INCIDENTS = [
    # key  camera    zone                 class                       source                     priority                   status                                 h ago  extras
    ("01", "cam-03", "perimeter-north",   CrimeClass.INTRUSION,       IncidentSource.ZONE_RULE,  IncidentPriority.HIGH,     IncidentStatus.DETECTED,               0.2,   {}),
    ("02", "cam-05", "park-after-hours",  CrimeClass.INTRUSION,       IncidentSource.ZONE_RULE,  IncidentPriority.MEDIUM,   IncidentStatus.DETECTED,               0.4,   {}),
    ("03", "cam-06", None,                CrimeClass.FIGHTING,        IncidentSource.MODEL,      IncidentPriority.HIGH,     IncidentStatus.PENDING_VERIFICATION,   0.6,   {"confidence": 0.81}),
    ("04", "cam-01", None,                CrimeClass.ROBBERY,         IncidentSource.MODEL,      IncidentPriority.HIGH,     IncidentStatus.PENDING_VERIFICATION,   0.8,   {"confidence": 0.88, "weapon_signal": True}),
    ("05", "cam-04", "perimeter-north",   CrimeClass.SHOOTING,        IncidentSource.MODEL,      IncidentPriority.CRITICAL, IncidentStatus.VERIFIED,               1.2,   {"confidence": 0.93, "weapon_signal": True, "auto_verified": True}),
    ("06", "cam-07", None,                CrimeClass.ASSAULT,         IncidentSource.MODEL,      IncidentPriority.HIGH,     IncidentStatus.DISPATCHED,             1.6,   {"confidence": 0.76}),
    ("07", "cam-02", None,                CrimeClass.UNCLASSIFIED,    IncidentSource.PANIC,      IncidentPriority.CRITICAL, IncidentStatus.ACKNOWLEDGED,           2.1,   {}),
    ("08", "cam-03", "perimeter-north",   CrimeClass.INTRUSION,       IncidentSource.ZONE_RULE,  IncidentPriority.HIGH,     IncidentStatus.ON_SCENE,               2.6,   {}),
    ("09", "cam-04", "perimeter-north",   CrimeClass.FIGHTING,        IncidentSource.MODEL,      IncidentPriority.HIGH,     IncidentStatus.RESOLVED,               5.0,   {"confidence": 0.84, "contributing_sources": ["MODEL", "ZONE_RULE"], "guard_outcome": GuardOutcome.REAL_INCIDENT}),
    ("10", "cam-06", None,                CrimeClass.UNCLASSIFIED,    IncidentSource.MODEL,      IncidentPriority.LOW,      IncidentStatus.RESOLVED,               8.0,   {"confidence": 0.55, "is_stale": True, "guard_outcome": GuardOutcome.NOTHING_FOUND}),
    ("11", "cam-05", "park-after-hours",  CrimeClass.INTRUSION,       IncidentSource.ZONE_RULE,  IncidentPriority.MEDIUM,   IncidentStatus.DISMISSED,              11.0,  {"dismissal_reason": DismissalReason.ANIMAL_VEHICLE}),
    ("12", "cam-08", None,                CrimeClass.CAMERA_OFFLINE,  IncidentSource.SYSTEM,     IncidentPriority.MEDIUM,   IncidentStatus.DISMISSED,              14.0,  {"unassignable": True, "dismissal_reason": DismissalReason.CAMERA_ARTEFACT}),
]

# fmt: on


# Which lifecycle events precede each status, so every trail is coherent rather
# than a status with no history behind it.
TRAIL: dict[IncidentStatus, list[str]] = {
    IncidentStatus.DETECTED: [],
    IncidentStatus.PENDING_VERIFICATION: ["QUEUED"],
    IncidentStatus.VERIFIED: ["QUEUED", "VERIFIED"],
    IncidentStatus.DISPATCHED: ["QUEUED", "VERIFIED", "DISPATCHED"],
    IncidentStatus.ACKNOWLEDGED: ["QUEUED", "VERIFIED", "DISPATCHED", "ACKNOWLEDGED"],
    IncidentStatus.ON_SCENE: ["QUEUED", "VERIFIED", "DISPATCHED", "ACKNOWLEDGED", "ON_SCENE"],
    IncidentStatus.RESOLVED: [
        "QUEUED",
        "VERIFIED",
        "DISPATCHED",
        "ACKNOWLEDGED",
        "ON_SCENE",
        "RESOLVED",
    ],
    IncidentStatus.DISMISSED: ["QUEUED", "DISMISSED"],
}

# Statuses at which a guard is attached to the incident.
GUARD_ASSIGNED = {
    IncidentStatus.DISPATCHED,
    IncidentStatus.ACKNOWLEDGED,
    IncidentStatus.ON_SCENE,
    IncidentStatus.RESOLVED,
}


async def _is_seeded(session) -> bool:
    return bool(await session.scalar(select(func.count()).select_from(User)))


async def _wipe(session) -> None:
    """Remove everything this script creates, children before parents."""
    for model in (CoverageGap, IncidentEvent, Incident, Camera, Zone, User):
        await session.execute(delete(model))
    # With every account gone, staff numbers start again at NG-0001.
    await session.execute(text("ALTER SEQUENCE staff_number_seq RESTART"))
    await session.commit()


async def seed(reset: bool = False) -> None:
    async with SessionLocal() as session:
        if await _is_seeded(session):
            if not reset:
                print("Database already contains data — nothing to do.")
                print("Use `python -m app.seed --reset` to wipe and reseed.")
                return
            print("Wiping existing data ...")
            await _wipe(session)

        # **Cameras first, zones second — and that is the whole of D36's fix.**
        # Until migration 018 the two tables pointed at each other, so neither
        # could be written first with both columns populated and the zones went
        # in bare to be bound by a second pass. `cameras.area` replaced the
        # back-pointer with a label, leaving one edge and one order.
        for key, name, lat, lng, area, status, substream in CAMERAS:
            session.add(
                Camera(
                    camera_id=sid("camera", key),
                    name=name,
                    # Points at the RTSP simulator (task 2.6), so a seeded
                    # camera is a camera something can actually read — `ffplay
                    # rtsp://localhost:8554/cam-01` works from the host.
                    #
                    # `cam-08` is seeded OFFLINE and the simulator serves no
                    # path for it, so its URL resolves to nothing. That is what
                    # an offline camera *is*: a configured address that does not
                    # answer, rather than a database flag with no fact behind it.
                    #
                    # Real Fernet ciphertext (FR-M02-05). The simulator needs
                    # no credentials, but seeding the encrypted form is what
                    # makes the decrypt path the one the demo actually runs —
                    # a plaintext placeholder would leave it untested until an
                    # estate with real cameras hit it first.
                    rtsp_url_encrypted=encrypt_url(f"rtsp://{RTSP_HOST}/{key}"),
                    gps_lat=lat,
                    gps_lng=lng,
                    area=area,
                    status=status,
                    prefer_substream=substream,
                    last_heartbeat=None if status is CameraStatus.OFFLINE else ago(seconds=20),
                )
            )

        # Flush between dependent groups rather than relying on SQLAlchemy to
        # order the batched INSERTs: rows are built from precomputed UUIDs
        # instead of relationships, so the unit of work has no object graph to
        # sort by and would happily write zones before their cameras exist.
        await session.flush()

        for key, name, zone_camera, polygon, (start, end), priority, is_guard in ZONES:
            session.add(
                Zone(
                    zone_id=sid("zone", key),
                    name=name,
                    # The camera whose frame this polygon was drawn in — set
                    # here now, rather than patched in afterwards.
                    camera_id=sid("camera", zone_camera),
                    polygon=polygon,
                    active_schedule=[{"days": ALL_DAYS, "start_time": start, "end_time": end}],
                    default_priority=priority,
                    is_guard_zone=is_guard,
                )
            )

        await session.flush()

        # One bcrypt hash reused across the five accounts. At cost 12 each hash
        # is ~0.3 s, and hashing the same password five times proves nothing.
        pw = hash_password(DEV_PASSWORD)
        # One at a time, so each takes the next staff number in this order.
        for key, email, full_name, role in USERS:
            enrolled = key in DEV_TOTP_ACCOUNTS
            session.add(
                User(
                    user_id=sid("user", key),
                    email=email,
                    password_hash=pw,
                    role=role,
                    full_name=full_name,
                    language=Language.EN,
                    totp_secret_encrypted=encrypt_url(DEV_TOTP_SECRET) if enrolled else None,
                    totp_enabled_at=datetime.now(timezone.utc) if enrolled else None,
                )
            )
            await session.flush()

        operator_id = sid("user", "operator")
        guard_id = sid("user", "guard")

        for key, cam_key, zone_key, klass, source, priority, status, hours, extra in INCIDENTS:
            detected = ago(hours=hours)
            session.add(
                Incident(
                    incident_id=sid("incident", key),
                    crime_class=klass,
                    source=source,
                    # 1.0 for anything that is not a model prediction: a zone
                    # rule, a panic press and a camera-loss event are facts, not
                    # guesses, and a fractional confidence on them would be a
                    # lie the UI would render.
                    confidence=extra.get("confidence", 1.0),
                    weapon_signal=extra.get("weapon_signal", False),
                    camera_id=sid("camera", cam_key),
                    zone_id=sid("zone", zone_key) if zone_key else None,
                    detection_time=detected,
                    # Onset precedes detection by several seconds. Evidence
                    # anchors here, not to when the row was written
                    # (FR-M03-05a).
                    event_onset_time=detected - timedelta(seconds=6),
                    priority=priority,
                    status=status,
                    contributing_sources=extra.get("contributing_sources"),
                    auto_verified=extra.get("auto_verified", False),
                    is_stale=extra.get("is_stale", False),
                    unassignable=extra.get("unassignable", False),
                    guard_outcome=extra.get("guard_outcome"),
                    dismissal_reason=extra.get("dismissal_reason"),
                    operator_id=None if status is IncidentStatus.DETECTED else operator_id,
                    guard_id=guard_id if status in GUARD_ASSIGNED else None,
                    correlation_id=f"seed-{key}",
                )
            )

            prev = IncidentStatus.DETECTED.value
            for step, event_type in enumerate(TRAIL[status], start=1):
                new_status = "PENDING_VERIFICATION" if event_type == "QUEUED" else event_type
                actor_is_guard = event_type in ("ACKNOWLEDGED", "ON_SCENE")
                session.add(
                    IncidentEvent(
                        event_id=sid("event", f"{key}-{step}"),
                        incident_id=sid("incident", key),
                        event_type=event_type,
                        actor_id=guard_id if actor_is_guard else operator_id,
                        actor_role=(
                            UserRole.FIELD_GUARD.value
                            if actor_is_guard
                            else UserRole.OPERATOR.value
                        ),
                        ts=detected + timedelta(seconds=30 * step),
                        prev_status=prev,
                        new_status=new_status,
                        correlation_id=f"seed-{key}",
                    )
                )
                prev = new_status

        await session.flush()

        # One closed gap, one still open. "Were we blind here?" needs both
        # shapes to be answerable (FR-M02-04b).
        session.add(
            CoverageGap(
                gap_id=sid("gap", "01"),
                camera_id=sid("camera", "cam-07"),
                gap_start=ago(hours=6),
                gap_end=ago(hours=5, minutes=12),
                cause=GapCause.DEGRADED,
            )
        )
        session.add(
            CoverageGap(
                gap_id=sid("gap", "02"),
                camera_id=sid("camera", "cam-08"),
                gap_start=ago(hours=14),
                gap_end=None,
                cause=GapCause.OFFLINE,
            )
        )

        await session.commit()

    print(
        f"Seeded {len(USERS)} users · {len(CAMERAS)} cameras · "
        f"{len(ZONES)} zones · {len(INCIDENTS)} incidents · 2 coverage gaps"
    )
    print()
    print("  Development accounts — never valid in a real deployment:")
    for _, email, _, role in USERS:
        print(f"    {email:28} {role.value}")
    print(f"    password: {DEV_PASSWORD}")
    print(f"    authenticator secret ({', '.join(DEV_TOTP_ACCOUNTS)}): {DEV_TOTP_SECRET}")


async def seed_empty() -> None:
    """An estate with nothing configured but its administrator (B16, F2's exit).

    The demo begins where a real installation does: one administrator, no
    cameras, zones, incidents or other accounts, and no authenticator, so the
    first sign-in sets one up (FR-M01-12). Wipes whatever is there first, as
    `--reset` does; the full seed stays for tests and quick resets.
    """
    async with SessionLocal() as session:
        if await _is_seeded(session):
            print("Wiping existing data ...")
            await _wipe(session)
        key, email, full_name, role = next(u for u in USERS if u[0] == "admin")
        session.add(
            User(
                user_id=sid("user", key),
                email=email,
                password_hash=hash_password(DEV_PASSWORD),
                role=role,
                full_name=full_name,
                language=Language.EN,
            )
        )
        await session.commit()
    print("Empty estate: one administrator and nothing else.")
    print(f"  {email}  password: {DEV_PASSWORD}")
    print("  The first sign-in sets up the authenticator.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed Nigraan demo data.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="wipe first — destroys all incidents, cameras, zones and users",
    )
    parser.add_argument(
        "--empty",
        action="store_true",
        help="wipe, and leave only the administrator — the start of the F2 demo (B16)",
    )
    args = parser.parse_args()
    asyncio.run(seed_empty() if args.empty else seed(reset=args.reset))


if __name__ == "__main__":
    main()

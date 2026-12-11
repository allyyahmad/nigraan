"""Put the estate back to a clean, believable state for a demo.

    python -m app.demo_reset --yes        # or: make demo-reset
    python -m app.demo_reset --yes --real # or: make demo-reset-real
    python -m app.demo_reset --cameras    # or: make demo-cameras

**`--real`: the recorded demo's estate.** Two real cameras (phones running an
RTSP app, or real CCTV) instead of the simulator's six looping clips, plus one
**Recorded footage** camera, switched off, that plays the simulator's staged
clip when switched on for the chapter that shows crimes being detected. The
same ninety days of history, moved onto these three cameras, so analytics and
reports have content; the zones go on the switched-off camera, so a schedule
cannot fire on a real camera at night. The addresses come from `.env.demo`:
`DEMO_CAMERA_1_URL` (and its `_NAME`), `DEMO_CAMERA_2_URL` (optional). Without
the simulator's six, the pipeline watches two streams, not six.

**`--cameras`** only rewrites the real cameras' addresses from those settings,
for when a phone's address changed; the running pipeline restarts that camera.

**What it leaves.** The six cameras the RTSP simulator serves, under their seed
names; the three zones; a roster of eight people (the five development
accounts, a second operator and two more guards, all with the development
password); two guards on duty near the main gate; and **ninety days of closed
incidents** with coherent trails, so the review screens have something to say:
where and when, response times, dismissals, guard outcomes.

**What it removes.** Every incident and everything hanging off one (events,
evidence records, notifications, panic presses, Re-ID sightings), the audit
log, coverage gaps, assistant questions, missed-event reports, every account
outside the roster, and every camera outside the six. In Redis: sessions (so
everyone signs in again), the Re-ID gallery, queued notifications and the
three streams with their consumer groups, which the consumers recreate when
they start. Restart them afterwards; `make demo-reset` does.

**What it keeps.** The AI settings and the gatekeeper's stage timings of the
six cameras (real measurements, which the model-health view reads). Evidence
files in MinIO are left where they are: nothing points at them any more, and
deleting tens of thousands of objects would take minutes for no visible gain.

**No open incidents.** The queue starts empty and the live pipeline fills it.
An open incident seeded here would meet the running timers (escalation,
dispatch timeout) and turn into noise before the demo reached it.

Connects as the database owner (`OWNER_DATABASE_URL`): the application role
cannot remove audit rows (NFR-SEC-11), which is the point of that role. The
reset writes one `DEMO_RESET` audit row, so the trail starts by saying it was
reset. Development and demo machines only.
"""

from __future__ import annotations

import argparse
import asyncio
import math
import os
import random
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import redis.asyncio as aioredis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth.service import hash_password
from app.core.config import settings
from app.core.crypto import encrypt_url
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
from app.models.metrics import MissedDetection
from app.models.panic import PanicAlert, PanicSource
from app.models.user import AuditLog, DutyStatus, Language, User, UserRole
from app.models.zone import Zone
from app.seed import ALL_DAYS, DEV_PASSWORD, DEV_TOTP_SECRET, RTSP_HOST, ZONES, sid

DAYS = 90
NOW = datetime.now(timezone.utc)
PKT = timezone(timedelta(hours=5))

# Six cameras, each on its own simulator path (rtsp/mediamtx.yml), so no two
# tiles show the same clip: the park reads `cam-06`, because the `cam-05` clip
# is the same kind of traffic scene as the main gate's. Six keeps the
# pipeline's load where it was.
# The recorded demo's estate (`--real`): two real cameras on the gate's and
# the park's map positions, and the switched-off camera that replays footage.
# Every history camera folds onto one of these three.
REAL_FOOTAGE = ("cam-04", "Recorded footage", "North wall perimeter", "cam-04")
REAL_FOLD = {
    "cam-01": "cam-01",
    "cam-02": "cam-01",
    "cam-03": "cam-04",
    "cam-04": "cam-04",
    "cam-05": "cam-05",
    "cam-07": "cam-05",
}


@dataclass(frozen=True)
class RealCamera:
    key: str
    name: str
    url: str
    area: str


def real_cameras(env: dict[str, str]) -> list[RealCamera]:
    """The real cameras from the environment: the first is required, the second optional."""
    first = env.get("DEMO_CAMERA_1_URL", "").strip()
    if not first:
        sys.exit("Set DEMO_CAMERA_1_URL in .env.demo (the first camera's rtsp:// address).")
    cameras = [
        RealCamera(
            "cam-01", env.get("DEMO_CAMERA_1_NAME", "").strip() or "Main gate", first, "Main gate"
        )
    ]
    second = env.get("DEMO_CAMERA_2_URL", "").strip()
    if second:
        cameras.append(
            RealCamera(
                "cam-05",
                env.get("DEMO_CAMERA_2_NAME", "").strip() or "Children's park",
                second,
                "Children's park",
            )
        )
    for camera in cameras:
        if not camera.url.lower().startswith(("rtsp://", "rtsps://")):
            sys.exit(f"{camera.name}: the address must start rtsp:// or rtsps://.")
    return cameras


def fold(key: str, real: list[RealCamera]) -> str:
    """Which camera of the recorded estate a history camera's incidents belong to."""
    target = REAL_FOLD[key]
    if target == "cam-05" and len(real) < 2:
        return "cam-01"
    return target


# fmt: off
CAMERAS = [
    # key       name                 lat       lng       area                     stream
    ("cam-01", "Main gate entry",    33.6844,  73.0479,  "Main gate",             "cam-01"),
    # Across the gate from the entry, ~60 m off, so their map pins do not overlap.
    ("cam-02", "Main gate exit",     33.6847,  73.0485,  "Main gate",             "cam-02"),
    ("cam-03", "North wall west",    33.6851,  73.0470,  "North wall perimeter",  "cam-03"),
    ("cam-04", "North wall east",    33.6852,  73.0492,  "North wall perimeter",  "cam-04"),
    ("cam-05", "Children's park",    33.6838,  73.0486,  "Children's park",       "cam-06"),
    ("cam-07", "Street 4 junction",  33.6829,  73.0468,  "Street 4",              "cam-07"),
]

# key          email                         full name       role                       TOTP   duty                     position
ROSTER = [
    ("admin",     "admin@nigraan.example",     "Sana Malik",    UserRole.ADMIN,            True,  None,                    None),
    ("operator",  "operator@nigraan.example",  "Ayesha Khan",   UserRole.OPERATOR,         False, None,                    None),
    ("command",   "command@nigraan.example",   "Bilal Ahmed",   UserRole.SECURITY_COMMAND, True,  None,                    None),
    ("guard",     "guard@nigraan.example",     "Imran Shah",    UserRole.FIELD_GUARD,      False, DutyStatus.ON_DUTY,      (33.68360, 73.04760)),
    ("manager",   "manager@nigraan.example",   "Tariq Javed",   UserRole.SOCIETY_MANAGER,  False, None,                    None),
    ("operator2", "operator2@nigraan.example", "Hina Farooq",   UserRole.OPERATOR,         False, None,                    None),
    ("guard2",    "guard2@nigraan.example",    "Usman Tariq",   UserRole.FIELD_GUARD,      False, DutyStatus.ON_DUTY,      (33.68575, 73.04830)),
    ("guard3",    "guard3@nigraan.example",    "Hira Baig",     UserRole.FIELD_GUARD,      False, DutyStatus.OFF_DUTY,     None),
]
# fmt: on

GUARDS = ("guard", "guard2", "guard3")

# What the system did not raise and an operator reported (FR-M10-09's
# positives): (days ago, hour and minute in PKT, camera, class, reporter, and
# how many minutes later it was reported).
# Few by design; a reported miss costs an operator the effort of noticing it.
# fmt: off
MISSED = [
    (84, 23, 12, "cam-07", CrimeClass.ROBBERY,  "operator",  6),
    (46, 19, 41, "cam-05", CrimeClass.ASSAULT,  "operator2", 3),
    (9,  21,  5, "cam-02", CrimeClass.FIGHTING, "operator",  4),
]
# fmt: on


def missed_at(days_ago: int, hour: int, minute: int) -> datetime:
    """A missed event's moment: that many days back, at that time in PKT."""
    day = NOW.astimezone(PKT) - timedelta(days=days_ago)
    return day.replace(hour=hour, minute=minute, second=0, microsecond=0)


# What the estate's cameras raise, and how often. `hours` limits a zone rule to
# its schedule (ZONES in app.seed): an intrusion outside it cannot happen.
# `dismiss` is the share an operator dismisses, and `why` the reasons it picks.


@dataclass(frozen=True)
class Scenario:
    camera: str
    zone: str | None
    klass: CrimeClass
    source: IncidentSource
    priority: IncidentPriority
    weight: int
    dismiss: float
    why: tuple[DismissalReason, ...]
    hours: tuple[int, int] | None = None  # local start, end; wraps midnight


# fmt: off
SCENARIOS = [
    Scenario("cam-03", "perimeter-north", CrimeClass.INTRUSION, IncidentSource.ZONE_RULE,
             IncidentPriority.HIGH, 14, 0.25, (DismissalReason.ANIMAL_VEHICLE,), (22, 6)),
    Scenario("cam-05", "park-after-hours", CrimeClass.INTRUSION, IncidentSource.ZONE_RULE,
             IncidentPriority.MEDIUM, 9, 0.40,
             (DismissalReason.ANIMAL_VEHICLE, DismissalReason.FRIENDS_PLAYFUL), (23, 5)),
    Scenario("cam-04", None, CrimeClass.FIGHTING, IncidentSource.MODEL, IncidentPriority.HIGH,
             6, 0.30, (DismissalReason.FRIENDS_PLAYFUL,)),
    Scenario("cam-05", None, CrimeClass.FIGHTING, IncidentSource.MODEL, IncidentPriority.MEDIUM,
             4, 0.45, (DismissalReason.FRIENDS_PLAYFUL,)),
    Scenario("cam-01", None, CrimeClass.ROBBERY, IncidentSource.MODEL, IncidentPriority.HIGH,
             4, 0.15, (DismissalReason.LOW_VIDEO_QUALITY,)),
    Scenario("cam-01", None, CrimeClass.ASSAULT, IncidentSource.MODEL, IncidentPriority.HIGH,
             3, 0.20, (DismissalReason.FRIENDS_PLAYFUL,)),
    Scenario("cam-02", None, CrimeClass.FIGHTING, IncidentSource.MODEL, IncidentPriority.HIGH,
             3, 0.30, (DismissalReason.FRIENDS_PLAYFUL,)),
    Scenario("cam-07", None, CrimeClass.ROBBERY, IncidentSource.MODEL, IncidentPriority.HIGH,
             6, 0.15, (DismissalReason.LOW_VIDEO_QUALITY,)),
    Scenario("cam-07", None, CrimeClass.FIGHTING, IncidentSource.MODEL, IncidentPriority.MEDIUM,
             4, 0.30, (DismissalReason.FRIENDS_PLAYFUL,)),
    Scenario("cam-02", None, CrimeClass.UNCLASSIFIED, IncidentSource.MODEL, IncidentPriority.MEDIUM,
             3, 0.55, (DismissalReason.LOW_VIDEO_QUALITY, DismissalReason.CAMERA_ARTEFACT)),
    Scenario("cam-07", None, CrimeClass.UNCLASSIFIED, IncidentSource.MODEL, IncidentPriority.LOW,
             2, 0.60, (DismissalReason.LOW_VIDEO_QUALITY, DismissalReason.CAMERA_ARTEFACT)),
]
# fmt: on

# Local hour weights: quiet mornings, a busy late evening, the small hours busiest.
HOUR_WEIGHT = [7, 6, 5, 6, 4, 2, 1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 2, 3, 3, 4, 5, 6, 7, 8]
# Monday first. Weekend nights are busier.
DAY_RATE = [4.0, 3.6, 3.8, 4.2, 5.6, 6.0, 4.4]


def _in_hours(hour: int, window: tuple[int, int] | None) -> bool:
    if window is None:
        return True
    start, end = window
    return start <= hour or hour < end if start > end else start <= hour < end


def _seconds(rng: random.Random, median: float, low: float, high: float, pace: float) -> float:
    """A long-tailed duration around `median`, scaled by `pace` and clamped."""
    value = median * pace * math.exp(rng.gauss(0, 0.55))
    return max(low, min(high, value))


def _poisson(rng: random.Random, lam: float) -> int:
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


@dataclass
class Plan:
    """One incident and its trail, before it becomes rows."""

    key: str
    camera: str
    zone: str | None
    klass: CrimeClass
    source: IncidentSource
    priority: IncidentPriority
    detected: datetime
    confidence: float
    status: IncidentStatus
    events: list[tuple[str, str, str, str, str | None, float]]  # type, prev, new, role, actor, +s
    operator: str | None = None
    guard: str | None = None
    outcome: GuardOutcome | None = None
    dismissal: DismissalReason | None = None
    auto_verified: bool = False
    panic_by: str | None = None


def _operator_on_shift(local_hour: int) -> str:
    return "operator" if 7 <= local_hour < 19 else "operator2"


def _guard_on_shift(rng: random.Random, local_hour: int) -> str:
    night = local_hour >= 19 or local_hour < 7
    return rng.choice(("guard", "guard2") if night else ("guard2", "guard3"))


def _respond(rng: random.Random, plan: Plan, t: float, pace: float, *, by_system: bool) -> None:
    """From VERIFIED: dispatch, then the guard's acknowledgement, arrival and resolution."""
    local_hour = plan.detected.astimezone(PKT).hour
    guard = _guard_on_shift(rng, local_hour)
    if by_system:
        plan.events.append(("AUTO_DISPATCHED", "VERIFIED", "DISPATCHED", "SYSTEM", None, t + 2))
        t += 2
    else:
        t += _seconds(rng, 14, 3, 120, pace)
        commander = rng.random() < 0.3
        plan.events.append(
            (
                "DISPATCHED",
                "VERIFIED",
                "DISPATCHED",
                "SECURITY_COMMAND" if commander else "OPERATOR",
                "command" if commander else plan.operator,
                t,
            )
        )
    t += _seconds(rng, 32, 6, 180, pace)
    plan.events.append(("ACKNOWLEDGED", "DISPATCHED", "ACKNOWLEDGED", "FIELD_GUARD", guard, t))
    t += _seconds(rng, 190, 50, 720, pace)
    plan.events.append(("ON_SCENE", "ACKNOWLEDGED", "ON_SCENE", "FIELD_GUARD", guard, t))
    t += _seconds(rng, 540, 120, 2700, pace)
    plan.events.append(("RESOLVED", "ON_SCENE", "RESOLVED", "FIELD_GUARD", guard, t))
    plan.guard = guard
    plan.status = IncidentStatus.RESOLVED
    roll = rng.random()
    plan.outcome = (
        GuardOutcome.REAL_INCIDENT
        if roll < 0.68
        else GuardOutcome.NOTHING_FOUND
        if roll < 0.88
        else GuardOutcome.ALREADY_RESOLVED
    )


def _plan_model(rng: random.Random, n: int, s: Scenario, detected: datetime) -> Plan:
    age_days = (NOW - detected).total_seconds() / 86400
    # Operators got quicker over the quarter: the oldest weeks ~40 % slower.
    pace = 0.9 + 0.45 * age_days / DAYS
    plan = Plan(
        key=f"{n:04d}",
        camera=s.camera,
        zone=s.zone,
        klass=s.klass,
        source=s.source,
        priority=s.priority,
        detected=detected,
        confidence=1.0
        if s.source is IncidentSource.ZONE_RULE
        else round(rng.uniform(0.62, 0.95), 2),
        status=IncidentStatus.PENDING_VERIFICATION,
        events=[("AUTO_PENDING", "DETECTED", "PENDING_VERIFICATION", "SYSTEM", None, 1)],
    )
    plan.operator = _operator_on_shift(detected.astimezone(PKT).hour)
    t = 1 + _seconds(rng, 24, 4, 240, pace)
    if rng.random() < s.dismiss:
        plan.events.append(
            ("DISMISSED", "PENDING_VERIFICATION", "DISMISSED", "OPERATOR", plan.operator, t)
        )
        plan.status = IncidentStatus.DISMISSED
        plan.dismissal = rng.choice(s.why)
        return plan
    plan.events.append(
        ("VERIFIED", "PENDING_VERIFICATION", "VERIFIED", "OPERATOR", plan.operator, t)
    )
    _respond(rng, plan, t, pace, by_system=False)
    return plan


def _plan_critical(
    rng: random.Random,
    n: int,
    camera: str,
    klass: CrimeClass,
    source: IncidentSource,
    detected: datetime,
    panic_by: str | None = None,
) -> Plan:
    """A CRITICAL is verified and dispatched by the system (FR-M06-02a)."""
    plan = Plan(
        key=f"{n:04d}",
        camera=camera,
        zone=None,
        klass=klass,
        source=source,
        priority=IncidentPriority.CRITICAL,
        detected=detected,
        confidence=1.0 if source is IncidentSource.PANIC else 0.91,
        status=IncidentStatus.VERIFIED,
        events=[("AUTO_VERIFIED", "DETECTED", "VERIFIED", "SYSTEM", None, 1)],
        auto_verified=True,
        panic_by=panic_by,
    )
    plan.operator = _operator_on_shift(detected.astimezone(PKT).hour)
    _respond(rng, plan, 1, 0.8, by_system=True)
    if panic_by and plan.guard == panic_by:
        # Another guard answers a colleague's panic.
        plan.guard = next(g for g in GUARDS if g != panic_by)
        plan.events = [
            (e[0], e[1], e[2], e[3], plan.guard if e[3] == "FIELD_GUARD" else e[4], e[5])
            for e in plan.events
        ]
    return plan


def _plan_offline(rng: random.Random, n: int, detected: datetime, dismissed: bool) -> Plan:
    """Camera loss is a security event (FR-M02-04a); a guard goes to look, or it was a blip."""
    plan = Plan(
        key=f"{n:04d}",
        camera="cam-07",
        zone=None,
        klass=CrimeClass.CAMERA_OFFLINE,
        source=IncidentSource.SYSTEM,
        priority=IncidentPriority.HIGH,
        detected=detected,
        confidence=1.0,
        status=IncidentStatus.PENDING_VERIFICATION,
        events=[("AUTO_PENDING", "DETECTED", "PENDING_VERIFICATION", "SYSTEM", None, 1)],
    )
    plan.operator = _operator_on_shift(detected.astimezone(PKT).hour)
    t = 1 + _seconds(rng, 40, 10, 200, 1.0)
    if dismissed:
        plan.events.append(
            ("DISMISSED", "PENDING_VERIFICATION", "DISMISSED", "OPERATOR", plan.operator, t)
        )
        plan.status = IncidentStatus.DISMISSED
        plan.dismissal = DismissalReason.CAMERA_ARTEFACT
        return plan
    plan.events.append(
        ("VERIFIED", "PENDING_VERIFICATION", "VERIFIED", "OPERATOR", plan.operator, t)
    )
    _respond(rng, plan, t, 1.0, by_system=False)
    return plan


def plan_history(seed: int = 2026) -> list[Plan]:
    """Ninety days of incidents, the same every run, ending an hour before now."""
    rng = random.Random(seed)  # noqa: S311 — demo data, repeatable on purpose
    plans: list[Plan] = []
    n = 0
    for day in range(DAYS, -1, -1):
        local_day = (NOW - timedelta(days=day)).astimezone(PKT).date()
        rate = DAY_RATE[local_day.weekday()] * (0.85 + 0.3 * rng.random())
        for _ in range(_poisson(rng, rate)):
            hour = rng.choices(range(24), weights=HOUR_WEIGHT)[0]
            options = [s for s in SCENARIOS if _in_hours(hour, s.hours)]
            weights = [s.weight for s in options]
            scenario = rng.choices(options, weights=weights)[0] if sum(weights) else SCENARIOS[2]
            local = datetime(
                local_day.year,
                local_day.month,
                local_day.day,
                hour,
                rng.randrange(60),
                rng.randrange(60),
                tzinfo=PKT,
            )
            detected = local.astimezone(timezone.utc)
            if detected > NOW - timedelta(hours=1):
                continue
            n += 1
            plans.append(_plan_model(rng, n, scenario, detected))

    def at(days_ago: float, hour: int, minute: int) -> datetime:
        d = (NOW - timedelta(days=days_ago)).astimezone(PKT)
        return d.replace(hour=hour, minute=minute, second=12, microsecond=0).astimezone(
            timezone.utc
        )

    # The rare, serious ones, placed by hand so each window shows a few.
    specials = [
        lambda k: _plan_critical(
            rng, k, "cam-07", CrimeClass.SHOOTING, IncidentSource.MODEL, at(61, 1, 47)
        ),
        lambda k: _plan_critical(
            rng, k, "cam-01", CrimeClass.SHOOTING, IncidentSource.MODEL, at(9, 23, 18)
        ),
        lambda k: _plan_critical(
            rng, k, "cam-04", CrimeClass.UNCLASSIFIED, IncidentSource.PANIC, at(44, 2, 31), "guard"
        ),
        lambda k: _plan_critical(
            rng, k, "cam-05", CrimeClass.UNCLASSIFIED, IncidentSource.PANIC, at(17, 0, 52), "guard2"
        ),
        lambda k: _plan_critical(
            rng, k, "cam-02", CrimeClass.UNCLASSIFIED, IncidentSource.PANIC, at(3, 22, 9), "guard"
        ),
        lambda k: _plan_offline(rng, k, at(70, 3, 5), dismissed=True),
        lambda k: _plan_offline(rng, k, at(33, 4, 40), dismissed=False),
        lambda k: _plan_offline(rng, k, at(1, 2, 15), dismissed=True),
    ]
    for make in specials:
        n += 1
        plans.append(make(n))
    plans.sort(key=lambda p: p.detected)
    return plans


# ── Writing it ────────────────────────────────────────────────────────────────

WIPED = (
    "account_links",
    "assistant_queries",
    "audit_logs",
    "coverage_gaps",
    "evidence_records",
    "incident_events",
    "incidents",
    "missed_detections",
    "notifications",
    "panic_alerts",
    "person_sightings",
    "persons",
    "shadow_alerts",
    "users",
    "zones",
)


def _estate(real: list[RealCamera] | None) -> list[tuple]:
    """The cameras to write, as `(key, name, lat, lng, area, url, active, substream)`."""
    place = {key: (lat, lng) for key, _, lat, lng, _, _ in CAMERAS}
    if real is None:
        return [
            (key, name, lat, lng, area, f"rtsp://{RTSP_HOST}/{stream}", True,
             key in ("cam-03", "cam-04", "cam-07"))
            for key, name, lat, lng, area, stream in CAMERAS
        ]  # fmt: skip
    key, name, area, stream = REAL_FOOTAGE
    footage = (key, name, *place[key], area, f"rtsp://{RTSP_HOST}/{stream}", False, False)
    return [(c.key, c.name, *place[c.key], c.area, c.url, True, False) for c in real] + [footage]


async def _reset_database(real: list[RealCamera] | None = None) -> dict[str, int]:
    if not settings.OWNER_DATABASE_URL:
        sys.exit("OWNER_DATABASE_URL is not set: the reset needs the database owner.")
    engine = create_async_engine(settings.OWNER_DATABASE_URL)
    estate = _estate(real)
    camera_ids = {row[0]: sid("camera", row[0]) for row in estate}
    user_ids = {key: sid("user", key) for key, *_ in ROSTER}
    plans = plan_history()
    # On the recorded estate, every history camera folds onto one of its three.
    where = (lambda key: fold(key, real)) if real is not None else (lambda key: key)
    for plan in plans:
        # An intrusion stays with its zone, which the recorded estate keeps on
        # the switched-off camera.
        plan.camera = REAL_FOOTAGE[0] if real is not None and plan.zone else where(plan.camera)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            await db.execute(text(f"TRUNCATE {', '.join(WIPED)} RESTART IDENTITY CASCADE"))
            await db.execute(text("ALTER SEQUENCE staff_number_seq RESTART"))
            # Cameras outside the estate go, with their timings and gaps (CASCADE);
            # the estate's keep their rows, so their measured stage timings stay.
            await db.execute(
                text("DELETE FROM cameras WHERE NOT (camera_id = ANY(:keep))"),
                {"keep": list(camera_ids.values())},
            )
            for key, name, lat, lng, area, url, active, substream in estate:
                await db.merge(
                    Camera(
                        camera_id=camera_ids[key],
                        name=name,
                        rtsp_url_encrypted=encrypt_url(url),
                        rtsp_substream_url_encrypted=None,
                        gps_lat=lat,
                        gps_lng=lng,
                        area=area,
                        status=CameraStatus.HEALTHY if active else CameraStatus.OFFLINE,
                        is_active=active,
                        prefer_substream=substream,
                        last_heartbeat=NOW,
                        created_at=NOW - timedelta(days=DAYS + 14),
                    )
                )
            await db.flush()

            for key, name, camera, polygon, (start, end), priority, is_guard in ZONES:
                # On the recorded estate the zones sit on the switched-off
                # camera: their schedules would fire on a real camera at night.
                camera = REAL_FOOTAGE[0] if real is not None else camera
                if camera not in camera_ids:
                    continue
                db.add(
                    Zone(
                        zone_id=sid("zone", key),
                        name=name,
                        camera_id=camera_ids[camera],
                        polygon=polygon,
                        active_schedule=[{"days": ALL_DAYS, "start_time": start, "end_time": end}],
                        default_priority=priority,
                        is_guard_zone=is_guard,
                    )
                )

            password = hash_password(DEV_PASSWORD)
            for key, email, full_name, role, totp, duty, position in ROSTER:
                db.add(
                    User(
                        user_id=user_ids[key],
                        email=email,
                        password_hash=password,
                        role=role,
                        full_name=full_name,
                        language=Language.EN,
                        totp_secret_encrypted=encrypt_url(DEV_TOTP_SECRET) if totp else None,
                        totp_enabled_at=NOW if totp else None,
                        duty_status=duty or DutyStatus.OFF_DUTY,
                        duty_changed_at=NOW if duty else None,
                        last_lat=position[0] if position else None,
                        last_lng=position[1] if position else None,
                        last_position_at=NOW if position else None,
                        created_at=NOW - timedelta(days=DAYS + 14),
                    )
                )
                await db.flush()  # one at a time, so staff numbers follow the roster

            for plan in plans:
                incident_id = sid("demo-incident", plan.key)
                last = plan.detected + timedelta(seconds=plan.events[-1][5])
                db.add(
                    Incident(
                        incident_id=incident_id,
                        crime_class=plan.klass,
                        source=plan.source,
                        confidence=plan.confidence,
                        camera_id=camera_ids[plan.camera],
                        zone_id=sid("zone", plan.zone) if plan.zone else None,
                        detection_time=plan.detected,
                        event_onset_time=plan.detected - timedelta(seconds=6),
                        priority=plan.priority,
                        status=plan.status,
                        auto_verified=plan.auto_verified,
                        operator_id=user_ids[plan.operator] if plan.operator else None,
                        guard_id=user_ids[plan.guard] if plan.guard else None,
                        guard_outcome=plan.outcome,
                        dismissal_reason=plan.dismissal,
                        correlation_id=f"demo-{plan.key}",
                        created_at=plan.detected,
                        updated_at=last,
                    )
                )
            await db.flush()

            for plan in plans:
                incident_id = sid("demo-incident", plan.key)
                for step, (kind, prev, new, role, actor, offset) in enumerate(plan.events, start=1):
                    db.add(
                        IncidentEvent(
                            event_id=sid("demo-event", f"{plan.key}-{step}"),
                            incident_id=incident_id,
                            event_type=kind,
                            actor_id=user_ids[actor] if actor else None,
                            actor_role=role,
                            ts=plan.detected + timedelta(seconds=offset),
                            prev_status=prev,
                            new_status=new,
                            correlation_id=f"demo-{plan.key}",
                        )
                    )
                if plan.panic_by:
                    lat, lng = next((c[2], c[3]) for c in estate if c[0] == plan.camera)
                    db.add(
                        PanicAlert(
                            panic_id=sid("demo-panic", plan.key),
                            user_id=user_ids[plan.panic_by],
                            incident_id=incident_id,
                            lat=lat + 0.0001,
                            lng=lng - 0.0001,
                            source=PanicSource.MOBILE,
                            ts=plan.detected,
                        )
                    )

            # Street 4's camera drops out now and then at night; one gap is recent.
            for i, (days_ago, minutes) in enumerate(
                [(80, 18), (57, 9), (38, 24), (21, 6), (12, 15), (1, 14)]
            ):
                start = (NOW - timedelta(days=days_ago)).replace(hour=21, minute=40)
                db.add(
                    CoverageGap(
                        gap_id=sid("demo-gap", str(i)),
                        camera_id=camera_ids[where("cam-07")],
                        gap_start=start,
                        gap_end=start + timedelta(minutes=minutes),
                        cause=GapCause.DEGRADED,
                    )
                )

            for i, (days_ago, hour, minute, camera, klass, reporter, later) in enumerate(MISSED):
                at = missed_at(days_ago, hour, minute)
                db.add(
                    MissedDetection(
                        missed_id=sid("demo-missed", str(i)),
                        user_id=user_ids[reporter],
                        camera_id=camera_ids[where(camera)],
                        event_ts=at,
                        crime_class=klass,
                        reported_at=at + timedelta(minutes=later),
                    )
                )

            db.add(
                AuditLog(
                    user_id=None,
                    action="DEMO_RESET",
                    details={
                        "incidents": len(plans),
                        "days": DAYS,
                        "accounts": len(ROSTER),
                        "estate": "real" if real is not None else "simulator",
                    },
                )
            )
            await db.commit()
    finally:
        await engine.dispose()
    by_status: dict[str, int] = {}
    for plan in plans:
        by_status[plan.status.value] = by_status.get(plan.status.value, 0) + 1
    return by_status


async def _reset_redis() -> int:
    redis = aioredis.from_url(settings.REDIS_URL)
    removed = 0
    try:
        for pattern in (
            "session:*",
            "refresh:*",
            "refresh_sid:*",
            "user_refresh:*",
            "reid:*",
            "notify:pending:*",
            "pipeline:snapshot:*",
            "celery-task-meta-*",
            "modelclaim:*",
            "modelseen:*",
            "tier1:window:*",
        ):
            batch = [key async for key in redis.scan_iter(match=pattern, count=1000)]
            for i in range(0, len(batch), 500):
                removed += await redis.delete(*batch[i : i + 500])
        # The streams and their consumer groups; each consumer recreates its
        # group on start (`xgroup_create(..., mkstream=True)`).
        removed += await redis.delete("detection", "evidence", "missed-clips")
    finally:
        await redis.aclose()
    return removed


async def update_cameras(real: list[RealCamera]) -> None:
    """Rewrite the real cameras' addresses only (`--cameras`): nothing else changes."""
    engine = create_async_engine(settings.OWNER_DATABASE_URL)
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as db:
            for camera in real:
                row = await db.get(Camera, sid("camera", camera.key))
                if row is None:
                    sys.exit(
                        f"{camera.name} is not on this estate: run make demo-reset-real first."
                    )
                row.rtsp_url_encrypted = encrypt_url(camera.url)
                row.name = camera.name
            await db.commit()
    finally:
        await engine.dispose()
    for camera in real:
        print(f"{camera.name}: address updated; the pipeline restarts it within a minute")


async def reset(real: list[RealCamera] | None = None) -> None:
    by_status = await _reset_database(real)
    removed = await _reset_redis()
    total = sum(by_status.values())
    cameras = len(real) + 1 if real is not None else len(CAMERAS)
    print(f"Estate reset: {cameras} cameras, {len(ROSTER)} accounts, {total} past incidents")
    if real is not None:
        for camera in real:
            print(f"  live: {camera.name}")
        print(f"  switched off until the footage chapter: {REAL_FOOTAGE[1]}")
    print("  " + ", ".join(f"{k.lower()} {v}" for k, v in sorted(by_status.items())))
    print(f"  {removed} Redis keys removed; everyone signs in again")
    print(f"  password for every account: {DEV_PASSWORD}")
    print("Restart the consumers next: docker compose restart api worker beat triage pipeline")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--yes", action="store_true", help="confirm: this deletes data")
    parser.add_argument(
        "--real", action="store_true", help="the recorded demo's estate: real cameras from the env"
    )
    parser.add_argument(
        "--cameras", action="store_true", help="only rewrite the real cameras' addresses"
    )
    args = parser.parse_args()
    if args.cameras:
        asyncio.run(update_cameras(real_cameras(dict(os.environ))))
        return
    if not args.yes:
        sys.exit("This deletes every incident, account and audit row. Run with --yes.")
    asyncio.run(reset(real_cameras(dict(os.environ)) if args.real else None))


if __name__ == "__main__":
    main()

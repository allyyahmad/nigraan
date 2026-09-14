"""The Phase 4 paths the happy walkthrough does not reach.

The first probe follows one HIGH incident from detection to retention. That is
the path everything is built for, so it is the path least likely to be wrong.
These are the others: the priorities that route *nowhere*, the incident nobody
can be sent to, a guard raising their own alarm, a camera that has gone dark,
and the replay a flaky radio link produces.
"""

import asyncio
import io
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import redis.asyncio as aioredis
from sqlalchemy import func, select

from app.core.config import settings
from app.db.session import SessionLocal
from app.evidence.storage import ObjectStore
from app.incidents.priority import rooms_for
from app.incidents.triage_consumer import incident_id_for
from app.models.camera import Camera
from app.models.coverage import CoverageGap
from app.models.evidence import EvidenceRecord
from app.models.incident import (
    CrimeClass,
    Incident,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
)
from app.models.notification import Notification
from app.models.panic import PanicAlert
from app.models.user import DutyStatus, User, UserRole
from app.pipeline.events import DetectionEvent, publish

API = "http://localhost:8000/api/v1"
PW = "nigraan-dev-1234"  # noqa: S105 — the seeded development password

#: One async client for the whole walkthrough. The sync `httpx.get`
#: this used to call blocks the loop the probe is driving, which the
#: other probes in this directory already avoid.
_http = httpx.AsyncClient(timeout=90)

fails: list[str] = []


def check(condition, label):
    print(("  [ok] " if condition else "  [!!] ") + label, flush=True)
    if not condition:
        fails.append(label)


def note(text):
    print("  ... " + text, flush=True)


def heading(text):
    print("\n== " + text + " ==", flush=True)


def auth(who):
    r = httpx.post(
        f"{API}/auth/login", json={"email": f"{who}@nigraan.example", "password": PW}, timeout=40
    )
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def now():
    return datetime.now(timezone.utc)


async def raise_and_wait(redis, **kw):
    message_id = await publish(redis, DetectionEvent(**kw))
    incident_id = incident_id_for(message_id)
    for _ in range(25):
        async with SessionLocal() as db:
            row = (
                await db.execute(select(Incident).where(Incident.incident_id == incident_id))
            ).scalar_one_or_none()
        if row:
            return row
        await asyncio.sleep(2)
    return None


async def a_camera_with_footage(redis, cams):
    """A camera whose ring buffer can actually supply a 40 s window.

    **Chosen by buffer state, not by the HEALTHY label.** A loaded host drops
    every camera to DEGRADED while they keep buffering perfectly usable frames,
    and picking `[0]` of the healthy list then raises `IndexError` and reads as
    a broken estate rather than a busy one.
    """
    import json

    health = json.loads(await redis.get("pipeline:health"))
    by_id = {c["camera_id"]: c for c in cams}
    warm = [
        (cid, info)
        for cid, info in health["cameras"].items()
        if (info.get("buffer_seconds") or 0) >= 45 and cid in by_id
    ]
    warm.sort(key=lambda pair: -(pair[1].get("buffer_frames") or 0))
    if not warm:
        raise SystemExit("no camera holds enough footage to cut a clip from")
    return by_id[warm[0][0]]


async def main():
    redis = aioredis.from_url(settings.REDIS_URL)
    operator, command, guard = auth("operator"), auth("command"), auth("guard")
    cams = (await _http.get(f"{API}/cameras", headers=operator, timeout=40)).json()
    cams = cams["items"] if isinstance(cams, dict) else cams
    live = await a_camera_with_footage(redis, cams)
    cam = uuid.UUID(live["camera_id"])

    # ── LOW: written, and told to nobody ─────────────────────────────────────
    heading("a LOW incident is a silent log (FR-M06-02a)")
    low = await raise_and_wait(
        redis,
        camera_id=cam,
        source=IncidentSource.MODEL,
        crime_class=CrimeClass.FIGHTING,
        confidence=0.42,
        detection_time=now(),
        event_onset_time=now(),
        contributing_sources=["MODEL"],
        modality="video",
    )
    check(
        low is not None and low.priority is IncidentPriority.LOW,
        f"0.42 confidence lands at {low.priority.value if low else 'nothing'}",
    )
    check(rooms_for(IncidentPriority.LOW) == (), "and is announced to no room at all")
    await asyncio.sleep(settings.EVIDENCE_EXTRACT_DELAY_SECONDS + 25)
    async with SessionLocal() as db:
        ev = (
            await db.execute(
                select(EvidenceRecord).where(EvidenceRecord.incident_id == low.incident_id)
            )
        ).scalar_one_or_none()
        sent = (
            await db.execute(
                select(func.count())
                .select_from(Notification)
                .where(Notification.incident_id == low.incident_id)
            )
        ).scalar_one()
    check(ev is None, "no clip was cut for it — FR-M05-01 omits LOW deliberately")
    check(sent == 0, "and nobody was notified")

    # ── CRITICAL: straight past the queue ────────────────────────────────────
    heading("a weapon makes it CRITICAL and it skips verification (FR-M06-02a)")
    crit = await raise_and_wait(
        redis,
        camera_id=cam,
        source=IncidentSource.MODEL,
        crime_class=CrimeClass.ROBBERY,
        confidence=0.93,
        detection_time=now(),
        event_onset_time=now(),
        weapon_signal=True,
        contributing_sources=["MODEL", "WEAPON"],
        modality="video",
    )
    holder = str(crit.guard_id)[:8] if crit.guard_id else "nobody"
    note(f"{crit.priority.value} · {crit.status.value} · guard={holder}")
    check(crit.priority is IncidentPriority.CRITICAL, "the weapon signal escalates it")
    check(
        crit.status is not IncidentStatus.PENDING_VERIFICATION,
        f"no human is asked to confirm it first (status {crit.status.value})",
    )
    check(
        crit.guard_id is not None or crit.unassignable,
        "it is either on a guard or explicitly flagged unassignable, never silently parked",
    )

    # ── nobody on shift ──────────────────────────────────────────────────────
    heading("nobody on shift -> UNASSIGNABLE, not a guess (FR-M06-04b)")
    await _http.post(
        f"{API}/guards/me/duty", json={"status": "OFF_DUTY"}, headers=guard, timeout=40
    )
    async with SessionLocal() as db:
        on_shift = (
            await db.execute(
                select(func.count())
                .select_from(User)
                .where(
                    User.role == UserRole.FIELD_GUARD,
                    User.duty_status.in_([DutyStatus.ON_DUTY, DutyStatus.ON_SCENE]),
                )
            )
        ).scalar_one()
    check(on_shift == 0, f"the roster is empty ({on_shift} on duty)")
    orphan = await raise_and_wait(
        redis,
        camera_id=cam,
        source=IncidentSource.MODEL,
        crime_class=CrimeClass.ROBBERY,
        confidence=0.95,
        detection_time=now(),
        event_onset_time=now(),
        weapon_signal=True,
        contributing_sources=["MODEL", "WEAPON"],
        modality="video",
    )
    note(f"{orphan.priority.value} · {orphan.status.value} · unassignable={orphan.unassignable}")
    # Not a status: FR-M06-04b flags the incident and leaves it VERIFIED, so it
    # stays in the queue somebody can still act on rather than moving to a
    # terminal state nothing polls.
    check(orphan.unassignable is True, "it is flagged unassignable rather than given to someone")
    check(orphan.guard_id is None, "and no guard is named")
    check(
        orphan.status is IncidentStatus.VERIFIED,
        "while staying VERIFIED — a waiting incident, not a closed one",
    )
    nearest = (
        await _http.get(
            f"{API}/guards/nearest", params={"camera_id": str(cam)}, headers=command, timeout=40
        )
    ).json()
    check(nearest["nearest"] is None, "and /guards/nearest agrees there is nobody")

    # ── panic ────────────────────────────────────────────────────────────────
    heading("a guard raises their own alarm (FR-M11-07)")
    await _http.post(
        f"{API}/guards/me/duty",
        json={"status": "ON_DUTY", "lat": live["gps_lat"], "lng": live["gps_lng"]},
        headers=guard,
        timeout=40,
    )
    action = str(uuid.uuid4())
    body = {"lat": live["gps_lat"], "lng": live["gps_lng"], "client_action_id": action}
    first = await _http.post(f"{API}/guards/me/panic", json=body, headers=guard, timeout=40)
    check(first.status_code == 201, f"the press is recorded -> {first.status_code}")
    panic = first.json()
    check(panic["incident_id"] is not None, "and raises an incident")
    async with SessionLocal() as db:
        raised = (
            await db.execute(
                select(Incident).where(Incident.incident_id == uuid.UUID(panic["incident_id"]))
            )
        ).scalar_one()
        me = (
            await db.execute(select(User).where(User.email == "guard@nigraan.example"))
        ).scalar_one()
    note(f"{raised.priority.value} · {raised.status.value} · source {raised.source.value}")
    check(raised.priority is IncidentPriority.CRITICAL, "CRITICAL, with nobody asked to confirm it")
    check(raised.source is IncidentSource.PANIC, "recorded as a panic, not a model detection")
    check(
        raised.guard_id != me.user_id,
        "the guard who pressed is not sent to their own alarm (FR-M11-07a)",
    )
    check(
        raised.camera_id is not None, "the server placed it on a camera (the guard never chose one)"
    )
    again = await _http.post(f"{API}/guards/me/panic", json=body, headers=guard, timeout=40)
    check(
        again.json().get("panic_id") == panic["panic_id"],
        "a replayed press returns the first alert, not a second CRITICAL (FR-M11-08)",
    )
    async with SessionLocal() as db:
        rows = (
            await db.execute(
                select(func.count())
                .select_from(PanicAlert)
                .where(PanicAlert.client_action_id == action)
            )
        ).scalar_one()
    check(rows == 1, f"one row in the table, not two ({rows})")

    # ── the camera that went dark ────────────────────────────────────────────
    heading("a camera that has gone dark (FR-M02-04a)")
    # **The event is edge-triggered**, so a camera that was already OFFLINE in
    # the database when the pipeline started never raises one — it opens a
    # coverage gap and nothing else. That is why this reads the most recent real
    # transition rather than the estate's permanently-dark camera, which has a
    # gap open since it was seeded and no incident behind it.
    async with SessionLocal() as db:
        offline = (
            await db.execute(
                select(Incident)
                .where(Incident.crime_class == CrimeClass.CAMERA_OFFLINE)
                .order_by(Incident.detection_time.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    check(offline is not None, "a camera loss has been recorded as a security event")
    if offline:
        async with SessionLocal() as db:
            cam_row = (
                await db.execute(select(Camera).where(Camera.camera_id == offline.camera_id))
            ).scalar_one()
            ev = (
                await db.execute(
                    select(EvidenceRecord).where(EvidenceRecord.incident_id == offline.incident_id)
                )
            ).scalar_one_or_none()
            gap = (
                await db.execute(
                    select(CoverageGap)
                    .where(
                        CoverageGap.camera_id == offline.camera_id,
                        CoverageGap.gap_start <= offline.detection_time + timedelta(seconds=5),
                    )
                    .order_by(CoverageGap.gap_start.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
        note(
            f"{cam_row.name} · {offline.priority.value} · {offline.detection_time:%Y-%m-%d %H:%M:%S}"
        )
        check(
            offline.source is IncidentSource.SYSTEM,
            "raised by the system, not attributed to a model",
        )
        check(
            offline.confidence == 0.0,
            "with confidence 0 — no model was consulted, and it does not pretend one was",
        )
        check(
            offline.priority in (IncidentPriority.MEDIUM, IncidentPriority.HIGH),
            f"at {offline.priority.value}, per FR-M02-04a",
        )
        check(ev is None, "and no clip was asked of a camera with no frames")
        check(gap is not None, "a coverage gap covers the same moment")
        if gap:
            span = (
                "still open"
                if gap.gap_end is None
                else f"{(gap.gap_end - gap.gap_start).total_seconds():.0f}s"
            )
            note(f"gap {gap.gap_start:%H:%M:%S} · {span} · cause {gap.cause.value}")

    dark = [c for c in cams if c["status"] == "OFFLINE"]
    if dark:
        cid = uuid.UUID(dark[0]["camera_id"])
        async with SessionLocal() as db:
            standing = (
                await db.execute(
                    select(CoverageGap).where(
                        CoverageGap.camera_id == cid, CoverageGap.gap_end.is_(None)
                    )
                )
            ).scalar_one_or_none()
        check(
            standing is not None,
            f"the estate's dark camera ({dark[0]['name']}) still has an open gap against it",
        )

    # ── missed detection ─────────────────────────────────────────────────────
    heading("an operator reports something the system missed (FR-M07-08)")
    when = datetime.now(timezone.utc) - timedelta(seconds=25)
    posted = await _http.post(
        f"{API}/missed-detections",
        headers=operator,
        timeout=60,
        json={
            "camera_id": str(cam),
            "event_ts": when.isoformat(),
            "crime_class": "Fighting",
            "notes": "phase 4 end-to-end walkthrough",
        },
    )
    check(posted.status_code == 201, f"the report is accepted -> {posted.status_code}")
    missed = posted.json()
    note(f"clip_expected={missed.get('clip_expected')}")
    # Generous, and it has to be. The clip is cut by a consumer inside the
    # pipeline process, which is also decoding eight cameras and blurring faces;
    # on a loaded host this has been measured at three minutes. A short budget
    # here reports the host's load as a missing feature.
    got, waited = {}, 0.0
    started = asyncio.get_event_loop().time()
    while asyncio.get_event_loop().time() - started < 300:
        got = (
            await _http.get(
                f"{API}/missed-detections/{missed['missed_id']}", headers=operator, timeout=40
            )
        ).json()
        if got.get("clip_url"):
            break
        await asyncio.sleep(4)
    waited = asyncio.get_event_loop().time() - started
    note(f"the pipeline took {waited:.0f}s to cut it")
    check(bool(got.get("clip_url")), "a clip was cut from the buffer for it")
    if got.get("clip_url"):
        # The API hands back a pre-signed URL addressed to the browser, which
        # does not resolve from in here since D50 was closed — so read the
        # bytes through the key and check the URL's shape separately.
        from urllib.parse import urlparse

        import av

        host = urlparse(got["clip_url"]).netloc
        check(
            host == (settings.MINIO_PUBLIC_ENDPOINT or settings.MINIO_ENDPOINT),
            f"the clip URL is addressed to the browser ({host})",
        )
        async with SessionLocal() as db:
            from app.models.metrics import MissedDetection

            row = (
                await db.execute(
                    select(MissedDetection).where(
                        MissedDetection.missed_id == uuid.UUID(missed["missed_id"])
                    )
                )
            ).scalar_one()
        with av.open(io.BytesIO(ObjectStore().get(row.clip_url))) as container:
            stream = container.streams.video[0]
            codec = stream.codec_context.name
            frames = sum(1 for _ in container.decode(video=0))
        note(f"{frames} frames, codec {codec}")
        check(frames > 50, f"and it holds real footage ({frames} frames)")
        check(codec == "h264", f"encoded H.264 like every other clip (got {codec})")

    await redis.aclose()
    await _http.aclose()
    print("\n" + "=" * 60)
    if fails:
        print(f"FAILED ({len(fails)}):")
        for f in fails:
            print("  - " + f)
    else:
        print("all checks passed")


asyncio.run(main())

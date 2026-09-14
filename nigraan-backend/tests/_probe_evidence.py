"""Task 4.4, end to end against the running stack.

Not a test — a probe, run by hand, `_`-prefixed so pytest ignores it. The unit
suite proves the arithmetic; this proves the eight moving parts agree with each
other on a live system, which is where every defect in this project has actually
come from.

    docker compose exec pipeline python -m tests._probe_evidence

What it does, and why each step is worth watching:

1. **Reads the buffers off the heartbeat.** FR-M02-02a's "actual retained
   duration per camera" is the number a byte-budgeted buffer silently gets
   wrong, so it is read from the running process rather than computed.
2. **Publishes a detection** onto the same stream everything else uses, so the
   whole path runs: triage assigns a priority, decides the incident earns a
   clip, and puts a request on the `evidence` stream with a `not_before`.
3. **Waits out the post-roll** and reads back the row, the objects, and the
   clip itself — decoding it to check the codec and the duration, because an
   unplayable clip of the right size is the failure mode that looks like
   success.
4. **Asks for a window the buffer cannot hold**, to see the partial path record
   the truth rather than a clip that starts after the event.
"""

from __future__ import annotations

import asyncio
import io
import json
import os
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone

import cv2
import redis.asyncio as aioredis
from sqlalchemy import select

from app.core.config import settings
from app.db.session import SessionLocal
from app.evidence import clip as clipper
from app.evidence import storage
from app.evidence.faces import build_face_blurrer
from app.evidence.requests import STREAM as EVIDENCE_STREAM
from app.evidence.storage import ObjectStore
from app.models.camera import Camera
from app.models.evidence import EvidenceRecord
from app.models.incident import CrimeClass, Incident, IncidentSource
from app.pipeline.events import DetectionEvent, publish

OK, BAD, INFO = "  [ok]", "  [!!]", "  ..."
failures: list[str] = []


def check(condition: bool, message: str) -> bool:
    print((OK if condition else BAD) + " " + message)
    if not condition:
        failures.append(message)
    return condition


async def buffers(redis: aioredis.Redis) -> dict:
    raw = await redis.get("pipeline:health")
    if raw is None:
        print(BAD + " no pipeline heartbeat — is the pipeline running?")
        sys.exit(1)
    return json.loads(raw)["cameras"]


async def wait_for_row(incident_id: uuid.UUID, seconds: float) -> EvidenceRecord | None:
    deadline = asyncio.get_running_loop().time() + seconds
    while asyncio.get_running_loop().time() < deadline:
        async with SessionLocal() as db:
            row = (
                await db.execute(
                    select(EvidenceRecord).where(EvidenceRecord.incident_id == incident_id)
                )
            ).scalar_one_or_none()
            if row is not None:
                return row
        await asyncio.sleep(2.0)
    return None


async def raise_detection(
    redis: aioredis.Redis, camera_id: uuid.UUID, onset: datetime
) -> uuid.UUID | None:
    """Publish, then find the incident triage made from it."""
    message_id = await publish(
        redis,
        DetectionEvent(
            camera_id=camera_id,
            source=IncidentSource.MODEL,
            crime_class=CrimeClass.FIGHTING,
            confidence=0.91,
            detection_time=datetime.now(timezone.utc),
            event_onset_time=onset,
            bbox=(0.30, 0.25, 0.55, 0.90),
            modality="probe",
        ),
    )
    from app.incidents.triage_consumer import incident_id_for

    incident_id = incident_id_for(message_id)
    print(f"{INFO} published {message_id} -> incident {incident_id}")

    for _ in range(15):
        async with SessionLocal() as db:
            found = (
                await db.execute(select(Incident).where(Incident.incident_id == incident_id))
            ).scalar_one_or_none()
            if found is not None:
                print(f"{INFO} triage created it at {found.priority.value}")
                return incident_id
        await asyncio.sleep(1.0)
    return None


def no_faces_survive(store, key: str) -> None:
    """Run the face detector over the *published* clip and expect nothing.

    **The property, rather than a proxy for it.** Comparing the public clip's
    bytes against the original's looks like a blur check and is not one: on
    footage with no faces the blur is correctly a no-op and a deterministic
    encoder produces identical files, so the comparison fails on working code.
    Worse, it would pass on a clip where the blur ran and missed every face.

    Asking the detector whether anything recognisable is left is the same
    question the requirement asks. On the synthetic fixture it passes trivially
    — the simulator draws no faces — and it starts doing real work the moment
    open item **O-1** puts footage of people in front of the cameras.
    """
    blurrer = build_face_blurrer()
    if blurrer is None:
        print(f"{OK} (no face model here, so nothing to re-check)")
        return
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as handle:
        handle.write(store.get(key))
        path = handle.name
    try:
        capture = cv2.VideoCapture(path)
        found, scanned = 0, 0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            scanned += 1
            if scanned % 10:  # every 2 s of a 5 fps clip
                continue
            found += len(blurrer.detect(frame))
        capture.release()
        check(found == 0, f"no face survives in the published clip ({scanned} frames scanned)")
    finally:
        os.unlink(path)


def inspect_clip(store: ObjectStore, key: str) -> None:
    payload = store.get(key)
    print(f"{INFO} clip is {len(payload) / 1024:.0f} KB")

    import av

    with av.open(io.BytesIO(payload)) as container:
        stream = container.streams.video[0]
        codec = stream.codec_context.name
        size = (stream.codec_context.width, stream.codec_context.height)
        frames = sum(1 for _ in container.decode(video=0))
    # The clip's own output rate, not the buffer's sampling rate. They match
    # today; reading the wrong one would make this check quietly meaningless the
    # first time somebody tuned either.
    duration = frames / float(clipper.OUTPUT_FPS)

    check(codec == "h264", f"the clip is H.264 (got {codec!r}) — mp4v plays in no browser")
    check(frames > 0, f"it decodes to {frames} frames at {size[0]}x{size[1]}")
    window = settings.EVIDENCE_PRE_SECONDS + settings.EVIDENCE_POST_SECONDS
    check(
        abs(duration - window) <= 3.0,
        f"it runs {duration:.0f} s against the {window:.0f} s window FR-M05-01 asks for",
    )
    # `+faststart` puts the index before the payload so a browser can start
    # playing without the whole file. Cheap to check and invisible if lost.
    check(payload.find(b"moov") < payload.find(b"mdat"), "the index is at the front (+faststart)")


async def main() -> None:
    redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
    store = ObjectStore()

    print("\n== 1. what the buffers actually hold (FR-M02-02/02a) ==")
    health = await buffers(redis)
    needed = settings.EVIDENCE_PRE_SECONDS + settings.EVIDENCE_EXTRACT_DELAY_SECONDS + 10
    ready = []
    for camera_id, state in sorted(health.items()):
        seconds, megabytes = state.get("buffer_seconds"), state.get("buffer_mb")
        flag = "" if state["status"] == "HEALTHY" else f"  [{state['status']}]"
        print(f"{INFO} {camera_id[:8]}  {seconds:>5} s  {megabytes:>5} MB{flag}")
        if state["status"] == "HEALTHY" and (seconds or 0) >= needed:
            ready.append(uuid.UUID(camera_id))

    total_mb = sum(c.get("buffer_mb") or 0 for c in health.values())
    check(bool(ready), f"at least one camera holds the {needed:.0f} s a cut needs")
    # **The estate total, not the per-camera cap times the camera count.** That
    # product is 1200 MB at eight cameras and larger than the container's whole
    # memory limit — the mistake D49 records, which this line printed before it
    # was noticed.
    ceiling_mb = min(
        settings.EVIDENCE_BUFFER_TOTAL_MB, settings.EVIDENCE_BUFFER_MAX_MB * len(health)
    )
    check(
        total_mb < ceiling_mb,
        f"total buffer is {total_mb:.1f} MB, inside the {ceiling_mb} MB estate ceiling (NFR-PER-8)",
    )
    if not ready:
        print("\n  the pipeline has not been up long enough; wait and re-run")
        sys.exit(1)

    camera_id = ready[0]
    async with SessionLocal() as db:
        camera = (
            await db.execute(select(Camera).where(Camera.camera_id == camera_id))
        ).scalar_one()
    print(f"{INFO} using {camera.name}")

    print("\n== 2. a detection, and the clip it earns (FR-M05-01/01a/01b) ==")
    onset = datetime.now(timezone.utc) - timedelta(seconds=6)  # the 5-7 s lag
    incident_id = await raise_detection(redis, camera_id, onset)
    if incident_id is None:
        check(False, "triage created an incident from the detection")
        sys.exit(1)

    pending = await redis.xlen(EVIDENCE_STREAM)
    print(f"{INFO} {pending} request(s) on the evidence stream; waiting out the post-roll")

    budget = settings.EVIDENCE_EXTRACT_DELAY_SECONDS + 60
    record = await wait_for_row(incident_id, budget)
    if not check(record is not None, f"an evidence row arrived within {budget:.0f} s"):
        sys.exit(1)

    check(record.original_clip_url is not None, "a clip was stored")
    originals = record.original_keyframe_urls or []
    check(len(originals) == 3, f"{len(originals)} keyframes (3)")
    check(not record.is_partial, "the window was fully covered")
    check(record.event_onset_time is not None, "the row is anchored to onset")

    print()
    print("== 3. the privacy invariant (FR-M05-03/04a) ==")
    # The originals are restricted whether or not a blur ran. That half never
    # changes, and it is asserted first because it is the half that leaks.
    for key in [record.original_clip_url, *originals]:
        if key is None:
            continue
        if not check(storage.is_restricted(key), f"{key} is restricted"):
            continue
        try:
            store.presign(key)
            check(False, f"{key} was presigned without an unmask")
        except PermissionError:
            pass
    print(f"{OK} no original on this record can be handed out")

    if record.is_blurred:
        # Task 4.5 landed and a model is present: there is a public copy, it
        # lives outside the restricted prefix, and it is *different bytes*.
        check(record.clip_url is not None, "a blurred copy was written")
        check(not storage.is_restricted(record.clip_url), "the blurred copy is public")
        check(len(record.keyframe_urls or []) == 3, "three blurred stills")
        check(bool(store.presign(record.clip_url)), "and it can be presigned")
        no_faces_survive(store, record.clip_url)
    else:
        # No model file, or the blur failed. Task 4.4's state, which has to stay
        # a supported one — and the *only* acceptable state for an unblurred row.
        check(record.clip_url is None, "an unblurred row names no operator-facing clip")
        check(not record.keyframe_urls, "nor any operator-facing still")
        print(f"{OK} unblurred, and therefore entirely restricted")

    print("\n== 4. the clip itself (FR-M05-01, D48) ==")
    if record.original_clip_url is None:
        check(False, "there is a clip to inspect")
    else:
        inspect_clip(store, record.original_clip_url)
    for key in [*originals, *(record.keyframe_urls or [])]:
        check(store.exists(key), f"{key.rsplit('/', 1)[-1]} is in the bucket")

    print("\n== 5. a window the buffer cannot hold (is_partial) ==")
    stale = datetime.now(timezone.utc) - timedelta(minutes=30)
    stale_incident = await raise_detection(redis, camera_id, stale)
    if stale_incident is not None:
        stale_record = await wait_for_row(stale_incident, budget)
        if check(stale_record is not None, "a row was written even with nothing to store"):
            check(stale_record.is_partial, "and it is marked partial")
            check(
                stale_record.original_clip_url is None,
                "with no clip, rather than a clip of the wrong moment",
            )

    await redis.aclose()

    print("\n" + ("=" * 60))
    if failures:
        print(f"{len(failures)} check(s) failed:")
        for line in failures:
            print("  - " + line)
        sys.exit(1)
    print("all checks passed")


if __name__ == "__main__":
    asyncio.run(main())

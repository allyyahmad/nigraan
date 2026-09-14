"""FR-M05-03, proved rather than asserted.

The estate's synthetic footage contains no faces, so `no face survives` has been
passing against frames that never had one — a green tick with nothing behind it.
`cam-02` now serves footage with a real face in it. This raises an incident on
that camera and checks **both sides** of the blur: faces present in the stored
original, none in the copy an operator is served.
"""

import asyncio
import io
import uuid
from datetime import datetime, timezone

import av
import cv2
import numpy as np
import redis.asyncio as aioredis
from sqlalchemy import select

from app.core.config import settings
from app.db.session import SessionLocal
from app.evidence.faces import build_face_blurrer
from app.evidence.storage import ObjectStore
from app.incidents.triage_consumer import incident_id_for
from app.models.evidence import EvidenceRecord
from app.models.incident import CrimeClass, IncidentSource
from app.pipeline.events import DetectionEvent, publish

FACE_CAM = uuid.UUID("45e88c84-9e44-5498-999a-0c989bc608e3")  # Main gate — exit
fails = []


def check(condition, label):
    print(("  [ok] " if condition else "  [!!] ") + label, flush=True)
    if not condition:
        fails.append(label)


def faces_in_clip(store, key, blurrer, every=10):
    with av.open(io.BytesIO(store.get(key))) as container:
        hits = [
            len(blurrer.detect(frame.to_ndarray(format="bgr24")))
            for i, frame in enumerate(container.decode(video=0))
            if i % every == 0
        ]
    return sum(hits), len(hits), sum(1 for h in hits if h)


async def main():
    store, blurrer = ObjectStore(), build_face_blurrer()
    redis = aioredis.from_url(settings.REDIS_URL)
    if blurrer is None:
        print("!! no face model — nothing to prove")
        return

    now = datetime.now(timezone.utc)
    mid = await publish(
        redis,
        DetectionEvent(
            camera_id=FACE_CAM,
            source=IncidentSource.MODEL,
            crime_class=CrimeClass.FIGHTING,
            confidence=0.95,
            detection_time=now,
            event_onset_time=now,
            contributing_sources=["MODEL"],
            modality="video",
        ),
    )
    iid = incident_id_for(mid)
    print(f"incident {str(iid)[:8]} on the face camera; waiting for evidence\n")

    record = None
    for _ in range(60):
        async with SessionLocal() as db:
            record = (
                await db.execute(select(EvidenceRecord).where(EvidenceRecord.incident_id == iid))
            ).scalar_one_or_none()
        if record and record.original_clip_url:
            break
        await asyncio.sleep(3)
    if not record:
        print("!! no evidence produced")
        return

    print("== stills ==")
    o_tot = b_tot = 0
    pairs = zip(record.original_keyframe_urls or [], record.keyframe_urls or [], strict=False)
    for orig, pub in pairs:
        a = cv2.imdecode(np.frombuffer(store.get(orig), np.uint8), cv2.IMREAD_COLOR)
        b = cv2.imdecode(np.frombuffer(store.get(pub), np.uint8), cv2.IMREAD_COLOR)
        fo, fb = blurrer.detect(a), blurrer.detect(b)
        o_tot += len(fo)
        b_tot += len(fb)
        line = f"  {orig.split('/')[-1]}: original {len(fo)} face(s) -> published {len(fb)}"
        if fo:
            f = fo[0]
            pa = a[f.y : f.y + f.height, f.x : f.x + f.width]
            pb = b[f.y : f.y + f.height, f.x : f.x + f.width]
            if pa.size and pa.shape == pb.shape:
                da = cv2.Laplacian(pa, cv2.CV_64F).var()
                db_ = cv2.Laplacian(pb, cv2.CV_64F).var()
                line += f"  | detail {da:.0f} -> {db_:.0f} ({da / max(db_, 1e-6):.0f}x destroyed)"
        print(line)

    # The clip half only when there is a clip. FR-M05-07 lets the extractor stop
    # after the original when it is behind, and on a loaded host it often does —
    # the stills above are then the whole of the operator-facing evidence, and
    # they are the half this was written to prove.
    co_t = cb_t = None
    if record.clip_url and record.original_clip_url:
        print("\n== clip ==")
        co_t, co_n, co_h = faces_in_clip(store, record.original_clip_url, blurrer)
        cb_t, cb_n, cb_h = faces_in_clip(store, record.clip_url, blurrer)
        print(f"  original clip : {co_t} detections, {co_n} sampled frames ({co_h} with a face)")
        print(f"  published clip: {cb_t} detections, {cb_n} sampled frames ({cb_h} with a face)")
    else:
        print("\n== clip ==")
        print("  none published — extraction degraded to stills (FR-M05-07)")
    print()
    check(o_tot > 0, f"the check has teeth: {o_tot} face(s) in the stored originals")
    check(b_tot == 0, f"no face survives into the published stills ({b_tot} found)")
    if co_t is not None:
        check(co_t > 0, f"the original clip carries faces ({co_t} detections)")
        check(cb_t == 0, f"the published clip carries none ({cb_t} detections)")
    check(record.is_blurred, "the record says it was blurred")
    await redis.aclose()
    print("\n" + ("FAILED: " + "; ".join(fails) if fails else "FR-M05-03 holds on real faces"))


asyncio.run(main())

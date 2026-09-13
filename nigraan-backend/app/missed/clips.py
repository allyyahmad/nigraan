"""The pipeline half of a missed-detection report — FR-M07-08, task 4.7.

The operator says "there was a fight on Camera 3 about a minute ago". The record
of that is written immediately by the API; the *clip* can only be cut by the
process holding the frames, which is the pipeline. This is that half — the
request contract it reads is in `app/missed/requests.py`, kept separate so the
API can publish without importing OpenCV.

**No deferral, no reclaim, no post-roll.** Evidence extraction waits 20 s for the
event to enter the buffer (FR-M05-01b) and therefore needs a stream entry that
survives a restart mid-wait. A missed report arrives *after* the event: the
frames are already there or already gone, and waiting cannot help. So this
consumer reads, cuts and acks, with none of the in-flight machinery that
deferral forces on the evidence path.

**The clip is blurred, and no original is kept.** This is the one artefact in
the system with no unmask path: FR-M10-09a requires the active-learning export
to use blurred copies precisely so that a nightly job cannot accumulate an
unblurred archive outliving the 30-day policy on originals. Retaining one here
would build exactly that archive, with nothing scheduled to delete it and no
audit trail over it. **With no blurrer there is no clip** — the report still
counts, because the record is what measures recall and the clip is a bonus.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import timedelta

import redis.asyncio as aioredis
from sqlalchemy import select

from app.core.config import settings
from app.db.session import SessionLocal
from app.evidence import clip as clipper
from app.evidence import storage
from app.evidence.faces import build_face_blurrer
from app.evidence.storage import ObjectStore
from app.missed.requests import BLOCK_MS, GROUP, STREAM, MissedClipRequest, clip_key
from app.models.metrics import MissedDetection
from app.pipeline.evidence_buffer import EvidenceBuffer

log = logging.getLogger(__name__)


#: Distinguishes "no blurrer was supplied, build the default" from "there is
#: deliberately no blurrer". **`None` cannot do both**, and it is `None` that
#: carries the privacy meaning: `build_face_blurrer()` returns it when the model
#: is missing, and every caller treats that as *write nothing public*. A
#: constructor reading `None` as "build one" makes that state impossible to pass
#: in — which is how a test asserting the no-blur rule came to exercise a real
#: blurrer instead, passing locally (no model on that path) and failing in the
#: container.
DEFAULT_BLURRER = object()


class MissedClipConsumer:
    """Reads `missed-clips`, cuts from M02's buffer, attaches the clip."""

    def __init__(
        self,
        redis: aioredis.Redis,
        buffers,
        *,
        store: ObjectStore | None = None,
        blurrer=DEFAULT_BLURRER,
        consumer_name: str | None = None,
        session_factory=None,
    ) -> None:
        self._redis = redis
        self._buffers = buffers
        self._store = store or ObjectStore()
        self._blurrer = build_face_blurrer() if blurrer is DEFAULT_BLURRER else blurrer
        self._name = consumer_name or f"missed-{uuid.uuid4().hex[:8]}"
        self._session_factory = session_factory or SessionLocal
        self._stopping = asyncio.Event()

    def stop(self) -> None:
        self._stopping.set()

    async def ensure_group(self) -> None:
        try:
            await self._redis.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
            log.info("created consumer group %s on %s", GROUP, STREAM)
        except aioredis.ResponseError as err:
            if "BUSYGROUP" not in str(err):
                raise

    async def run(self) -> None:
        await self.ensure_group()
        log.info("missed-detection clip consumer %s reading %s", self._name, STREAM)
        while not self._stopping.is_set():
            try:
                response = await self._redis.xreadgroup(
                    GROUP, self._name, {STREAM: ">"}, count=8, block=BLOCK_MS
                )
                for _stream, entries in response or []:
                    for message_id, fields in entries:
                        await self._handle(message_id, fields)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("missed-clip loop error; retrying")
                await asyncio.sleep(1.0)
        log.info("missed-detection clip consumer %s stopped", self._name)

    async def _handle(self, message_id, fields) -> None:
        try:
            request = MissedClipRequest.from_fields(fields)
        except Exception:
            # Unparseable: acked, because redelivering it forever helps nobody
            # and the row already exists without a clip.
            log.exception("undecodable missed-clip request; dropping")
            await self._redis.xack(STREAM, GROUP, message_id)
            return

        try:
            key = await self.cut(request)
            if key is not None:
                await self._attach(request.missed_id, key)
            await self._redis.xack(STREAM, GROUP, message_id)
        except Exception:
            # Not acked: the entry stays pending and is redelivered when this
            # process restarts — by which time the buffer has almost certainly
            # moved on. Acceptable here and **not** acceptable for evidence:
            # the *record* is the recall measurement and it is already safely in
            # the database, so what is lost is a training clip, not an incident.
            log.exception("missed-clip extraction failed for %s", request.missed_id)

    async def cut(self, request: MissedClipRequest) -> str | None:
        """The window, blurred and stored. `None` when there is nothing to cut."""
        buffer: EvidenceBuffer | None = self._buffers(request.camera_id)
        if buffer is None:
            log.warning("no buffer for camera %s; no clip for this report", request.camera_id)
            return None
        if self._blurrer is None:
            # See the module note: no blur, no clip. A training artefact has no
            # unmask path, so an unblurred one would be an archive nobody audits
            # and nothing deletes.
            log.warning(
                "no face blurrer; missed report %s keeps its record and gets no clip",
                request.missed_id,
            )
            return None

        start = request.event_ts - timedelta(seconds=settings.MISSED_CLIP_PRE_SECONDS)
        end = request.event_ts + timedelta(seconds=settings.MISSED_CLIP_POST_SECONDS)
        frames = buffer.window(start, end, lead=True)
        if not frames:
            log.warning(
                "nothing buffered around %s for camera %s (buffer holds %s … %s)",
                request.event_ts.isoformat(timespec="seconds"),
                request.camera_id,
                buffer.oldest,
                buffer.newest,
            )
            return None

        blurrer = self._blurrer

        def work() -> tuple[str, int, int] | None:
            grid = clipper.resample(frames, start, end)
            faces = 0

            def blurred():
                nonlocal faces
                previous = None
                output = None
                for image in clipper.decoded(grid):
                    if image is not previous:
                        previous = image
                        output, found = blurrer.apply(image)
                        faces += found
                    yield output

            try:
                payload, written = clipper.encode_h264(blurred())
            except ValueError:
                return None
            key = clip_key(request.missed_id)
            self._store.put(key, payload, storage.CLIP_CONTENT_TYPE)
            return key, written, faces

        outcome = await asyncio.to_thread(work)
        if outcome is None:
            return None
        key, written, faces = outcome
        log.info(
            "missed report %s: clip %s — %d frames from %d buffered, %d face(s) blurred",
            request.missed_id,
            key,
            written,
            len(frames),
            faces,
        )
        return key

    async def _attach(self, missed_id: uuid.UUID, key: str) -> None:
        async with self._session_factory() as db:
            row = (
                await db.execute(
                    select(MissedDetection).where(MissedDetection.missed_id == missed_id)
                )
            ).scalar_one_or_none()
            if row is None:
                log.warning("missed report %s vanished before its clip was attached", missed_id)
                return
            row.clip_url = key
            await db.commit()

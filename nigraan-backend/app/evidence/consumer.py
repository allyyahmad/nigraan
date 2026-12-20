"""The extractor — reads `evidence`, cuts clips, writes rows. Task 4.4.

Runs **inside the pipeline process**, which is unusual enough to justify. Every
other consumer in this system is its own container; this one cannot be, because
the frames it needs are in `PipelineRunner`'s memory and `evidence_buffer` sets
out why they cannot be anywhere else. So the process that holds the buffer hosts
the consumer, and the stream is the seam that keeps M06 from knowing that.

**The wait is in-flight, not in-line.** FR-M05-01b defers extraction by 20 s so
the buffer contains the event itself. Sleeping inside the read loop would stall
every other request behind the one waiting, so each request becomes its own task
and the loop goes straight back to reading. The stream entry stays *pending*
throughout — which is the property that makes the deferral survive a restart:
whatever was mid-wait is redelivered rather than forgotten.

**Exactly-once by primary key, the same way triage does it.** `evidence_id` is
`uuid5(NAMESPACE, message_id)`, so a redelivered entry tries to insert a row
that already exists and Postgres refuses. Uploads are idempotent for free: the
keys are derived from the incident id, so a re-run overwrites rather than
accumulating.
"""

from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone

import redis.asyncio as aioredis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import correlation_scope
from app.db.session import SessionLocal
from app.evidence.extractor import ExtractionResult, add_preview, extract, persist
from app.evidence.faces import FaceBlurrer, build_face_blurrer
from app.evidence.preserve import preserve_if_case
from app.evidence.requests import GROUP, STREAM, ExtractionRequest
from app.evidence.storage import ObjectStore
from app.pipeline.evidence_buffer import EvidenceBuffer

log = logging.getLogger(__name__)

#: Distinct from the incident namespace. Both derive a uuid5 from a stream
#: message id, and those ids are only unique *within* a stream — one namespace
#: shared between two streams would eventually collide two unrelated entries.
EVIDENCE_NAMESPACE = uuid.UUID("b41d8c0e-5a77-4b2e-9d31-7c4f6e2a83d5")

BLOCK_MS = 5_000

#: How many clips may be encoded at once. x264 and JPEG decode both release the
#: GIL, so unbounded concurrency here would take real cores away from detection
#: on a host that has none spare (drift item D40).
MAX_CONCURRENT_EXTRACTIONS = 2


def evidence_id_for(message_id: str) -> uuid.UUID:
    """The evidence row a given stream entry creates — the same one, every time."""
    return uuid.uuid5(EVIDENCE_NAMESPACE, message_id)


def _as_str(value) -> str:
    return value.decode() if isinstance(value, bytes) else str(value)


#: Distinguishes "no blurrer was supplied, build the default" from "there is
#: deliberately no blurrer". **`None` cannot do both**, and it is `None` that
#: carries the privacy meaning: `build_face_blurrer()` returns it when the model
#: is missing, and every caller treats that as *write nothing public*. A
#: constructor reading `None` as "build one" makes that state impossible to pass
#: in — which is how a test asserting the no-blur rule came to exercise a real
#: blurrer instead, passing locally (no model on that path) and failing in the
#: container.
DEFAULT_BLURRER = object()


class EvidenceConsumer:
    """Reads `evidence`, cuts the window out of M02's buffers, stores the result."""

    def __init__(
        self,
        redis: aioredis.Redis,
        buffers: Callable[[uuid.UUID], EvidenceBuffer | None],
        *,
        store: ObjectStore | None = None,
        blurrer=DEFAULT_BLURRER,
        consumer_name: str | None = None,
        session_factory: Callable[[], AsyncSession] | None = None,
    ) -> None:
        self._redis = redis
        self._buffers = buffers
        self._store = store or ObjectStore()
        # Built once and shared: the graph load is not free, and YuNet's
        # `setInputSize` makes one detector reusable across frame sizes.
        # `None` is a real, handled state — see `app/evidence/faces.py`.
        self._blurrer = build_face_blurrer() if blurrer is DEFAULT_BLURRER else blurrer
        self._name = consumer_name or f"evidence-{os.getpid()}"
        self._session_factory = session_factory or SessionLocal
        self._stopping = asyncio.Event()
        self._gate = asyncio.Semaphore(MAX_CONCURRENT_EXTRACTIONS)
        #: Entries this process is waiting on. `XAUTOCLAIM` would otherwise
        #: hand a request back to us mid-deferral and we would extract it twice.
        self._in_flight: set[str] = set()
        self._tasks: set[asyncio.Task] = set()

    @property
    def blurrer(self) -> FaceBlurrer | None:
        """Shared with the missed-detection consumer.

        One graph per process: `FaceBlurrer` holds a loaded ONNX session and
        `setInputSize` makes a single instance reusable across frame sizes, so a
        second would cost memory and buy nothing. `None` is a real state and
        propagates as one — see `app/evidence/faces.py`.
        """
        return self._blurrer

    # ── lifecycle ─────────────────────────────────────────────────────────────

    async def ensure_group(self) -> None:
        try:
            await self._redis.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
            log.info("created consumer group %s on %s", GROUP, STREAM)
        except aioredis.ResponseError as err:
            if "BUSYGROUP" not in str(err):
                raise

    def stop(self) -> None:
        self._stopping.set()

    @property
    def reclaim_after_ms(self) -> int:
        """An entry pending longer than this belongs to a process that died.

        **Generously longer than the deferral.** A request legitimately sits
        pending for the whole post-roll plus however long the encode takes; a
        reclaim window shorter than that would declare healthy work abandoned
        and extract every clip twice.
        """
        return int((settings.EVIDENCE_EXTRACT_DELAY_SECONDS + 120) * 1000)

    async def run(self) -> None:
        await self.ensure_group()
        try:
            await asyncio.to_thread(self._store.ensure_bucket)
        except Exception:
            # A missing bucket fails every upload, but it fails them one at a
            # time with a message that says so. Refusing to start would take the
            # pipeline down with it, and detection does not depend on this.
            log.exception("could not verify the evidence bucket; uploads may fail")

        try:
            await asyncio.to_thread(self._store.ensure_lifecycle)
        except Exception:
            # FR-M05-08 is a SHOULD and a storage policy: failing to set it
            # costs disk over months, not evidence today. Never a reason to
            # refuse to start.
            log.exception("could not set the evidence retention lifecycle (FR-M05-08)")

        log.info("evidence consumer %s reading %s", self._name, STREAM)
        while not self._stopping.is_set():
            try:
                await self._reclaim_abandoned()
                await self._read_batch()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("evidence loop error; retrying")
                await asyncio.sleep(1.0)

        await self._drain()
        log.info("evidence consumer %s stopped", self._name)

    async def _drain(self) -> None:
        """Let extractions in progress finish before the process goes away.

        They are seconds of work holding frames that exist nowhere else — a
        cancelled one loses that incident's evidence permanently, because the
        redelivery after restart meets an empty buffer.
        """
        if not self._tasks:
            return
        log.info("waiting for %d extraction(s) to finish", len(self._tasks))
        await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    # ── reading ───────────────────────────────────────────────────────────────

    async def _read_batch(self) -> int:
        response = await self._redis.xreadgroup(
            GROUP, self._name, {STREAM: ">"}, count=16, block=BLOCK_MS
        )
        handled = 0
        for _stream, entries in response or []:
            for message_id, fields in entries:
                self._spawn(_as_str(message_id), fields)
                handled += 1
        return handled

    async def _reclaim_abandoned(self) -> int:
        cursor = "0-0"
        reclaimed = 0
        while True:
            result = await self._redis.xautoclaim(
                STREAM,
                GROUP,
                self._name,
                min_idle_time=self.reclaim_after_ms,
                start_id=cursor,
                count=16,
            )
            next_cursor, entries = _as_str(result[0]), result[1]
            for message_id, fields in entries:
                mid = _as_str(message_id)
                if mid in self._in_flight:
                    continue
                log.warning("reclaiming abandoned evidence request %s", mid)
                self._spawn(mid, fields)
                reclaimed += 1
            if next_cursor in ("0-0", "") or not entries:
                break
            cursor = next_cursor
        return reclaimed

    def _spawn(self, message_id: str, fields: dict) -> None:
        if message_id in self._in_flight:
            return
        self._in_flight.add(message_id)
        task = asyncio.create_task(self.handle(message_id, fields), name=f"evidence-{message_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # ── the work ──────────────────────────────────────────────────────────────

    async def handle(self, message_id: str, fields: dict) -> None:
        """Wait out the post-roll, cut the clip, write the row, acknowledge.

        **What acknowledges and what does not, following triage's policy.** An
        entry is acked when a retry could never succeed — an undecodable
        request, a camera this process does not run, a constraint violation —
        because retrying those forever would block every later incident's
        evidence behind one bad message.

        Anything else leaves the entry **pending**, which is what makes MinIO
        being briefly unreachable a delay rather than an incident with no clip:
        the reclaim pass picks it up, the uploads overwrite the same keys, and
        the row's id is derived from this message so the insert is idempotent.
        The cost of being wrong in this direction is a retry; the cost of being
        wrong in the other is evidence that silently never existed.
        """
        try:
            request = ExtractionRequest.from_fields(fields)
        except Exception:
            log.exception("undecodable evidence request %s; acknowledging", message_id)
            await self._ack(message_id)
            return

        # **NFR-OBS-2's evidence hop.** Everything below — the wait, the cut,
        # the blur, the two uploads and the row — now logs under the id of the
        # frame batch that caused the incident, in a different process from the
        # one that minted it.
        with correlation_scope(request.correlation_id):
            await self._extract(request, message_id)

    async def _extract(self, request: ExtractionRequest, message_id: str) -> None:
        try:
            await self._wait_for(request)

            buffer = self._buffers(request.camera_id)
            if buffer is None:
                # This process does not run that camera. Today there is exactly
                # one pipeline process, so this means the camera was
                # deactivated between the incident and the post-roll; if the
                # pipeline is ever sharded, this is the line that has to become
                # "leave it for the process that does".
                log.error(
                    "incident %s: no buffer for camera %s; no evidence will be stored",
                    request.incident_id,
                    request.camera_id,
                )
                await self._ack(message_id)
                return

            if request.stills_only:
                # Three small JPEGs, not an encode: they must not queue behind the
                # clips, or the first look arrives with the last of them.
                result = await extract(request, buffer, self._store, blurrer=self._blurrer)
            else:
                async with self._gate:
                    # Measured *after* the semaphore, which is the point: the gap
                    # between this request becoming due and the work starting is
                    # time spent queued behind other extractions. That is FR-M05-07's
                    # "burst load", and it is the only place in the system that
                    # knows it.
                    lateness = (datetime.now(timezone.utc) - request.not_before).total_seconds()
                    result = await extract(
                        request, buffer, self._store, blurrer=self._blurrer, lateness=lateness
                    )

            await self._record(message_id, request, result)
            log.info(
                "incident %s: evidence stored in %.1f s — %d buffered frames, "
                "%d in the clip, %d keyframes; %s, %d face(s) blurred%s",
                request.incident_id,
                result.elapsed,
                result.source_frames,
                result.clip_frames,
                len(result.keyframe_keys),
                "public copy written" if result.is_blurred else "RESTRICTED ONLY",
                result.faces_blurred,
                ("" if not result.is_partial else " [PARTIAL]")
                + ("" if not result.degraded else " [DEGRADED]"),
            )

            if request.stills_only and settings.EVIDENCE_PREVIEW_ENABLED:
                # The stills are recorded; now the instant preview clip, as the
                # incident's next row. It must not hold the stills back, so it
                # comes after them. A failure here costs the preview only.
                started = time.monotonic()
                if await add_preview(request, buffer, self._store, self._blurrer, result):
                    await self._record(f"{message_id}#preview", request, result)
                    log.info(
                        "incident %s: instant preview clip in %.1f s, %d frames, %d face(s) blurred",
                        request.incident_id,
                        time.monotonic() - started,
                        result.clip_frames,
                        result.faces_blurred,
                    )
        except asyncio.CancelledError:
            # Do *not* ack: the entry stays pending and is reclaimed after the
            # restart. It will probably find an empty buffer, but a request that
            # is retried and fails honestly beats one that was silently dropped.
            self._in_flight.discard(message_id)
            raise
        except Exception:
            # Deliberately not acked — see the docstring. Dropped from
            # `_in_flight` so the reclaim pass can take it up again.
            log.exception(
                "incident %s: evidence extraction failed; leaving it pending for retry",
                request.incident_id,
            )
            self._in_flight.discard(message_id)
            return

        await self._ack(message_id)

    async def _wait_for(self, request: ExtractionRequest) -> None:
        """Sleep until `not_before`. FR-M05-01b's post-roll.

        **Capped.** `not_before` is a timestamp written by another process, and
        a clock that disagrees — or a corrupted payload — would otherwise wedge
        this task for as long as the skew, holding the stream entry pending and
        the extraction slot with it. Waiting the configured delay and then
        cutting is the right failure: the clip may be early, and there is one.
        """
        cap = settings.EVIDENCE_EXTRACT_DELAY_SECONDS * 2
        delay = (request.not_before - datetime.now(timezone.utc)).total_seconds()
        if delay > cap:
            log.warning(
                "incident %s: post-roll of %.0f s is beyond the %.0f s cap; clocks disagree",
                request.incident_id,
                delay,
                cap,
            )
            delay = cap
        if delay > 0:
            await asyncio.sleep(delay)

    async def _record(
        self, message_id: str, request: ExtractionRequest, result: ExtractionResult
    ) -> None:
        """Write the evidence row, or notice that it was already written.

        **A row is written even when nothing was captured.** An incident with no
        evidence row is indistinguishable from one whose extraction never ran,
        and "we looked and there was no footage" is a different thing to tell a
        reviewer than silence.
        """
        try:
            async with self._session_factory() as db:
                record = await persist(db, request, result, evidence_id=evidence_id_for(message_id))
                await db.commit()
                # An operator may have verified the incident while this was being
                # cut: a case keeps its evidence (see `preserve.py`). A failure here
                # must not undo the row that was just written.
                try:
                    if await preserve_if_case(db, self._store, record):
                        await db.commit()
                except Exception:
                    log.exception(
                        "incident %s: evidence written but not added to the case folder",
                        request.incident_id,
                    )
                    await db.rollback()
        except IntegrityError as err:
            if _is_duplicate(err):
                log.info("evidence request %s already produced a row; acknowledging", message_id)
                return
            # Some other constraint — most plausibly the incident having been
            # deleted while the post-roll ran. A retry cannot make the row
            # insertable, so this is dropped rather than looped.
            log.exception("evidence request %s violates a constraint; dropping", message_id)

    async def _ack(self, message_id: str) -> None:
        self._in_flight.discard(message_id)
        try:
            await self._redis.xack(STREAM, GROUP, message_id)
        except Exception:
            log.exception("could not acknowledge evidence request %s", message_id)


def _is_duplicate(err: IntegrityError) -> bool:
    """SQLSTATE 23505 — this exact stream entry has been handled before."""
    orig = getattr(err, "orig", None)
    code = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    return code == "23505"

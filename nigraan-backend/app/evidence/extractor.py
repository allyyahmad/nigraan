"""One request, one clip, one row — FR-M05-01/01a/01b/02/06, task 4.4.

The orchestration: cut the window out of M02's buffer, resample it, encode it,
upload it, and record where it went.

**Everything written here is restricted, and that is the point.** Face blur is
task 4.5. Until it lands there is no blurred copy, so writing this clip where an
operator could be handed it would put unblurred footage behind a presigned URL
and call it the public artefact — a privacy regression that the next task would
silently inherit, because `EvidenceRecord.is_blurred` **defaults to True**. So
the clip and the keyframes both go under the restricted prefix, `is_blurred` is
written as `False`, and `ObjectStore.presign` refuses restricted keys outright.
The invariant is checkable rather than remembered: an unblurred record has no
presignable object anywhere in it. Task 4.5 blurs the original, writes the
public copies, and flips the flag.

**A clip that is short is not a clip that is wrong.** The buffer may not span
the whole window — the camera reconnected, the pipeline restarted, the incident
arrived faster than the buffer filled. `is_partial` records that, and it is the
difference between a reviewer reading a clip as the whole event and reading it
as what survived.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.evidence import clip as clipper
from app.evidence import storage
from app.evidence.requests import ExtractionRequest
from app.evidence.storage import ObjectStore
from app.models.evidence import EvidenceRecord
from app.pipeline.evidence_buffer import BufferedFrame, EvidenceBuffer

log = logging.getLogger(__name__)

#: FR-M05-02, fixed by the requirement: approach, act, aftermath.
KEYFRAME_OFFSETS: tuple[float, ...] = (-10.0, 0.0, 10.0)

#: FR-M05-06's budget, measured from the moment the post-roll elapses.
EXTRACTION_BUDGET_SECONDS = 10.0


@dataclass(slots=True)
class ExtractionResult:
    """What was produced, and what it cost. Logged, and asserted against."""

    incident_id: uuid.UUID
    clip_key: str | None = None
    keyframe_keys: list[str] = field(default_factory=list)
    is_partial: bool = False
    source_frames: int = 0
    clip_frames: int = 0
    clip_bytes: int = 0
    elapsed: float = 0.0

    @property
    def empty(self) -> bool:
        return self.clip_key is None and not self.keyframe_keys


async def extract(
    request: ExtractionRequest,
    buffer: EvidenceBuffer,
    store: ObjectStore,
    *,
    pre_seconds: float | None = None,
    post_seconds: float | None = None,
) -> ExtractionResult:
    """Cut, encode and upload. Returns what was written; raises only on bugs.

    The blocking work — JPEG decode, x264, three HTTPS uploads — goes through
    `asyncio.to_thread`, because this runs inside the pipeline process and the
    event loop it would otherwise hold is the one every camera's frames arrive
    on.
    """
    started = time.monotonic()
    pre = settings.EVIDENCE_PRE_SECONDS if pre_seconds is None else pre_seconds
    post = settings.EVIDENCE_POST_SECONDS if post_seconds is None else post_seconds

    window_start = request.onset - timedelta(seconds=pre)
    window_end = request.onset + timedelta(seconds=post)

    # `lead=True`: the frame that was on screen when the window opened belongs
    # to rendering it. See `EvidenceBuffer.window` — without it the clip loses
    # its opening seconds, which are the pre-roll.
    frames = buffer.window(window_start, window_end, lead=True)
    result = ExtractionResult(incident_id=request.incident_id, source_frames=len(frames))
    if not frames:
        log.warning(
            "incident %s: nothing buffered for %s … %s (buffer holds %s … %s)",
            request.incident_id,
            window_start.isoformat(timespec="seconds"),
            window_end.isoformat(timespec="seconds"),
            buffer.oldest,
            buffer.newest,
        )
        result.is_partial = True
        result.elapsed = time.monotonic() - started
        return result

    result.is_partial = not buffer.covers(window_start, window_end)

    clip = await _encode_and_store(request, frames, window_start, window_end, store)
    if clip is not None:
        result.clip_key, result.clip_bytes, result.clip_frames = clip
        # **A second reason to be partial, independent of coverage.** The buffer
        # can span the window and the clip still come out short — frames that
        # would not decode, or a gap `resample` could not fill. A reviewer must
        # not read a clip that is seconds shorter than it claims as the whole
        # event, so the shortfall is recorded rather than inferred from the
        # buffer's extent alone.
        expected = clipper.expected_slots(window_start, window_end)
        if result.clip_frames < expected * 0.95:
            log.warning(
                "incident %s: clip is %d frames against %d slots — %.0f%% of the window",
                request.incident_id,
                result.clip_frames,
                expected,
                100 * result.clip_frames / expected,
            )
            result.is_partial = True
    result.keyframe_keys = await _keyframes_and_store(request, frames, store)

    result.elapsed = time.monotonic() - started
    if result.elapsed > EXTRACTION_BUDGET_SECONDS:
        # FR-M05-06. Logged rather than raised: a slow clip is still evidence,
        # and the number is what tells us whether the budget is being met on
        # the hardware this actually runs on.
        log.warning(
            "incident %s: extraction took %.1f s, over FR-M05-06's %.0f s budget",
            request.incident_id,
            result.elapsed,
            EXTRACTION_BUDGET_SECONDS,
        )
    return result


async def _encode_and_store(
    request: ExtractionRequest,
    frames: list[BufferedFrame],
    window_start: datetime,
    window_end: datetime,
    store: ObjectStore,
) -> tuple[str, int, int] | None:
    """Returns `(key, bytes, frames)`, or `None` if nothing could be written.

    The frame count comes back from here rather than being recomputed by the
    caller: it is the length of the grid that was *actually encoded*, and a
    second `resample` outside the thread would be both duplicated work and a
    number that could disagree with the file.
    """

    def work() -> tuple[str, int, int] | None:
        grid = clipper.resample(frames, window_start, window_end)
        try:
            # Streamed, not materialised: `clipper.decoded` yields one frame at
            # a time and decodes each distinct one once.
            payload, written = clipper.encode_h264(clipper.decoded(grid))
        except ValueError:
            return None
        key = storage.original_clip_key(request.incident_id)
        store.put(key, payload, storage.CLIP_CONTENT_TYPE)
        return key, len(payload), written

    try:
        outcome = await asyncio.to_thread(work)
    except Exception:
        # An incident with keyframes and no clip is worth more than an incident
        # with neither, so a failed encode must not take the stills down with
        # it. The exception is logged in full; the consumer still writes a row.
        log.exception("incident %s: clip encode/upload failed", request.incident_id)
        return None

    if outcome is None:
        log.warning("incident %s: nothing in the window could be decoded", request.incident_id)
        return None
    key, size, count = outcome
    log.info(
        "incident %s: clip %s — %d frames, %.0f KB", request.incident_id, key, count, size / 1024
    )
    return outcome


async def _keyframes_and_store(
    request: ExtractionRequest, frames: list[BufferedFrame], store: ObjectStore
) -> list[str]:
    """FR-M05-02's three stills, each captioned with where it sits.

    **The box is from the detection frame, and the caption says so.** A person
    walking through the scene is somewhere else ten seconds earlier, so drawing
    the detection box on the approach frame without a caption would point a
    reviewer at empty ground and look like a tracking failure.
    """

    def work() -> list[str]:
        keys: list[str] = []
        for index, moment in enumerate(clipper.keyframe_moments(request.onset, KEYFRAME_OFFSETS)):
            frame = clipper.nearest(frames, moment)
            if frame is None:
                continue
            image = clipper.decode(frame)
            if image is None:
                continue
            offset = KEYFRAME_OFFSETS[index]
            drift = (frame.captured_at - moment).total_seconds()
            label = f"{_offset_label(offset)}  {frame.captured_at:%H:%M:%S} UTC"
            if abs(drift) > 1.0:
                # The nearest frame can be seconds away at the edge of the
                # window. Saying so beats presenting it as the instant asked
                # for.
                label += f"  (nearest {drift:+.0f}s)"
            payload = clipper.encode_jpeg(clipper.draw_overlay(image, request.bbox, label))
            if payload is None:
                continue
            keys.append(
                store.put(
                    storage.restricted_keyframe_key(request.incident_id, index),
                    payload,
                    storage.KEYFRAME_CONTENT_TYPE,
                )
            )
        return keys

    try:
        return await asyncio.to_thread(work)
    except Exception:
        log.exception("incident %s: keyframe extraction failed", request.incident_id)
        return []


def _offset_label(offset: float) -> str:
    if offset == 0:
        return "onset"
    return f"onset {offset:+.0f}s"


async def persist(
    db: AsyncSession,
    request: ExtractionRequest,
    result: ExtractionResult,
    *,
    evidence_id: uuid.UUID | None = None,
) -> EvidenceRecord:
    """Write the row that points at what was stored.

    `clip_url` stays `None` and `is_blurred` is written `False`: see the module
    note. The original's expiry is set now rather than derived later, because
    FR-M05-04b's shorter retention is a promise about *this* object and a policy
    computed at sweep time can be edited in one place and not the other.

    `evidence_id` is supplied by the consumer, derived from the stream message
    id — it is the idempotency key, so it has to be set before the insert rather
    than defaulted to a fresh uuid4 and corrected afterwards.
    """
    record = EvidenceRecord(
        incident_id=request.incident_id,
        clip_url=None,
        keyframe_urls=result.keyframe_keys or None,
        original_clip_url=result.clip_key,
        original_expires_at=datetime.now(timezone.utc)
        + timedelta(days=settings.EVIDENCE_ORIGINAL_RETENTION_DAYS),
        event_onset_time=request.onset,
        is_blurred=False,
        is_partial=result.is_partial,
    )
    if evidence_id is not None:
        record.evidence_id = evidence_id
    db.add(record)
    return record

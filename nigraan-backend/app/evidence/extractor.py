"""One request, one clip, one row — FR-M05-01/01a/01b/02/06, task 4.4.

The orchestration: cut the window out of M02's buffer, resample it, encode it,
upload it, and record where it went.

**Two copies, and the public one only exists if it was really blurred.** The
original goes to the restricted prefix always (FR-M05-04a). The operator-facing
copy is written *only* when a face blurrer was supplied and the blurred encode
succeeded — and `is_blurred`, `clip_url` and `keyframe_urls` are set from what
was actually written rather than from intent. With no blurrer the behaviour is
exactly task 4.4's: restricted prefix, `is_blurred = False`, nothing
presignable.

The invariant is checkable rather than remembered, and it is checked: **an
unblurred record has no presignable object anywhere in it.** That is what makes
a missing model file cost a feature instead of a privacy guarantee — see
`app/evidence/faces.py`, which returns `None` rather than a stub that finds no
faces, because a stub would blur nothing and let this module call the result
public.

**The clip is encoded twice, and there is no way around it.** Blurred and
unblurred are different pixels. Detection, though, runs once: the second pass
reuses `clipper.decoded`'s one-entry cache so a frame held across several slots
is detected and blurred once, not once per slot.

**A clip that is short is not a clip that is wrong.** The buffer may not span
the whole window — the camera reconnected, the pipeline restarted, the incident
arrived faster than the buffer filled. `is_partial` records that, and it is the
difference between a reviewer reading a clip as the whole event and reading it
as what survived.
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.evidence import clip as clipper
from app.evidence import storage
from app.evidence.faces import FaceBlurrer
from app.evidence.requests import ExtractionRequest
from app.evidence.storage import ObjectStore
from app.models.evidence import EvidenceRecord
from app.pipeline.background import run_in_background
from app.pipeline.evidence_buffer import BufferedFrame, EvidenceBuffer

log = logging.getLogger(__name__)

#: FR-M05-02, fixed by the requirement: approach, act, aftermath.
KEYFRAME_OFFSETS: tuple[float, ...] = (-10.0, 0.0, 10.0)

#: FR-M05-06's budget, measured from the moment the post-roll elapses.
EXTRACTION_BUDGET_SECONDS = settings.EVIDENCE_EXTRACTION_BUDGET_SECONDS


@dataclass(slots=True)
class ExtractionResult:
    """What was produced, and what it cost. Logged, and asserted against."""

    incident_id: uuid.UUID
    clip_key: str | None = None
    keyframe_keys: list[str] = field(default_factory=list)
    #: The operator-facing copies. Non-empty only if a blur actually ran.
    public_clip_key: str | None = None
    public_keyframe_keys: list[str] = field(default_factory=list)
    #: How many face boxes were blurred, and over how many distinct frames.
    faces_blurred: int = 0
    frames_scanned: int = 0
    is_partial: bool = False
    #: FR-M05-07 fired: something the requirement allows to be dropped, was.
    #: Distinct from `is_partial`, which says the *footage* is incomplete —
    #: this says the system chose to do less because it was behind.
    degraded: bool = False
    source_frames: int = 0
    clip_frames: int = 0
    clip_bytes: int = 0
    elapsed: float = 0.0

    @property
    def empty(self) -> bool:
        return self.clip_key is None and not self.keyframe_keys

    @property
    def is_blurred(self) -> bool:
        """Whether an operator-facing copy exists — the flag on the row.

        Derived from what was written, never from whether a blurrer was passed
        in. A blurrer that was handed over and then failed to encode must not
        leave a record claiming a blurred copy that is not there.
        """
        return self.public_clip_key is not None or bool(self.public_keyframe_keys)


async def extract(
    request: ExtractionRequest,
    buffer: EvidenceBuffer,
    store: ObjectStore,
    *,
    blurrer: FaceBlurrer | None = None,
    lateness: float = 0.0,
    pre_seconds: float | None = None,
    post_seconds: float | None = None,
) -> ExtractionResult:
    """Cut, encode and upload. Returns what was written; raises only on bugs.

    The blocking work — JPEG decode, x264, three HTTPS uploads — goes through
    `asyncio.to_thread`, because this runs inside the pipeline process and the
    event loop it would otherwise hold is the one every camera's frames arrive
    on.

    **`lateness` is measured by the caller, and that is deliberate.** It is how
    far behind schedule this request already was when the work began, and it
    drives FR-M05-07's degradation. Reading the clock here instead would fold
    two different situations into one number: a request queued behind other
    extractions (burst load, which is what the requirement is about) and a
    request redelivered hours later after a restart. The consumer knows which
    it is holding; this function should not have to guess.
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

    # -- FR-M05-07: the stills first, because they are the affordable half -----
    #
    # Three decodes and three JPEGs, under a second. The clip is two x264 passes
    # over 201 frames and has been measured at 33 s on this host. Doing the
    # cheap artefact first means a request that runs out of budget still leaves
    # the operator something to look at, which is the whole of FR-M05-07.
    stills = await _keyframes_and_store(request, frames, store, blurrer)
    result.keyframe_keys = stills.original_keys
    result.public_keyframe_keys = stills.public_keys
    result.faces_blurred += stills.faces

    if request.stills_only:
        # The quick first look: the stills are the whole job. The post-roll has not
        # happened, so the "aftermath" still is the latest frame, captioned with how
        # far it is from the moment asked for, and the row is marked partial.
        result.is_partial = True
        result.elapsed = time.monotonic() - started
        return result

    if lateness > EXTRACTION_BUDGET_SECONDS:
        # **Lateness, not this clip's own duration, is what "burst load" means.**
        # One slow clip on an idle system is not burst load and must still
        # produce a clip — measuring elapsed-so-far instead would degrade every
        # extraction on a slow host, which is the opposite of graceful.
        result.is_partial = True
        result.degraded = True
        log.warning(
            "incident %s: %.0f s behind schedule — keyframes only, no clip (FR-M05-07)",
            request.incident_id,
            lateness,
        )
    else:
        clip = await _encode_and_store(
            request, frames, window_start, window_end, store, blurrer, started
        )
        if clip is not None:
            result.clip_key = clip.original_key
            result.clip_bytes = clip.size
            result.clip_frames = clip.frames
            result.public_clip_key = clip.public_key
            result.faces_blurred += clip.faces
            result.frames_scanned += clip.scanned
            result.degraded = clip.public_skipped
            # **A second reason to be partial, independent of coverage.** The
            # buffer can span the window and the clip still come out short —
            # frames that would not decode, or a gap `resample` could not fill.
            # A reviewer must not read a clip that is seconds shorter than it
            # claims as the whole event, so the shortfall is recorded rather
            # than inferred from the buffer's extent alone.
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

    if blurrer is not None and not result.is_blurred and not result.empty:
        # Something was stored and none of it is presentable. Worth saying
        # plainly: the row will read `is_blurred = False` and the operator will
        # have no clip, which looks identical to "the blur was never built".
        log.error(
            "incident %s: a blurrer was configured and no public copy was produced — "
            "evidence stays restricted",
            request.incident_id,
        )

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


@dataclass(slots=True)
class _ClipOutcome:
    """What one clip cost and where both copies went."""

    original_key: str
    size: int
    frames: int
    public_key: str | None = None
    faces: int = 0
    scanned: int = 0
    public_skipped: bool = False


def _blurred(images, blurrer: FaceBlurrer, tally: _ClipOutcome):
    """Blur a decoded stream, detecting each distinct frame exactly once.

    `clipper.decoded` yields the *same array object* for every slot a frame is
    held across, so identity says when the work has already been done. Without
    this a sparse buffer pays for detection 201 times to cover 45 frames — and
    detection is the expensive half.
    """
    previous = None
    output = None
    for image in images:
        if image is not previous:
            previous = image
            output, found = blurrer.apply(image)
            tally.faces += found
            tally.scanned += 1
        yield output


async def add_preview(
    request: ExtractionRequest,
    buffer: EvidenceBuffer,
    store: ObjectStore,
    blurrer: FaceBlurrer | None,
    result: ExtractionResult,
) -> bool:
    """Give a stills-only result its instant preview clip. True if one was stored.

    **A second step, after the stills row is written.** Blurring a few dozen frames
    takes seconds on a busy host; the stills take well under one. Doing both before
    writing the row would hold the stills back for the preview, so the consumer
    records the stills first and calls this afterwards.

    Reads the buffer again, up to now: a few seconds have passed since the stills.
    """
    if blurrer is None:
        return False
    start = request.onset - timedelta(seconds=settings.EVIDENCE_PREVIEW_PRE_SECONDS)
    frames = buffer.window(start, datetime.now(timezone.utc), lead=True)
    if not frames:
        return False
    await _preview_clip(request, frames, store, blurrer, result)
    return result.public_clip_key is not None


async def _preview_clip(
    request: ExtractionRequest,
    frames: list[BufferedFrame],
    store: ObjectStore,
    blurrer: FaceBlurrer,
    result: ExtractionResult,
) -> None:
    """The instant video: the seconds around the onset that are already buffered.

    **Why it exists.** The full clip waits for the post-roll and then runs two
    encodes, so it lands a minute after the alert. An operator decides in ten
    seconds; the point of the system is the response time. This cuts a short clip
    from what the buffer holds *now*: `EVIDENCE_PREVIEW_PRE_SECONDS` before the
    onset up to the newest frame, at `EVIDENCE_PREVIEW_FPS`.

    **Blurred copy only.** No original is written here (the full clip writes it),
    so a preview never exists without its blur: with no blurrer this is not called.
    The row then has a clip and no original, which is how the API tells a preview
    from the full clip (`clip_is_preview`).

    **Same key as the full clip.** The full clip overwrites this object, so the
    storage holds one clip per incident and nothing is left to clean up.

    **Failure costs only the preview.** The stills are already stored.
    """
    start = request.onset - timedelta(seconds=settings.EVIDENCE_PREVIEW_PRE_SECONDS)
    end = frames[-1].captured_at

    def work() -> tuple[bytes, int, int] | None:
        fps = settings.EVIDENCE_PREVIEW_FPS
        grid = clipper.resample(frames, start, end, fps)
        tally = _ClipOutcome(original_key="", size=0, frames=0)
        try:
            payload, written = clipper.encode_h264(
                _blurred(clipper.decoded(grid), blurrer, tally), fps
            )
        except ValueError:
            return None
        return payload, written, tally.faces

    try:
        outcome = await run_in_background(work)
    except Exception:
        log.exception("incident %s: preview clip failed; the stills stand", request.incident_id)
        return
    if outcome is None:
        return
    payload, written, faces = outcome
    key = storage.clip_key(request.incident_id)
    try:
        await run_in_background(lambda: store.put(key, payload, storage.CLIP_CONTENT_TYPE))
    except Exception:
        log.exception("incident %s: preview clip could not be stored", request.incident_id)
        return
    result.public_clip_key = key
    result.clip_frames = written
    result.clip_bytes = len(payload)
    result.faces_blurred += faces


async def _encode_and_store(
    request: ExtractionRequest,
    frames: list[BufferedFrame],
    window_start: datetime,
    window_end: datetime,
    store: ObjectStore,
    blurrer: FaceBlurrer | None,
    started: float,
) -> _ClipOutcome | None:
    """Encode and upload the original, then the blurred copy if one can be made.

    The frame count comes back from here rather than being recomputed by the
    caller: it is the length of the grid that was *actually encoded*, and a
    second `resample` outside the thread would be both duplicated work and a
    number that could disagree with the file.

    **A failed blur costs the public copy and nothing else.** The original is
    already stored by then, so the incident keeps its evidence and the row
    simply reads `is_blurred = False` — the same state as a deployment with no
    model file, which is a state the rest of the system already handles.
    """

    def work() -> _ClipOutcome | None:
        grid = clipper.resample(frames, window_start, window_end)
        try:
            payload, written = clipper.encode_h264(clipper.decoded(grid))
        except ValueError:
            return None
        original_key = storage.original_clip_key(request.incident_id)
        store.put(original_key, payload, storage.CLIP_CONTENT_TYPE)
        outcome = _ClipOutcome(original_key=original_key, size=len(payload), frames=written)
        if blurrer is None:
            return outcome

        if time.monotonic() - started > EXTRACTION_BUDGET_SECONDS:
            # The original is stored and the blurred stills are already public.
            # A second full encode from here buys a nicer artefact at the cost
            # of the next incident's, so FR-M05-07 says stop.
            log.warning(
                "incident %s: over budget after the original — skipping the blurred clip "
                "(FR-M05-07); the stills are public",
                request.incident_id,
            )
            outcome.public_skipped = True
            return outcome

        # Second pass. Decoding again is the cheap half and it keeps the two
        # encoders from having to run in lockstep; detection is not repeated,
        # because `_blurred` skips frames it has already seen.
        try:
            public_payload, _ = clipper.encode_h264(
                _blurred(clipper.decoded(grid), blurrer, outcome)
            )
        except Exception:
            log.exception(
                "incident %s: blurred clip failed; original is stored", request.incident_id
            )
            return outcome
        public_key = storage.clip_key(request.incident_id)
        store.put(public_key, public_payload, storage.CLIP_CONTENT_TYPE)
        outcome.public_key = public_key
        return outcome

    try:
        # Below Tier-2's priority (D72): a clip can wait a second, a detection cannot.
        outcome = await run_in_background(work)
    except Exception:
        # An incident with keyframes and no clip is worth more than an incident
        # with neither, so a failed encode must not take the stills down with
        # it. The exception is logged in full; the consumer still writes a row.
        log.exception("incident %s: clip encode/upload failed", request.incident_id)
        return None

    if outcome is None:
        log.warning("incident %s: nothing in the window could be decoded", request.incident_id)
        return None
    log.info(
        "incident %s: clip %s — %d frames, %.0f KB; public %s, %d face(s) over %d frame(s)",
        request.incident_id,
        outcome.original_key,
        outcome.frames,
        outcome.size / 1024,
        outcome.public_key or "none",
        outcome.faces,
        outcome.scanned,
    )
    return outcome


@dataclass(slots=True)
class _StillsOutcome:
    original_keys: list[str] = field(default_factory=list)
    public_keys: list[str] = field(default_factory=list)
    faces: int = 0


async def _keyframes_and_store(
    request: ExtractionRequest,
    frames: list[BufferedFrame],
    store: ObjectStore,
    blurrer: FaceBlurrer | None,
) -> _StillsOutcome:
    """FR-M05-02's three stills, each captioned with where it sits.

    **The box is from the detection frame, and the caption says so.** A person
    walking through the scene is somewhere else ten seconds earlier, so drawing
    the detection box on the approach frame without a caption would point a
    reviewer at empty ground and look like a tracking failure.

    **Blur, then caption.** The overlay is written after the faces are
    destroyed, so the timestamp stays legible — captioning first would hand the
    blur a frame with text baked into it and smear whatever the box overlapped.
    """

    def work() -> _StillsOutcome:
        out = _StillsOutcome()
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
            out.original_keys.append(
                store.put(
                    storage.restricted_keyframe_key(request.incident_id, index),
                    payload,
                    storage.KEYFRAME_CONTENT_TYPE,
                )
            )
            if blurrer is None:
                continue
            try:
                blurred, found = blurrer.apply(image)
                public = clipper.encode_jpeg(clipper.draw_overlay(blurred, request.bbox, label))
            except Exception:
                log.exception(
                    "incident %s: keyframe %d could not be blurred", request.incident_id, index
                )
                continue
            if public is None:
                continue
            out.faces += found
            out.public_keys.append(
                store.put(
                    storage.keyframe_key(request.incident_id, index),
                    public,
                    storage.KEYFRAME_CONTENT_TYPE,
                )
            )
        return out

    try:
        return await run_in_background(work)
    except Exception:
        log.exception("incident %s: keyframe extraction failed", request.incident_id)
        return _StillsOutcome()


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

    `clip_url` and `is_blurred` come from what was actually written — see
    `ExtractionResult.is_blurred`. With no blurrer, or a blur that failed, this
    is exactly task 4.4's row: everything restricted, nothing presignable. The
    original's expiry is set now rather than derived later, because
    FR-M05-04b's shorter retention is a promise about *this* object and a policy
    computed at sweep time can be edited in one place and not the other.

    `evidence_id` is supplied by the consumer, derived from the stream message
    id — it is the idempotency key, so it has to be set before the insert rather
    than defaulted to a fresh uuid4 and corrected afterwards.
    """
    record = EvidenceRecord(
        incident_id=request.incident_id,
        clip_url=result.public_clip_key,
        keyframe_urls=result.public_keyframe_keys or None,
        original_clip_url=result.clip_key,
        original_keyframe_urls=result.keyframe_keys or None,
        original_expires_at=datetime.now(timezone.utc)
        + timedelta(days=settings.EVIDENCE_ORIGINAL_RETENTION_DAYS),
        event_onset_time=request.onset,
        is_blurred=result.is_blurred,
        is_partial=result.is_partial,
    )
    if evidence_id is not None:
        record.evidence_id = evidence_id
    db.add(record)
    return record

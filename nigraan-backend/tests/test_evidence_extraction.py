"""Buffered frames to a watchable clip — FR-M05-01/01a/01b/02/04a, task 4.4.

**The test that justifies a 113 MB dependency is `test_the_clip_is_really_h264`.**
`cv2.VideoWriter` is the obvious way to write an MP4 and it produces, in this
image, an MPEG-4 Part 2 file: it uploads cleanly, it presigns cleanly, its size
looks right, and it renders as a black box in every browser made this decade.
Nothing short of decoding the bytes back and reading the codec name catches
that — a test asserting "a file was produced" passes on the broken version.

**The privacy invariant is the other one to read first.** Task 4.4 has no blur
stage, and `EvidenceRecord.is_blurred` *defaults to True*, so the natural
implementation writes unblurred footage to the operator-facing prefix and
records it as blurred. `test_an_unblurred_record_has_nothing_presignable`
asserts the property directly rather than trusting that nobody will presign it
before task 4.5 lands.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np
import pytest

from app.evidence import clip as clipper
from app.evidence import storage
from app.evidence.consumer import evidence_id_for
from app.evidence.extractor import (
    KEYFRAME_OFFSETS,
    ExtractionResult,
    add_preview,
    extract,
    persist,
)
from app.evidence.requests import ExtractionRequest
from app.evidence.storage import ObjectStore
from app.pipeline.evidence_buffer import BufferedFrame, EvidenceBuffer

T0 = datetime(2026, 9, 11, 3, 0, tzinfo=timezone.utc)
ONSET = T0 + timedelta(seconds=60)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def an_image(width: int = 320, height: int = 180, shade: int = 90) -> np.ndarray:
    """A frame with structure, so a codec cannot collapse it to nothing."""
    img = np.full((height, width, 3), shade, dtype=np.uint8)
    cv2.rectangle(img, (width // 4, height // 4), (width // 2, height // 2), (20, 200, 20), -1)
    cv2.circle(img, (3 * width // 4, height // 2), height // 6, (200, 30, 30), -1)
    return img


def a_jpeg(**kw) -> bytes:
    ok, buf = cv2.imencode(".jpg", an_image(**kw))
    assert ok
    return buf.tobytes()


def fill(buffer: EvidenceBuffer, first: float, last: float, fps: float = 5.0) -> None:
    payload = a_jpeg()
    for index in range(int(round((last - first) * fps)) + 1):
        buffer.add(at(first + index / fps), payload)


class FakeStore:
    """Records uploads instead of making them. Same surface as `ObjectStore`."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}

    def put(self, key: str, data: bytes, content_type: str) -> str:
        self.objects[key] = data
        self.content_types[key] = content_type
        return key

    def ensure_bucket(self) -> None:  # pragma: no cover - not exercised here
        pass


class FakeSession:
    def __init__(self) -> None:
        self.added: list = []

    def add(self, obj) -> None:
        self.added.append(obj)


# ── the encoder ───────────────────────────────────────────────────────────────


def test_the_clip_is_really_h264():
    """**The defect this whole dependency exists to avoid.**

    Decoded back, not merely produced. `cv2.VideoWriter` with an `mp4v` fourcc
    writes a file of plausible size that no browser can play, and every
    assertion short of reading the codec name passes on it.
    """
    av = pytest.importorskip("av")

    payload, written = clipper.encode_h264([an_image() for _ in range(15)], fps=5.0)
    assert payload[:12], "something was written"
    assert written == 15, "the encoder reports what it actually muxed"

    import io

    with av.open(io.BytesIO(payload)) as container:
        stream = container.streams.video[0]
        assert stream.codec_context.name == "h264", (
            "MPEG-4 Part 2 plays in no browser; the clip must be H.264"
        )
        decoded = sum(1 for _ in container.decode(video=0))
    assert decoded == 15, "every frame handed in must come back out"


def test_the_clip_keeps_the_frame_size():
    av = pytest.importorskip("av")
    import io

    payload, _ = clipper.encode_h264([an_image(640, 360) for _ in range(10)])
    with av.open(io.BytesIO(payload)) as container:
        stream = container.streams.video[0]
        assert (stream.codec_context.width, stream.codec_context.height) == (640, 360)


def test_an_odd_sized_frame_is_cropped_rather_than_refused():
    """`yuv420p` cannot represent an odd dimension, and the encoder's complaint
    about it is a C-level message that does not contain the word "odd"."""
    pytest.importorskip("av")
    payload, written = clipper.encode_h264([an_image(321, 181) for _ in range(5)])
    assert len(payload) > 0
    assert written == 5


def test_encoding_nothing_raises_rather_than_writing_an_empty_file():
    """A zero-frame MP4 is a valid file that plays nothing — the worst possible
    thing to attach to an incident."""
    with pytest.raises(ValueError, match="nothing to encode"):
        clipper.encode_h264([])


def test_the_encoder_consumes_a_generator_without_materialising_it():
    """**The clip is not built in memory.** 200 frames of 640×360 BGR is 138 MB,
    and the pipeline container has 1 GiB with ~730 MB already spoken for. The
    encoder takes an iterable so the caller can decode one frame at a time."""
    pytest.importorskip("av")
    produced = 0

    def frames():
        nonlocal produced
        for _ in range(12):
            produced += 1
            yield an_image()

    payload, written = clipper.encode_h264(frames())

    assert written == 12
    assert produced == 12, "consumed lazily, not read into a list first"
    assert len(payload) > 0


def test_an_empty_generator_raises_rather_than_writing_an_empty_file():
    """The generator case of `test_encoding_nothing_raises…` — an emptiness
    check written as `if not images` passes a generator object, which is always
    truthy, so it would sail past and produce a zero-frame MP4."""
    pytest.importorskip("av")
    with pytest.raises(ValueError, match="nothing to encode"):
        clipper.encode_h264(img for img in [])


# ── decoding the grid ─────────────────────────────────────────────────────────


def test_a_held_frame_is_decoded_once_not_once_per_slot():
    """**The waste this exists to remove.** `resample` repeats a frame across
    every slot it covers — live, 45 buffered frames became a 200-slot grid and
    200 decodes. Repeats are always consecutive, so one cached decode covers
    them all; identity is the proof, since a re-decode returns a new array."""
    frame = BufferedFrame(at(0), a_jpeg())
    out = list(clipper.decoded([frame, frame, frame]))

    assert len(out) == 3, "every slot still gets a frame"
    assert out[0] is out[1] is out[2], "and they are the same decode"


def test_distinct_frames_are_decoded_separately():
    """The cache must not hand the previous frame's pixels to the next one."""
    out = list(clipper.decoded([BufferedFrame(at(0), a_jpeg()), BufferedFrame(at(1), a_jpeg())]))
    assert out[0] is not out[1]


def test_a_frame_that_will_not_decode_is_skipped_not_fatal():
    """One corrupt JPEG in a forty-second window must cost that frame, not the
    clip."""
    good = BufferedFrame(at(1), a_jpeg())
    out = list(clipper.decoded([BufferedFrame(at(0), b"not a jpeg"), good]))

    assert len(out) == 1


def test_decoding_an_empty_grid_yields_nothing():
    assert list(clipper.decoded([])) == []


# ── resampling ────────────────────────────────────────────────────────────────


def test_resample_lays_frames_on_a_fixed_grid():
    frames = [BufferedFrame(at(i / 5), b"") for i in range(0, 51)]
    out = clipper.resample(frames, at(0), at(10), fps=5.0)
    assert len(out) == 51


def test_a_stall_becomes_repeated_frames_not_a_jump_cut():
    """**The arithmetic that makes a clip's duration true.**

    Frames at 0–2 s, then nothing until 8 s. Handed to an encoder at a nominal
    rate, those eleven frames would play as two continuous seconds and the six
    missing ones would vanish — a clip that looks complete and is not.
    """
    frames = [BufferedFrame(at(i / 5), b"a") for i in range(11)]  # 0.0 … 2.0 s
    frames.append(BufferedFrame(at(8.0), b"b"))

    out = clipper.resample(frames, at(0), at(10), fps=5.0)

    assert len(out) == 51, "ten seconds at 5 fps, whatever the camera did"
    held = [f for f in out if f.jpeg == b"a"]
    # Slots 0.0–7.8 s hold the last real frame; the 8 s frame takes over at the
    # slot that lands on it, so 40 held and 11 fresh.
    assert len(held) == 40, "the stall is held, not skipped"


def test_leading_slots_with_no_frame_are_dropped_not_invented():
    """A clip that opens on a frame from after its own start is *short*, which
    `is_partial` records. Padding it would hide exactly that."""
    frames = [BufferedFrame(at(5.0 + i / 5), b"") for i in range(26)]
    out = clipper.resample(frames, at(0), at(10), fps=5.0)
    assert len(out) == 26, "no output before the first frame exists"


def test_resample_of_an_empty_buffer_is_empty():
    assert clipper.resample([], at(0), at(10)) == []


def test_a_backwards_window_yields_nothing():
    frames = [BufferedFrame(at(i), b"") for i in range(10)]
    assert clipper.resample(frames, at(8), at(2)) == []


# ── keyframes ─────────────────────────────────────────────────────────────────


def test_the_three_keyframe_moments_are_approach_act_aftermath():
    moments = clipper.keyframe_moments(ONSET, KEYFRAME_OFFSETS)
    assert moments == [ONSET - timedelta(seconds=10), ONSET, ONSET + timedelta(seconds=10)]


def test_nearest_picks_the_closest_frame_in_either_direction():
    """Nearest, not hold-last: a still 200 ms *after* an instant represents it
    better than one two seconds before."""
    frames = [BufferedFrame(at(0), b"a"), BufferedFrame(at(10), b"b")]
    assert clipper.nearest(frames, at(9.0)).jpeg == b"b"
    assert clipper.nearest(frames, at(4.0)).jpeg == b"a"


def test_nearest_of_nothing_is_none():
    assert clipper.nearest([], at(0)) is None


# ── the overlay ───────────────────────────────────────────────────────────────


def test_the_box_is_scaled_to_the_frame_it_is_drawn_on():
    """**Normalised coordinates, because the frame size can change mid-run.**

    The same box drawn on a 320-wide and a 640-wide frame must cover the same
    *fraction* of each. A pixel box would put the mark in the wrong place the
    first time FR-M02-01's sub-stream switch fired.
    """
    box = (0.25, 0.25, 0.5, 0.5)
    marks = []
    for width, height in ((320, 180), (640, 360)):
        plain = an_image(width, height)
        drawn = clipper.draw_overlay(plain, box, label=None)
        difference = np.argwhere(np.any(drawn != plain, axis=2))
        # Fraction of the frame at which the top-left of the drawn box sits.
        marks.append((difference[:, 1].min() / width, difference[:, 0].min() / height))

    assert marks[0] == pytest.approx(marks[1], abs=0.02)
    assert marks[0][0] == pytest.approx(0.25, abs=0.02)


def test_the_overlay_does_not_modify_the_frame_it_was_given():
    """The same decode feeds the clip. Drawing in place would put the detection
    box on every frame of the video, where it is wrong for all but one."""
    plain = an_image()
    before = plain.copy()
    clipper.draw_overlay(plain, (0.1, 0.1, 0.9, 0.9), "onset")
    assert np.array_equal(plain, before)


def test_a_keyframe_without_a_box_still_gets_its_caption():
    """A detection with no bbox — every event published before task 4.4 — must
    still yield three usable stills rather than none."""
    plain = an_image()
    drawn = clipper.draw_overlay(plain, None, "onset -10s")
    assert not np.array_equal(plain, drawn), "the caption is still drawn"


# ── where things are stored ───────────────────────────────────────────────────


def test_the_unblurred_clip_and_stills_live_under_the_restricted_prefix():
    incident = uuid.uuid4()
    assert storage.is_restricted(storage.original_clip_key(incident))
    assert storage.is_restricted(storage.restricted_keyframe_key(incident, 0))
    assert not storage.is_restricted(storage.clip_key(incident))
    assert not storage.is_restricted(storage.keyframe_key(incident, 0))


def test_presigning_restricted_evidence_is_refused():
    """FR-M05-04a: the original is reachable only through the audited unmask.
    The two keys differ by a prefix, so the difference between a lawful request
    and a breach is one substitution in a variable name."""
    store = ObjectStore(client=object(), bucket="test")
    with pytest.raises(PermissionError, match="FR-M05-04a"):
        store.presign(storage.original_clip_key(uuid.uuid4()))


def test_the_unmask_path_has_to_say_so():
    """`unmask=True` is what the audit log records, so it must be stated rather
    than implied."""
    store = ObjectStore(client=object(), bucket="test")
    with pytest.raises(AttributeError):
        # Gets past the guard and fails on the stub client — which is the proof
        # that the guard, and not the client, is what refused the call above.
        store.presign(storage.original_clip_key(uuid.uuid4()), unmask=True)


# ── the request contract ──────────────────────────────────────────────────────


def test_a_request_survives_the_wire():
    request = ExtractionRequest(
        incident_id=uuid.uuid4(),
        camera_id=uuid.uuid4(),
        onset=ONSET,
        not_before=ONSET + timedelta(seconds=20),
        onset_is_estimated=True,
        bbox=(0.1, 0.2, 0.3, 0.4),
        priority="HIGH",
    )
    assert ExtractionRequest.from_fields(request.to_fields()) == request


def test_a_naive_timestamp_is_read_as_utc_rather_than_raising():
    """Naive timestamps are never right here and they do arrive. Comparing one
    to an aware `now()` raises, which would poison the request rather than the
    single field that was wrong."""
    request = ExtractionRequest(
        incident_id=uuid.uuid4(),
        camera_id=uuid.uuid4(),
        onset=ONSET,
        not_before=ONSET,
    )
    fields = request.to_fields()
    import json

    body = json.loads(fields["payload"])
    body["onset"] = ONSET.replace(tzinfo=None).isoformat()
    fields["payload"] = json.dumps(body)

    assert ExtractionRequest.from_fields(fields).onset == ONSET


def test_an_unknown_schema_version_is_refused_loudly():
    request = ExtractionRequest(
        incident_id=uuid.uuid4(), camera_id=uuid.uuid4(), onset=ONSET, not_before=ONSET
    )
    fields = request.to_fields() | {"v": "99"}
    with pytest.raises(ValueError, match="schema v99"):
        ExtractionRequest.from_fields(fields)


def test_the_evidence_row_id_is_derived_from_the_stream_entry():
    """Exactly-once by primary key: a redelivered entry must produce the id that
    is already in the table, so Postgres refuses the duplicate."""
    assert evidence_id_for("1757-0") == evidence_id_for("1757-0")
    assert evidence_id_for("1757-0") != evidence_id_for("1757-1")


# ── extraction end to end (in memory) ─────────────────────────────────────────


def a_request(**over) -> ExtractionRequest:
    base = {
        "incident_id": uuid.uuid4(),
        "camera_id": uuid.uuid4(),
        "onset": ONSET,
        "not_before": ONSET,
        "bbox": (0.2, 0.2, 0.6, 0.9),
    }
    return ExtractionRequest(**(base | over))


@pytest.mark.asyncio
async def test_a_covered_window_yields_a_clip_three_stills_and_no_partial_flag():
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 0.0, 120.0)  # onset is at 60 s, so ±20 s is well inside
    request = a_request()
    store = FakeStore()

    result = await extract(request, buffer, store, pre_seconds=20.0, post_seconds=20.0)

    assert not result.is_partial
    assert result.clip_key == storage.original_clip_key(request.incident_id)
    assert len(result.keyframe_keys) == 3
    assert set(store.objects) == {result.clip_key, *result.keyframe_keys}
    assert store.content_types[result.clip_key] == "video/mp4"


@pytest.mark.asyncio
async def test_a_stills_only_request_writes_the_stills_and_no_clip():
    """The quick first look: ready in seconds, before the post-roll has happened."""
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 0.0, 66.0)  # only the pre-roll and a few seconds after onset exist yet
    request = a_request(stills_only=True)
    store = FakeStore()

    result = await extract(request, buffer, store, pre_seconds=20.0, post_seconds=20.0)

    assert result.clip_key is None and result.public_clip_key is None
    assert len(result.keyframe_keys) == 3
    assert not any(key.endswith(".mp4") for key in store.objects)
    # It cannot claim to be the whole event: the aftermath had not happened.
    assert result.is_partial


@pytest.mark.asyncio
async def test_a_window_the_buffer_only_half_holds_is_marked_partial():
    """**The flag that stops a reviewer reading a truncated clip as the event.**"""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 50.0, 120.0)  # starts 10 s after the window's own start
    request = a_request()

    result = await extract(request, buffer, FakeStore(), pre_seconds=20.0, post_seconds=20.0)

    assert result.is_partial
    assert result.clip_key is not None, "partial is still evidence"


@pytest.mark.asyncio
async def test_an_empty_buffer_produces_no_objects_and_says_so():
    """A pipeline restart between the incident and the post-roll empties the
    ring. Nothing to store, and that is a fact to record rather than a crash."""
    buffer = EvidenceBuffer()
    store = FakeStore()

    result = await extract(a_request(), buffer, store, pre_seconds=20.0, post_seconds=20.0)

    assert result.empty
    assert result.is_partial
    assert store.objects == {}


@pytest.mark.asyncio
async def test_the_clip_spans_the_window_and_not_the_whole_buffer():
    """A cut that took everything the buffer held would be 120 s of footage
    labelled as a 40 s clip — and would bury the event in it."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 0.0, 120.0)

    result = await extract(a_request(), buffer, FakeStore(), pre_seconds=20.0, post_seconds=20.0)

    assert result.source_frames == pytest.approx(201, abs=2), "40 s at 5 fps"
    assert result.clip_frames == pytest.approx(201, abs=2)


@pytest.mark.asyncio
async def test_extraction_meets_the_ten_second_budget():
    """FR-M05-06, on frames this size. Generous — the real cost is ~1 s — so it
    fails on a regression rather than on a busy CI runner."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 0.0, 120.0)

    result = await extract(a_request(), buffer, FakeStore(), pre_seconds=20.0, post_seconds=20.0)

    assert result.elapsed < 10.0


# ── the row, and the privacy invariant ────────────────────────────────────────


@pytest.mark.asyncio
async def test_an_unblurred_record_has_nothing_presignable():
    """**The invariant task 4.5 will flip, asserted rather than remembered.**

    There is no blur stage yet, and `is_blurred` defaults to `True` on the
    model — so the row this task writes must say `False` and every object it
    names must be one `presign` refuses.
    """
    request = a_request()
    result = ExtractionResult(
        incident_id=request.incident_id,
        clip_key=storage.original_clip_key(request.incident_id),
        keyframe_keys=[storage.restricted_keyframe_key(request.incident_id, i) for i in range(3)],
    )
    db = FakeSession()

    record = await persist(db, request, result)

    assert record.is_blurred is False
    assert record.clip_url is None, "there is no blurred copy to point at"
    for key in [record.original_clip_url, *(record.keyframe_urls or [])]:
        assert storage.is_restricted(key), f"{key} would be presignable while unblurred"


@pytest.mark.asyncio
async def test_the_row_is_anchored_to_onset_not_to_now():
    """FR-M05-01a. `event_onset_time` on the row is what a later re-cut and the
    operator timeline both read."""
    request = a_request()
    record = await persist(
        FakeSession(), request, ExtractionResult(incident_id=request.incident_id)
    )
    assert record.event_onset_time == ONSET


@pytest.mark.asyncio
async def test_the_original_is_given_a_shorter_expiry_than_the_blurred_copy():
    """FR-M05-04b: 30 days against 90. The unblurred artefact is the larger
    liability, so it expires first."""
    from app.core.config import settings

    request = a_request()
    record = await persist(
        FakeSession(), request, ExtractionResult(incident_id=request.incident_id)
    )

    remaining = (record.original_expires_at - datetime.now(timezone.utc)).days
    assert remaining == pytest.approx(settings.EVIDENCE_ORIGINAL_RETENTION_DAYS, abs=1)
    assert settings.EVIDENCE_ORIGINAL_RETENTION_DAYS < settings.EVIDENCE_RETENTION_DAYS


@pytest.mark.asyncio
async def test_the_evidence_id_can_be_set_before_the_insert():
    """It is the idempotency key, so defaulting it to a fresh uuid4 and fixing it
    afterwards would let a redelivery insert a second row."""
    request = a_request()
    chosen = evidence_id_for("1757-4")
    record = await persist(
        FakeSession(),
        request,
        ExtractionResult(incident_id=request.incident_id),
        evidence_id=chosen,
    )
    assert record.evidence_id == chosen


# ── the clip's full length, from a buffer that is sparse ──────────────────────


@pytest.mark.asyncio
async def test_a_sparse_buffer_still_yields_a_full_length_clip():
    """**The live defect, as a test.** 23 frames in a 40 s window produced a
    **37 s** clip — the first 14 slots had nothing to hold, because the frames
    handed to `resample` began inside the window. The missing three seconds are
    the opening: the pre-roll.

    `covers()` was right the whole time, which is why `is_partial` said the
    clip was complete. The buffer had the window; the slice of it did not.
    """
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    payload = a_jpeg()
    # 100 s of history at a lifelike 0.6 fps. Two properties matter and both
    # were got wrong first time. It has to **outlast the window at both ends**,
    # or `covers()` is legitimately False and the test says nothing about slots.
    # And the `+ 0.7` offset is load-bearing: without it a frame lands exactly
    # on the window's start, the lead is never needed, and the test passes
    # whether extraction asks for one or not — which is precisely what the
    # mutation run caught.
    for index in range(63):
        buffer.add(at(index * 1.6 + 0.7), payload)

    request = a_request()  # onset at 60 s, so the window is 40-80 s
    store = FakeStore()

    result = await extract(request, buffer, store, pre_seconds=20.0, post_seconds=20.0)

    assert result.source_frames < 30, "the window really is sparse"
    assert result.clip_frames == 201, "and the clip is still the full 40 s at 5 fps"
    assert not result.is_partial


@pytest.mark.asyncio
async def test_a_clip_that_comes_out_short_is_marked_partial_even_when_covered():
    """A second reason to be partial, independent of coverage: frames that will
    not decode leave gaps `resample` cannot fill. A reviewer must not read a
    clip seconds shorter than it claims as the whole event."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    good, bad = a_jpeg(), b"not a jpeg at all"
    for index in range(501):
        # The first half of the window is undecodable.
        moment = at(index / 5)
        buffer.add(moment, bad if moment < at(60.0) else good)

    result = await extract(a_request(), buffer, FakeStore(), pre_seconds=20.0, post_seconds=20.0)

    assert buffer.covers(at(40.0), at(80.0)), "the buffer does span the window"
    assert result.clip_frames < 201
    assert result.is_partial, "but the clip is short, and that has to be said"


class _PassThroughBlurrer:
    """Stands in for the face blurrer: nothing to blur, but it is a blurrer."""

    def apply(self, image):
        return image, 0


@pytest.mark.asyncio
async def test_add_preview_cuts_an_instant_clip_from_what_the_buffer_holds():
    """**The response-time fix.** The full clip lands a minute after the alert; the
    preview is cut from what the buffer already holds, so the operator has video at once."""
    pytest.importorskip("av")
    now = datetime.now(timezone.utc)
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    ok, encoded = cv2.imencode(".jpg", np.full((180, 320, 3), 120, dtype=np.uint8))
    assert ok
    for index in range(150):  # 30 s of footage, ending now
        buffer.add(now - timedelta(seconds=30 - index / 5), encoded.tobytes())
    request = a_request(stills_only=True, onset=now - timedelta(seconds=12))
    store = FakeStore()
    result = await extract(request, buffer, store, pre_seconds=20.0, post_seconds=20.0)

    stored = await add_preview(request, buffer, store, _PassThroughBlurrer(), result)

    assert stored
    assert result.public_clip_key == storage.clip_key(request.incident_id)
    assert store.content_types[result.public_clip_key] == "video/mp4"
    # Preview only: no unblurred original, so nothing here needs an expiry or a hold.
    assert result.clip_key is None
    assert storage.original_clip_key(request.incident_id) not in store.objects
    # 3 s before the onset up to now is about 15 s, at 2.5 fps: not the 30 s the buffer holds.
    assert 25 <= result.clip_frames <= 45
    assert result.is_partial and result.is_blurred


@pytest.mark.asyncio
async def test_no_blurrer_means_no_preview():
    """A clip nobody blurred must never reach the operator."""
    now = datetime.now(timezone.utc)
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    ok, encoded = cv2.imencode(".jpg", np.full((180, 320, 3), 120, dtype=np.uint8))
    assert ok
    for index in range(50):
        buffer.add(now - timedelta(seconds=10 - index / 5), encoded.tobytes())
    request = a_request(stills_only=True, onset=now - timedelta(seconds=8))
    store = FakeStore()
    result = await extract(request, buffer, store, pre_seconds=20.0, post_seconds=20.0)

    assert not await add_preview(request, buffer, store, None, result)
    assert result.public_clip_key is None
    assert not any(key.endswith(".mp4") for key in store.objects)

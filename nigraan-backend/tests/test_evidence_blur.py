"""Face blur on the public copy — FR-M05-03, task 4.5.

**The test to read first is `test_a_missing_model_yields_no_blurrer`.** Every
other privacy property in this file rests on it. The obvious way to write a
detector that cannot load its weights is a stub that finds no faces — and a stub
that finds no faces blurs nothing, which means the extractor writes an untouched
frame to the *operator-facing* prefix and sets `is_blurred = True` on the row.
A missing file would become a privacy breach. So `build_face_blurrer` returns
`None` and the extractor treats that exactly the way task 4.4 already treats
everything: restricted prefix, nothing presignable.

**The second is `test_a_blurrer_that_fails_leaves_the_record_unblurred`.** The
flag is derived from what was *written*, not from whether a blurrer was passed
in — otherwise an encode that failed halfway leaves a row promising a blurred
clip that does not exist, and the unmask audit trail is bypassed by an operator
who simply plays the public copy.

The detector itself is only exercised when the model is present (`make
weights`), because `.onnx` files are git-ignored and a suite that needs one
fails on a fresh clone. What is *always* exercised is the policy around it:
dilation, blur strength, and the invariants above.
"""

from __future__ import annotations

import threading
import uuid
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.core.config import settings
from app.evidence import storage
from app.evidence.extractor import ExtractionResult, extract, persist
from app.evidence.faces import FaceBlurrer, FaceBox, blur_faces, build_face_blurrer, dilate
from app.pipeline.evidence_buffer import EvidenceBuffer
from tests.test_evidence_extraction import (
    FakeSession,
    FakeStore,
    a_jpeg,
    a_request,
    an_image,
    at,
    fill,
)


def detail(region: np.ndarray) -> float:
    """Edge energy — how much *fine* structure a region still carries.

    **Not standard deviation, which is what this file measured first and got
    wrong.** A Gaussian blur is a low-pass filter: it destroys detail and leaves
    the broad shapes alone, so a region containing a big green block keeps most
    of its variance no matter how hard it is blurred. Variance of the Laplacian
    is the usual way to ask "is this blurred", because it looks only at the part
    a blur actually removes.
    """
    grey = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(grey, cv2.CV_64F).var())


class FakeBlurrer:
    """Blackens a fixed box. Deterministic, and visible to an assertion."""

    def __init__(self, faces: int = 1, raises: bool = False) -> None:
        self.faces = faces
        self.raises = raises
        self.calls = 0

    def apply(self, image: np.ndarray) -> tuple[np.ndarray, int]:
        self.calls += 1
        if self.raises:
            raise RuntimeError("detector exploded")
        out = image.copy()
        out[0:20, 0:20] = 0
        return out, self.faces


# ── the policy around the detector ────────────────────────────────────────────


def test_a_box_grows_by_a_fraction_of_itself():
    """A pixel margin would be generous on a close face and useless on a distant
    one. FR-M05-03 wants the conservative choice at every distance."""
    grown = dilate(FaceBox(100, 100, 40, 40, 0.9), 0.25, (480, 640))
    assert (grown.x, grown.y) == (90, 90)
    assert (grown.width, grown.height) == (60, 60)


def test_growing_a_box_never_leaves_the_image():
    """The box indexes a numpy array. Negative or overlong slices do not raise —
    they silently select the wrong region, or nothing at all."""
    grown = dilate(FaceBox(2, 2, 40, 40, 0.9), 1.0, (50, 50))
    assert grown.x == 0 and grown.y == 0
    assert grown.x + grown.width <= 50
    assert grown.y + grown.height <= 50


def test_growing_keeps_the_score():
    """The score is carried into logs and metrics; losing it in dilation would
    make every blurred face look like it scored zero."""
    assert dilate(FaceBox(10, 10, 20, 20, 0.77), 0.25, (200, 200)).score == 0.77


# ── the blur ──────────────────────────────────────────────────────────────────


def test_blurring_destroys_the_detail_inside_the_box():
    """The point of the exercise: what was recognisable is not."""
    image = an_image(200, 200)
    cv2.putText(image, "FACE", (52, 66), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    box = FaceBox(50, 40, 60, 40, 0.9)

    before = image[box.y : box.y + box.height, box.x : box.x + box.width].copy()
    after = blur_faces(image, [box])[box.y : box.y + box.height, box.x : box.x + box.width]

    assert detail(before) > 100, "the fixture has to carry detail for this to mean anything"
    assert detail(after) < detail(before) / 50, "the face should be unreadable, not softened"


def test_blurring_leaves_the_rest_of_the_frame_alone():
    """A blur applied to the whole frame would also 'pass' the test above."""
    image = an_image(200, 200)
    out = blur_faces(image, [FaceBox(10, 10, 30, 30, 0.9)])
    assert np.array_equal(out[100:, 100:], image[100:, 100:])


def test_blurring_returns_a_copy_even_with_no_faces():
    """A caller holding `original` and `public` must never hold one array twice
    — the next in-place draw would write the caption onto both."""
    image = an_image(80, 60)
    out = blur_faces(image, [])
    assert out is not image
    assert np.array_equal(out, image)


def test_the_blur_radius_grows_with_the_face():
    """Sigma 30 obliterates a 40-pixel face and merely softens a 300-pixel one,
    and the large faces are the identifiable ones. A floor is not a ceiling.

    **Compared against an explicit sigma-30 blur**, which is the requirement's
    floor — not against `blur_faces(..., sigma_floor=30)`, which scales too. The
    first version of this test did exactly that and compared a value with
    itself.
    """
    big = np.zeros((400, 400, 3), dtype=np.uint8)
    for row in range(0, 400, 80):
        for col in range(0, 400, 80):
            if (row // 80 + col // 80) % 2 == 0:
                big[row : row + 80, col : col + 80] = 255

    floor_only = cv2.GaussianBlur(big, (0, 0), sigmaX=30.0, sigmaY=30.0)
    scaled = blur_faces(big, [FaceBox(0, 0, 400, 400, 0.9)])  # max(30, 400/4) = 100

    assert detail(scaled) < detail(floor_only) / 2, "a 400px face is blurred past the floor"


def test_the_floor_still_applies_to_a_small_face():
    """The other half of `max`: a 40-pixel face would scale to sigma 10, and
    FR-M05-03 says never below 30."""
    patch = np.zeros((40, 40, 3), dtype=np.uint8)
    patch[::4] = 255

    floor_only = cv2.GaussianBlur(patch, (0, 0), sigmaX=30.0, sigmaY=30.0)
    applied = blur_faces(patch, [FaceBox(0, 0, 40, 40, 0.9)])  # max(30, 40/4) = 30

    assert np.allclose(applied, floor_only, atol=1)


def test_a_zero_sized_box_is_ignored_rather_than_raising():
    """`cv2.GaussianBlur` on an empty region raises, and one bad box must not
    cost the whole frame its blur."""
    image = an_image(80, 60)
    out = blur_faces(image, [FaceBox(10, 10, 0, 0, 0.9), FaceBox(20, 20, 10, 10, 0.9)])
    assert out is not image


# ── the arithmetic around the detector ───────────────────────────────────────
#
# YuNet is a black box, but everything wrapped around it is ours: downscale,
# detect, scale the boxes back, dilate. That is where a bug puts every box in
# the top-left corner and blurs the sky while the detector is working perfectly,
# so it is tested with the model stubbed rather than only when weights exist.


class FakeYuNet:
    """Returns one fixed detection, in the coordinates it was asked in."""

    def __init__(self, row: list[float]) -> None:
        self.row = row
        self.input_size: tuple[int, int] | None = None

    def setInputSize(self, size):  # noqa: N802 — mirrors the cv2 API
        self.input_size = size

    def detect(self, image):
        return 1, np.array([self.row], dtype=np.float32)


def a_blurrer(row: list[float], *, margin: float = 0.25, width: int = 320) -> FaceBlurrer:
    blurrer = object.__new__(FaceBlurrer)
    blurrer.detect_width = width
    blurrer.score_threshold = 0.3
    blurrer.margin = margin
    blurrer._detector = FakeYuNet(row)
    blurrer._size = None
    blurrer._lock = threading.Lock()
    return blurrer


def test_detection_runs_on_a_downscaled_copy():
    """The measurement that drove the design: 47.9 ms a frame at 640 wide
    against 13.9 ms at 320. If this stops happening, extraction quietly eats
    FR-M05-06's whole budget."""
    blurrer = a_blurrer([10, 10, 20, 20] + [0] * 10 + [0.9])
    blurrer.detect(an_image(640, 360))
    assert blurrer._detector.input_size == (320, 180)


def test_boxes_come_back_in_image_coordinates_not_detector_coordinates():
    """**The failure that blurs the sky.** The detector sees a 320-wide copy;
    the blur is applied to the 640-wide frame. Forgetting to scale back puts
    every box at half its true position and half its size."""
    # A face at (100, 50) 40x40 in the *downscaled* image is (200, 100) 80x80.
    blurrer = a_blurrer([100, 50, 40, 40] + [0] * 10 + [0.9], margin=0.0)
    (box,) = blurrer.detect(an_image(640, 360))
    assert (box.x, box.y, box.width, box.height) == (200, 100, 80, 80)


def test_the_margin_is_applied_to_what_the_detector_returned():
    """Dilation is the conservative half of FR-M05-03, and it lives on the path
    from detector to blur — not in `dilate`, which is only a function until
    something calls it."""
    plain = a_blurrer([100, 50, 40, 40] + [0] * 10 + [0.9], margin=0.0).detect(an_image(640, 360))
    grown = a_blurrer([100, 50, 40, 40] + [0] * 10 + [0.9], margin=0.25).detect(an_image(640, 360))

    assert grown[0].width > plain[0].width, "the configured margin must reach the box"
    assert grown[0].x < plain[0].x


def test_a_detector_returning_nothing_is_not_an_error():
    """`cv2.FaceDetectorYN.detect` returns `None` for an empty frame, and `None`
    is not iterable."""
    blurrer = a_blurrer([0, 0, 0, 0] + [0] * 10 + [0.0])
    blurrer._detector.detect = lambda image: (0, None)
    assert blurrer.detect(an_image(640, 360)) == []


def test_a_frame_already_narrower_than_the_detect_width_is_not_upscaled():
    """Upscaling to reach 320 would cost time and invent no detail — and the
    scale factor would then be > 1, shrinking every box on the way back."""
    blurrer = a_blurrer([10, 10, 20, 20] + [0] * 10 + [0.9], margin=0.0)
    (box,) = blurrer.detect(an_image(160, 90))
    assert blurrer._detector.input_size == (160, 90)
    assert (box.x, box.y, box.width, box.height) == (10, 10, 20, 20)


# ── the fallback, which is the privacy guarantee ──────────────────────────────


def test_a_missing_model_yields_no_blurrer(monkeypatch, tmp_path):
    """**The one to read first.** Not a stub that finds no faces: that would
    blur nothing while letting the extractor call the result public."""
    monkeypatch.setattr(settings, "FACE_MODEL_PATH", str(tmp_path / "absent.onnx"))
    assert build_face_blurrer() is None


def test_an_unloadable_model_yields_no_blurrer(monkeypatch, tmp_path):
    """A corrupt file is the same situation as a missing one, and it arrives by
    a different route — a truncated download, a git-lfs pointer."""
    junk = tmp_path / "broken.onnx"
    junk.write_bytes(b"this is not a model")
    monkeypatch.setattr(settings, "FACE_MODEL_PATH", str(junk))
    assert build_face_blurrer() is None


# ── what the extractor does with, and without, a blurrer ──────────────────────


@pytest.mark.asyncio
async def test_without_a_blurrer_nothing_is_public():
    """Task 4.4's behaviour, still exactly true. This is the state a deployment
    with no model file runs in, so it has to stay a supported one."""
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 20.0, 100.0)
    store = FakeStore()

    result = await extract(a_request(), buffer, store, pre_seconds=20.0, post_seconds=20.0)

    assert result.public_clip_key is None
    assert result.public_keyframe_keys == []
    assert not result.is_blurred
    assert all(storage.is_restricted(key) for key in store.objects), store.objects.keys()


@pytest.mark.asyncio
async def test_with_a_blurrer_both_copies_are_written():
    """FR-M05-03 and FR-M05-04a together: the original is kept *and* a blurred
    copy is produced. Not one or the other."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 20.0, 100.0)
    store, blurrer = FakeStore(), FakeBlurrer()

    result = await extract(
        a_request(), buffer, store, blurrer=blurrer, pre_seconds=20.0, post_seconds=20.0
    )

    assert result.clip_key and storage.is_restricted(result.clip_key)
    assert result.public_clip_key and not storage.is_restricted(result.public_clip_key)
    assert len(result.public_keyframe_keys) == 3
    assert result.is_blurred
    assert result.faces_blurred > 0


@pytest.mark.asyncio
async def test_the_public_clip_differs_from_the_original():
    """Two keys pointing at identical bytes would pass every structural test in
    this file and publish the unblurred footage."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 20.0, 100.0)
    store = FakeStore()

    result = await extract(
        a_request(), buffer, store, blurrer=FakeBlurrer(), pre_seconds=20.0, post_seconds=20.0
    )

    assert store.objects[result.clip_key] != store.objects[result.public_clip_key]


@pytest.mark.asyncio
async def test_each_distinct_frame_is_detected_once_not_once_per_slot():
    """Detection is the expensive half — 13.9 ms a frame against a 10 s budget
    for everything. A sparse buffer repeats each frame across many slots, and
    paying for those repeats would be the whole budget spent on nothing."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    # ~25 distinct frames covering a 40 s window that resamples to 201 slots.
    for index in range(63):
        buffer.add(at(index * 1.6 + 0.7), a_jpeg())
    blurrer = FakeBlurrer()

    result = await extract(
        a_request(), buffer, FakeStore(), blurrer=blurrer, pre_seconds=20.0, post_seconds=20.0
    )

    assert result.clip_frames == 201, "the clip is still full length"
    assert blurrer.calls < 60, f"detected {blurrer.calls} times for ~28 distinct frames"


@pytest.mark.asyncio
async def test_a_blurrer_that_fails_leaves_the_record_unblurred():
    """**The second one to read.** A row claiming a blurred clip that was never
    written lets an operator play the public key and bypass the unmask audit —
    except the key is absent, so what they actually get is a broken link and a
    false sense of what the system promised."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 20.0, 100.0)
    store = FakeStore()

    result = await extract(
        a_request(),
        buffer,
        store,
        blurrer=FakeBlurrer(raises=True),
        pre_seconds=20.0,
        post_seconds=20.0,
    )

    assert result.clip_key, "the original is still stored"
    assert result.public_clip_key is None
    assert not result.is_blurred
    assert all(storage.is_restricted(key) for key in store.objects)


def test_is_blurred_follows_what_was_written_not_what_was_intended():
    """The flag is a claim about storage. Deriving it from "a blurrer was
    configured" is how a row comes to promise an object that is not there."""
    assert not ExtractionResult(incident_id=uuid.uuid4()).is_blurred
    assert ExtractionResult(
        incident_id=uuid.uuid4(), public_clip_key="evidence/x/clip.mp4"
    ).is_blurred
    assert ExtractionResult(
        incident_id=uuid.uuid4(), public_keyframe_keys=["evidence/x/keyframe-0.jpg"]
    ).is_blurred


# ── the row ───────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_the_row_separates_the_two_sets_of_stills():
    """`keyframe_urls` is documented as the blurred set and task 4.4 had to park
    the restricted keys there. Migration 006 gives them their own column, and
    FR-M05-05's unmask needs them: the original is three stills as well as a
    clip."""
    session = FakeSession()
    result = ExtractionResult(
        incident_id=uuid.uuid4(),
        clip_key="restricted/i/original.mp4",
        keyframe_keys=["restricted/i/keyframe-0.jpg"],
        public_clip_key="evidence/i/clip.mp4",
        public_keyframe_keys=["evidence/i/keyframe-0.jpg"],
    )

    record = await persist(session, a_request(), result)

    assert record.clip_url == "evidence/i/clip.mp4"
    assert record.keyframe_urls == ["evidence/i/keyframe-0.jpg"]
    assert record.original_clip_url == "restricted/i/original.mp4"
    assert record.original_keyframe_urls == ["restricted/i/keyframe-0.jpg"]
    assert record.is_blurred


@pytest.mark.asyncio
async def test_an_unblurred_row_still_has_nothing_presignable():
    """Task 4.4's invariant, re-asserted now that a public path exists. This is
    the property, not the implementation: whatever the row points at, if it is
    not blurred then none of it can be handed out."""
    session = FakeSession()
    result = ExtractionResult(
        incident_id=uuid.uuid4(),
        clip_key="restricted/i/original.mp4",
        keyframe_keys=["restricted/i/keyframe-0.jpg"],
    )

    record = await persist(session, a_request(), result)

    assert not record.is_blurred
    assert not record.clip_url, "an unblurred record names no operator-facing clip"
    assert not record.keyframe_urls, "nor any operator-facing still"
    for key in (record.original_clip_url, *(record.original_keyframe_urls or [])):
        assert storage.is_restricted(key), f"{key} would be presignable while unblurred"


# ── the real detector, when the weights are there ─────────────────────────────


#: The configured path is the container's (`/srv/models/...`). On a developer
#: machine the same file sits in the repo, and skipping there meant the two
#: tests that exercise the real graph never ran outside Docker — which is
#: exactly where a mutation slipped through.
_REPO_MODEL = Path(__file__).resolve().parents[2] / "models" / Path(settings.FACE_MODEL_PATH).name


def _model_path() -> Path | None:
    for candidate in (Path(settings.FACE_MODEL_PATH), _REPO_MODEL):
        if candidate.is_file():
            return candidate
    return None


real_model = pytest.mark.skipif(
    _model_path() is None, reason="face model absent; run `make weights`"
)


@real_model
def test_the_real_detector_loads_and_returns_boxes_in_image_coordinates():
    """Detection runs on a downscaled copy, so the scaling back is arithmetic
    that can be wrong without anything raising — boxes would land in the top-
    left corner and blur the sky."""
    blurrer = FaceBlurrer(_model_path())
    image = an_image(640, 360)
    boxes = blurrer.detect(image)
    for box in boxes:
        assert 0 <= box.x < 640 and 0 <= box.y < 360
        assert box.x + box.width <= 640 and box.y + box.height <= 360


@real_model
def test_the_real_detector_finds_nothing_in_a_frame_with_no_faces():
    """The synthetic fixture has no faces in it. A detector reporting some would
    mean the threshold is low enough to blur the whole scene."""
    assert FaceBlurrer(_model_path()).detect(an_image(640, 360)) == []


def test_the_detector_never_runs_on_two_threads_at_once():
    """Re-ID's pictures and evidence's clips share one blurrer from different
    threads. `FaceDetectorYN` is not thread-safe: unguarded, the pipeline died of
    heap corruption about every 25 minutes."""
    running = 0
    worst = 0
    guard = threading.Lock()

    class Watching(FakeYuNet):
        def detect(self, image):
            nonlocal running, worst
            with guard:
                running += 1
                worst = max(worst, running)
            threading.Event().wait(0.002)
            with guard:
                running -= 1
            return super().detect(image)

    blurrer = a_blurrer([10, 10, 20, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9])
    blurrer._detector = Watching([10, 10, 20, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9])
    image = an_image(640, 360)
    threads = [
        threading.Thread(target=lambda: [blurrer.detect(image) for _ in range(10)])
        for _ in range(4)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert worst == 1


def test_a_non_finite_box_is_skipped_rather_than_costing_the_clip():
    inf = float("inf")
    blurrer = a_blurrer([inf, 10, 20, 20, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.9])
    assert blurrer.detect(an_image(640, 360)) == []


# ── FR-M05-07: degrade rather than fail ───────────────────────────────────────
#
# "If clip extraction exceeds its time budget, produce keyframes only and mark
# the evidence record partial, rather than failing the incident." This was in no
# task table until task 4.5 measured extraction at 33 s against a 10 s budget
# and made it real work.


@pytest.mark.asyncio
async def test_a_request_that_is_far_behind_gets_keyframes_only():
    """Three stills are under a second; the clip is two x264 passes over 201
    frames. When the queue is backed up, the cheap artefact is the one worth
    having — an operator with stills beats an operator with nothing."""
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 20.0, 100.0)
    store = FakeStore()

    result = await extract(
        a_request(), buffer, store, lateness=120.0, pre_seconds=20.0, post_seconds=20.0
    )

    assert result.keyframe_keys, "the stills are still produced"
    assert result.clip_key is None, "and the clip is not"
    assert result.degraded
    assert result.is_partial, "the row has to say the footage is incomplete"


@pytest.mark.asyncio
async def test_a_request_on_time_still_gets_its_clip():
    """**The regression this guards against.** Degrading on elapsed-so-far
    instead of on lateness would drop the clip from *every* extraction on a slow
    host — turning a graceful fallback into a permanent downgrade."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 20.0, 100.0)

    result = await extract(
        a_request(), buffer, FakeStore(), lateness=0.0, pre_seconds=20.0, post_seconds=20.0
    )

    assert result.clip_key is not None
    assert not result.degraded


@pytest.mark.asyncio
async def test_the_stills_are_written_before_the_clip_is_attempted():
    """Ordering is the mechanism, not a detail: whatever budget runs out, it
    runs out after the affordable half is already stored."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 20.0, 100.0)
    store = FakeStore()
    order: list[str] = []
    original_put = store.put

    def watched(key: str, data: bytes, content_type: str) -> str:
        order.append("clip" if key.endswith(".mp4") else "still")
        return original_put(key, data, content_type)

    store.put = watched
    await extract(a_request(), buffer, store, pre_seconds=20.0, post_seconds=20.0)

    assert order.index("still") < order.index("clip")


@pytest.mark.asyncio
async def test_degrading_is_not_the_same_as_partial_footage():
    """`is_partial` says the *footage* is incomplete; `degraded` says the system
    chose to do less. A clip that is short because the camera reconnected is not
    the same event as one dropped because the queue was deep, and an operator
    reading "partial" deserves to know which."""
    pytest.importorskip("av")
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    fill(buffer, 55.0, 100.0)  # starts inside the window: genuinely partial

    result = await extract(
        a_request(), buffer, FakeStore(), lateness=0.0, pre_seconds=20.0, post_seconds=20.0
    )

    assert result.is_partial, "the buffer does not cover the window"
    assert not result.degraded, "but nothing was skipped for time"

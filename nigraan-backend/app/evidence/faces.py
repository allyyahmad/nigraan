"""Find faces, and destroy them on the copy an operator sees — FR-M05-03, 4.5.

**YuNet, not MediaPipe, and the substitution is forced rather than preferred.**
The plan named MediaPipe. Resolving it pulls `opencv-contrib-python 5.0` — a
different *major* version of the OpenCV this pipeline decodes, tracks and muxes
with, in the non-headless build that needs an X stack the image does not have —
plus matplotlib and an audio library. Two `cv2` distributions in one environment
is broken by the OpenCV project's own account. `cv2.FaceDetectorYN` ships inside
the OpenCV already installed and its graph is 233 KB.

**Detection runs on a downscaled copy, and that is a measurement rather than a
habit.** On four dedicated cores YuNet costs **47.9 ms** per 640x360 frame and
**13.9 ms** at 320x180 — 9.6 s against 2.8 s for a 201-frame clip, where
FR-M05-06's entire budget is 10 s and the encode has not started. The cost is
per-pixel and the accuracy loss is confined to faces already near the limit of
what a face detector resolves.

**Everything here leans toward blurring too much**, because FR-M05-03 says to:
the score threshold is well below the detector's default, every box is dilated
before it is blurred, and the blur radius grows with the face rather than
sitting at the floor. A false positive costs a smudge on a wall. A false
negative is a bystander's face published to everyone who can open the incident.

**There is no "detector unavailable" fallback, on purpose.** A stub that finds
no faces would let the pipeline write an unblurred frame to the public prefix
and set `is_blurred = True` on the row — a privacy breach produced entirely by
a missing file. `build_face_blurrer()` returns `None` instead, and the extractor
treats that the way task 4.4 already treats every clip: restricted prefix,
`is_blurred = False`, nothing presignable. The system loses a feature rather
than a guarantee.
"""

from __future__ import annotations

import logging
import math
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from app.core.config import settings

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class FaceBox:
    """A face in image pixels. Integers, because it indexes an array."""

    x: int
    y: int
    width: int
    height: int
    score: float

    @property
    def area(self) -> int:
        return self.width * self.height


def dilate(box: FaceBox, margin: float, bounds: tuple[int, int]) -> FaceBox:
    """Grow a box by `margin` of its size, clipped to the image.

    **The detector returns the face; the identity is larger than the face.** A
    tight box leaves hairline, jaw and ears sharp at the edges, which is both
    recognisable and obviously a blur someone drew slightly too small. The
    margin is a fraction rather than a pixel count so it holds at any distance
    from the camera.
    """
    height, width = bounds
    grow_x = int(round(box.width * margin))
    grow_y = int(round(box.height * margin))
    x = max(0, box.x - grow_x)
    y = max(0, box.y - grow_y)
    return FaceBox(
        x=x,
        y=y,
        width=min(width - x, box.width + 2 * grow_x),
        height=min(height - y, box.height + 2 * grow_y),
        score=box.score,
    )


def blur_faces(
    image: np.ndarray, boxes: list[FaceBox], *, sigma_floor: float | None = None
) -> np.ndarray:
    """Return a copy with every box Gaussian-blurred. FR-M05-03 asks sigma >= 30.

    **The radius scales with the face and never falls below the floor.** Sigma
    30 obliterates a 40-pixel face and merely softens a 300-pixel one, and a
    requirement written as a floor is not a licence to under-blur the easy case
    — the large faces are the identifiable ones. `sigma = max(30, size / 4)`.

    **The argument is named `sigma_floor` because that is what it is.** Calling
    it `sigma` cost a test: passing 30 and expecting a 30-pixel blur gets
    `max(30, size / 4)` like every other call, and the two "different" results
    were bit-identical.

    Returns a copy even when there is nothing to blur, so a caller can never
    hold one array and believe it has two.
    """
    floor = settings.FACE_BLUR_SIGMA if sigma_floor is None else sigma_floor
    out = image.copy()
    for box in boxes:
        if box.width <= 0 or box.height <= 0:
            continue
        region = out[box.y : box.y + box.height, box.x : box.x + box.width]
        if region.size == 0:
            continue
        strength = max(floor, max(box.width, box.height) / 4.0)
        out[box.y : box.y + box.height, box.x : box.x + box.width] = cv2.GaussianBlur(
            region, (0, 0), sigmaX=strength, sigmaY=strength
        )
    return out


class FaceBlurrer:
    """A loaded YuNet graph and the policy applied around it.

    One instance per process: the graph is 233 KB but `create` is not free, and
    `setInputSize` makes a single detector reusable across frame sizes.
    """

    def __init__(
        self,
        weights: Path,
        *,
        detect_width: int | None = None,
        score_threshold: float | None = None,
        margin: float | None = None,
    ) -> None:
        self.detect_width = detect_width or settings.FACE_DETECT_WIDTH
        self.score_threshold = (
            settings.FACE_SCORE_THRESHOLD if score_threshold is None else score_threshold
        )
        self.margin = settings.FACE_BOX_MARGIN if margin is None else margin
        self._detector = cv2.FaceDetectorYN.create(
            str(weights),
            "",
            (self.detect_width, self.detect_width),
            self.score_threshold,
            # NMS. Faces do not overlap in the world, so this is only merging a
            # detector's duplicate hits on one face and can be strict.
            0.3,
            # `top_k`. A CCTV frame will not hold 200 faces; the cap exists so a
            # pathological frame cannot turn into unbounded work.
            200,
        )
        self._size: tuple[int, int] | None = None
        # `FaceDetectorYN` keeps its input size and buffers on the object, and is
        # not thread-safe. Re-ID's pictures and evidence's clips share this one
        # from different threads: unguarded, they corrupted the heap and killed the
        # whole pipeline (0xc0000374, twice in 50 minutes) and returned non-finite boxes.
        self._lock = threading.Lock()

    def detect(self, image: np.ndarray) -> list[FaceBox]:
        """Faces in `image`, in *image* coordinates, already dilated.

        Detection happens on a downscaled copy and the boxes are scaled back —
        see the module note for why, and for what it costs.
        """
        height, width = image.shape[:2]
        if width <= 0 or height <= 0:
            return []

        scale = min(1.0, self.detect_width / width)
        if scale < 1.0:
            small = cv2.resize(
                image,
                (max(1, int(round(width * scale))), max(1, int(round(height * scale)))),
                interpolation=cv2.INTER_AREA,
            )
        else:
            small = image

        small_size = (small.shape[1], small.shape[0])
        with self._lock:
            if small_size != self._size:
                self._detector.setInputSize(small_size)
                self._size = small_size
            _, detections = self._detector.detect(small)
        if detections is None:
            return []

        boxes: list[FaceBox] = []
        for row in detections:
            # YuNet returns [x, y, w, h, 5 landmark pairs..., score].
            x, y, w, h = (float(v) / scale for v in row[:4])
            # YuNet can emit a non-finite box on a degenerate frame; `int()` then
            # raised and cost the whole clip its blurred copy.
            if not all(math.isfinite(v) for v in (x, y, w, h)):
                continue
            boxes.append(
                dilate(
                    FaceBox(
                        x=max(0, int(round(x))),
                        y=max(0, int(round(y))),
                        width=int(round(w)),
                        height=int(round(h)),
                        score=float(row[-1]),
                    ),
                    self.margin,
                    (height, width),
                )
            )
        return boxes

    def apply(self, image: np.ndarray) -> tuple[np.ndarray, int]:
        """Detect and blur in one call. Returns the copy and how many faces."""
        boxes = self.detect(image)
        return blur_faces(image, boxes), len(boxes)


def build_face_blurrer() -> FaceBlurrer | None:
    """The configured blurrer, or `None` — never a stub that blurs nothing.

    See the module note: the absence of a model file must cost a feature, not a
    privacy guarantee, and the only way to make that structural is to give the
    caller nothing to mistake for a working blurrer.
    """
    weights = Path(settings.FACE_MODEL_PATH)
    if not weights.is_file():
        log.warning(
            "no face model at %s — evidence stays restricted and unblurred (FR-M05-03); "
            "run `make weights`",
            weights,
        )
        return None
    try:
        blurrer = FaceBlurrer(weights)
    except Exception:
        log.exception("could not load %s; evidence stays restricted and unblurred", weights)
        return None
    log.info(
        "face blur ready: %s, detect width %d, threshold %.2f, margin %.0f%%, sigma >= %.0f",
        weights.name,
        blurrer.detect_width,
        blurrer.score_threshold,
        blurrer.margin * 100,
        settings.FACE_BLUR_SIGMA,
    )
    return blurrer

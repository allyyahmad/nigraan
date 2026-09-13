"""Turning buffered frames into something a person can watch — FR-M05-01/02.

Three jobs, kept apart because each is a different kind of wrong.

**Resampling onto a fixed grid.** The buffer samples at a nominal 5 fps from a
stream that stutters, so its frames are *not* evenly spaced. Handing them to an
encoder at a nominal rate would compress a ten-second stall into nothing and
label the result forty seconds — the clip would look continuous and would not
be. `resample` therefore builds the output timeline first and holds the last
frame across each gap, so a stall appears as a freeze, which is both true and
informative: the camera was struggling, and the reviewer can see it was.

**H.264, because MPEG-4 Part 2 does not play.** `cv2.VideoWriter` is the obvious
tool and it cannot do this: `opencv-python-headless` ships FFmpeg without
libx264, so the only H.264 encoder it finds is `h264_v4l2m2m`, a hardware
encoder wanting a `/dev/video*` that no container has. Measured in this image,
every H.264 fourcc fails to open and only `mp4v` succeeds — and an `mp4v` clip
uploads cleanly, presigns cleanly and then renders as a black box in Chrome,
Firefox and Safari, because MPEG-4 Part 2 is not in any browser's codec set.
The failure is invisible until an operator tries to watch evidence. PyAV bundles
libx264, so it is used instead.

**The overlay is drawn from normalised coordinates.** FR-M05-02 wants boxes on
the keyframes; the box came from the detection frame, which FR-M02-01 permits to
be a different size from the frame being drawn on. Scaling at draw time is the
only version that survives a mid-run switch to a sub-stream.
"""

from __future__ import annotations

import itertools
import logging
import os
import tempfile
from collections.abc import Iterable, Iterator
from datetime import datetime, timedelta

import cv2
import numpy as np

from app.pipeline.evidence_buffer import BufferedFrame

log = logging.getLogger(__name__)

#: Constant-rate output. Matches the buffer's sampling rate, so the common case
#: is one buffered frame per output slot and no duplication at all.
OUTPUT_FPS = 5.0

#: x264's quality knob. 23 is the library default and visually clean at this
#: size; the clip is evidence, not a thumbnail, and a 40 s clip at 640×360 is
#: about a megabyte either way.
CRF = "23"

#: Encoding happens once per incident on a CPU-bound edge host, and `veryfast`
#: is roughly 4× `medium` for a few percent of bitrate. The trade is obviously
#: right when the alternative is stealing cycles from detection.
PRESET = "veryfast"

#: Drawn in the operator surface's alert colour so the box reads as "this is
#: what fired", not as an annotation someone added later. BGR.
BOX_COLOUR = (60, 60, 220)
LABEL_COLOUR = (255, 255, 255)


def resample(
    frames: list[BufferedFrame], start: datetime, end: datetime, fps: float = OUTPUT_FPS
) -> list[BufferedFrame]:
    """One frame per output slot across `[start, end]`, holding the last sample.

    Leading slots with nothing before them are dropped rather than padded: a
    clip that opens on a frame from after its own start time is shorter than
    asked for, which `is_partial` records, and inventing content to fill it
    would hide exactly that.
    """
    if not frames or fps <= 0:
        return []

    span = (end - start).total_seconds()
    if span <= 0:
        return []

    step = 1.0 / fps
    out: list[BufferedFrame] = []
    index = 0
    held: BufferedFrame | None = None

    for slot in range(expected_slots(start, end, fps)):
        moment = start + timedelta(seconds=slot * step)
        while index < len(frames) and frames[index].captured_at <= moment:
            held = frames[index]
            index += 1
        if held is not None:
            out.append(held)

    return out


def expected_slots(start: datetime, end: datetime, fps: float = OUTPUT_FPS) -> int:
    """How many frames a full clip of `[start, end]` holds.

    Shared with `resample` rather than recomputed, so "the clip came out short"
    is measured against the same arithmetic that built it.
    """
    span = (end - start).total_seconds()
    if span <= 0 or fps <= 0:
        return 0
    return int(span * fps) + 1


def keyframe_moments(onset: datetime, offsets: tuple[float, ...]) -> list[datetime]:
    """FR-M05-02's approach / act / aftermath instants."""
    return [onset + timedelta(seconds=offset) for offset in offsets]


def nearest(frames: list[BufferedFrame], moment: datetime) -> BufferedFrame | None:
    """The buffered frame closest in time to `moment`.

    Nearest rather than hold-last, unlike `resample`: a keyframe is a single
    still chosen to represent an instant, and the frame 200 ms *after* it
    represents that instant better than one two seconds before.
    """
    if not frames:
        return None
    return min(frames, key=lambda f: abs((f.captured_at - moment).total_seconds()))


def decode(frame: BufferedFrame) -> np.ndarray | None:
    image = cv2.imdecode(np.frombuffer(frame.jpeg, np.uint8), cv2.IMREAD_COLOR)
    return image if image is not None and image.size else None


def decoded(frames: Iterable[BufferedFrame]) -> Iterator[np.ndarray]:
    """Decode a resampled grid, decoding each distinct frame exactly once.

    **Two measurements drove this.** `resample` holds a frame across every slot
    until the next one arrives, so a sparse buffer repeats heavily — live, a
    40 s window holding 45 frames produced a 200-slot grid, and decoding per
    slot did the work four times over. And the obvious shape, a list of decoded
    frames handed to the encoder, *is* the memory: 200 frames of 640x360 BGR is
    **138 MB**, held at once, in a container with 1 GiB and 730 MB already
    spoken for.

    A generator with a one-entry cache fixes both, and the cache is sound
    because `resample` emits each frame in a contiguous run — repeats are never
    separated, so there is nothing a larger cache would catch.

    The same array object is yielded for each repeat. Callers must not mutate
    it; `draw_overlay` copies, which is why it can.
    """
    previous: BufferedFrame | None = None
    image: np.ndarray | None = None
    for frame in frames:
        if frame is not previous:
            previous, image = frame, decode(frame)
        if image is not None:
            yield image


def draw_overlay(
    image: np.ndarray,
    bbox: tuple[float, float, float, float] | None,
    label: str | None = None,
) -> np.ndarray:
    """Return a copy with the detection box and a caption drawn on it.

    A copy, because the caller may be holding the only decode of a frame that
    also goes into the clip, and drawing on it there would put the box in the
    video too — where it would be wrong for every frame but one.
    """
    canvas = image.copy()
    height, width = canvas.shape[:2]

    if bbox is not None:
        x1, y1, x2, y2 = bbox
        p1 = (int(round(x1 * width)), int(round(y1 * height)))
        p2 = (int(round(x2 * width)), int(round(y2 * height)))
        cv2.rectangle(canvas, p1, p2, BOX_COLOUR, 2)

    if label:
        cv2.rectangle(canvas, (0, 0), (width, 22), (0, 0, 0), -1)
        cv2.putText(
            canvas, label, (6, 15), cv2.FONT_HERSHEY_SIMPLEX, 0.45, LABEL_COLOUR, 1, cv2.LINE_AA
        )
    return canvas


def encode_jpeg(image: np.ndarray, quality: int = 85) -> bytes | None:
    ok, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    return buffer.tobytes() if ok else None


def _even(image: np.ndarray) -> np.ndarray:
    """Crop to even dimensions.

    `yuv420p` subsamples chroma by two in both axes and cannot represent an odd
    dimension. Every camera here delivers 640×360, but a sub-stream is a
    configuration change away and the encoder's complaint about it would be a
    C-level error message with no mention of the word "odd".
    """
    height, width = image.shape[:2]
    return image[: height - (height % 2), : width - (width % 2)]


def encode_h264(images: Iterable[np.ndarray], fps: float = OUTPUT_FPS) -> tuple[bytes, int]:
    """Encode BGR frames to an H.264 MP4. Returns the bytes and the frame count.

    **Takes an iterable and consumes it lazily**, so the caller can generate
    frames as they are muxed rather than materialising the clip decoded in RAM
    — see `decoded` for what that costs. The count comes back from here because
    here is the only place that knows how many frames actually reached the
    encoder.

    PyAV is imported lazily: 113 MB of bundled FFmpeg that only this function
    needs, and an import error at module scope would take down the API — which
    shares this image — over a dependency it never calls.
    """
    import av  # noqa: PLC0415 — see the docstring

    stream_of = iter(images)
    try:
        first = _even(next(stream_of))
    except StopIteration:
        # A zero-frame MP4 is a valid file that plays nothing, which is the
        # worst possible thing to attach to an incident.
        raise ValueError("nothing to encode") from None

    height, width = first.shape[:2]
    written = 0

    # **A file, not a `BytesIO`, and `+faststart` is the whole reason.** That
    # flag moves the index to the front of the MP4 so a browser can start
    # playing before it has the whole file — an operator deciding whether to
    # dispatch should not be watching a loading spinner. FFmpeg implements it by
    # rewriting the output after the last packet, which needs a seekable target:
    # against an in-memory buffer the close fails with a bare
    # `[Errno 22] Invalid argument`, and the obvious fix — dropping the flag —
    # produces a clip that plays fine in a test and stalls for a viewer.
    with tempfile.TemporaryDirectory(prefix="nigraan-clip-") as scratch:
        path = os.path.join(scratch, "clip.mp4")
        container = av.open(path, mode="w", format="mp4", options={"movflags": "+faststart"})
        try:
            stream = container.add_stream("libx264", rate=int(round(fps)) or 1)
            stream.width = width
            stream.height = height
            stream.pix_fmt = "yuv420p"
            stream.options = {"crf": CRF, "preset": PRESET}

            for image in itertools.chain([first], stream_of):
                sized = _even(image)
                if sized.shape[:2] != (height, width):
                    sized = cv2.resize(sized, (width, height), interpolation=cv2.INTER_AREA)
                for packet in stream.encode(av.VideoFrame.from_ndarray(sized, format="bgr24")):
                    container.mux(packet)
                written += 1

            for packet in stream.encode():
                container.mux(packet)
        finally:
            container.close()

        with open(path, "rb") as handle:
            return handle.read(), written

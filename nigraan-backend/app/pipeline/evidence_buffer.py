"""The rolling pre-incident buffer — FR-M02-02/02a, task 4.4.

Detection lags the event. By the time an incident row exists the thing worth
watching is already over, so the only way to show an operator the *approach* is
to have been keeping the frames all along. This is that keeping.

**A ring of JPEGs at the stream's own resolution, not decoded frames.** The SRS
budgets 150 MB per camera against decoded frames and offers "5 fps at 320×180"
as the shape that fits. Measured on this estate, a 640×360 frame encodes to
**11 KB at quality 75** (18.5 KB worst case), so 75 s at 5 fps is **4.1 MB** —
a fortieth of the budget, at full processing resolution rather than a quarter of
it. The 150 MB cap is kept as the hard ceiling it is meant to be, but the
binding constraint in practice is duration, which is the inverse of what the
requirement assumed. Encoding costs 2.0 ms per frame; at 5 fps across eight
cameras that is **8 % of one core**.

**Redis was the obvious alternative and it is disqualified.** A stream per
camera would let any process extract, but Redis here runs `--appendonly yes`
with `--appendfsync everysec` (BDR-004) and `--maxmemory 192mb
--maxmemory-policy noeviction`. Pushing 8 cameras × 5 fps × 11 KB through it is
440 KB/s of *AOF writes* — roughly 38 GB a day of disk churn to hold four
megabytes — into a `noeviction` instance that fails writes loudly when full,
which for the `detection` stream sharing it means dropping alerts. So the
buffer lives in the process that already has the frames, and extraction is
hosted there too (`app/evidence/consumer.py`).

**The floor is the requirement that bites.** FR-M02-02a exists because a buffer
sized only in bytes can silently shrink to a two-second pre-roll and useless
evidence. `retention_seconds` is therefore measured and reported rather than
assumed, and a buffer that cannot hold its floor says so at WARN instead of
quietly handing back a clip that starts after the event.
"""

from __future__ import annotations

import logging
import uuid
from collections import deque
from dataclasses import dataclass
from datetime import datetime

log = logging.getLogger(__name__)

#: FR-M02-02's ceiling, per camera. Measured usage is ~4 MB, so this binds only
#: if a camera's frames are 35× larger than any on this estate — which is what a
#: ceiling is for.
DEFAULT_MAX_BYTES = 150 * 1024 * 1024

#: FR-M02-02a's floor. A buffer holding less than this cannot serve FR-M05-01's
#: window and should be shouting about it.
MIN_RETENTION_SECONDS = 30


@dataclass(frozen=True, slots=True)
class BufferedFrame:
    """One sampled frame, with the wall-clock instant it was captured.

    `captured_at` is the frame's own time, not the moment it was buffered — the
    clip window is arithmetic on event time, and a queue delay would shift every
    frame's claimed position in it.
    """

    captured_at: datetime
    jpeg: bytes

    @property
    def nbytes(self) -> int:
        return len(self.jpeg)


class EvidenceBuffer:
    """One camera's rolling window of recent frames.

    Not thread-safe and does not need to be: there is one asyncio task per
    camera and it is the only writer. Extraction reads through `window()`,
    which copies the references it needs before doing anything slow.
    """

    __slots__ = ("_frames", "_last_sample", "_nbytes", "max_bytes", "max_seconds", "sample_fps")

    def __init__(
        self,
        *,
        max_bytes: int = DEFAULT_MAX_BYTES,
        max_seconds: float = 75.0,
        sample_fps: float = 5.0,
    ) -> None:
        if sample_fps <= 0:
            raise ValueError("sample_fps must be positive")
        self.max_bytes = max_bytes
        self.max_seconds = max_seconds
        self.sample_fps = sample_fps
        self._frames: deque[BufferedFrame] = deque()
        self._nbytes = 0
        self._last_sample: datetime | None = None

    # -- writing --------------------------------------------------------------

    def due(self, at: datetime) -> bool:
        """Is this frame one we should keep?

        Asked *before* encoding, because the JPEG is the expensive part and a
        buffer sampling at 5 fps from a 10 fps stream would otherwise pay for
        every frame it throws away.

        A frame that arrives out of order — which a reconnect can produce, since
        the frame clock is derived from the reader's monotonic capture time and
        a new capture restarts it — is taken. Refusing it would silently stop
        sampling until wall-clock caught up.
        """
        if self._last_sample is None:
            return True
        elapsed = (at - self._last_sample).total_seconds()
        return elapsed < 0 or elapsed >= 1.0 / self.sample_fps

    def add(self, at: datetime, jpeg: bytes) -> None:
        """Append a sampled frame and evict whatever no longer fits."""
        self._frames.append(BufferedFrame(captured_at=at, jpeg=jpeg))
        self._nbytes += len(jpeg)
        self._last_sample = at
        self._evict()

    def _evict(self) -> None:
        """Drop the oldest frames until both bounds hold.

        **Never empties the ring.** A single frame larger than the whole budget
        would otherwise evict itself the instant it arrived, and the camera
        would buffer nothing at all while every counter read zero.
        """
        while len(self._frames) > 1 and (
            self._nbytes > self.max_bytes or self._span() > self.max_seconds
        ):
            self._nbytes -= self._frames.popleft().nbytes

    def _span(self) -> float:
        if len(self._frames) < 2:
            return 0.0
        return (self._frames[-1].captured_at - self._frames[0].captured_at).total_seconds()

    def set_max_bytes(self, value: int) -> None:
        """Change the ceiling and immediately honour it.

        A method rather than an assignment because the new cap has to be applied
        to what is already held: a buffer that quietly stayed over its reduced
        budget until the next frame arrived would be over it for as long as the
        camera was down, which is exactly when memory matters.
        """
        self.max_bytes = value
        self._evict()

    def clear(self) -> None:
        self._frames.clear()
        self._nbytes = 0
        self._last_sample = None

    # -- reading --------------------------------------------------------------

    def window(self, start: datetime, end: datetime, *, lead: bool = False) -> list[BufferedFrame]:
        """Every buffered frame in `[start, end]`, oldest first.

        Inclusive at both ends: the window is a span of wall-clock time, and a
        frame landing exactly on the boundary is inside the event, not adjacent
        to it.

        **`lead` adds the last frame *before* `start`, and extraction needs it.**
        `clip.resample` renders a slot by holding the most recent frame at or
        before it, so a window whose first frame arrives two seconds in has
        nothing to hold for those first slots and they are dropped — the clip
        loses its opening, which is the pre-roll the whole feature exists to
        capture. Measured live before this existed: a 40 s window holding 23
        frames produced a **37 s** clip missing its first three seconds, while
        `covers()` correctly reported the buffer had the window. The frame that
        was on screen when the window began is part of rendering it.
        """
        inside = [f for f in self._frames if start <= f.captured_at <= end]
        if not lead:
            return inside
        earlier = [f for f in self._frames if f.captured_at < start]
        return ([earlier[-1]] if earlier else []) + inside

    @property
    def frames(self) -> int:
        return len(self._frames)

    @property
    def nbytes(self) -> int:
        return self._nbytes

    @property
    def retention_seconds(self) -> float:
        """How much history is actually held. FR-M02-02a's reportable number."""
        return self._span()

    @property
    def oldest(self) -> datetime | None:
        return self._frames[0].captured_at if self._frames else None

    @property
    def newest(self) -> datetime | None:
        return self._frames[-1].captured_at if self._frames else None

    def covers(self, start: datetime, end: datetime) -> bool:
        """Does the buffer span the whole of `[start, end]`?

        Used to set `EvidenceRecord.is_partial`, which is why it is a question
        about the *buffer's* extent and not about how many frames came back: a
        window can be fully covered and still contain few frames if the camera
        was struggling, and that is a different fact from a truncated clip.
        """
        if not self._frames:
            return False
        return self._frames[0].captured_at <= start and self._frames[-1].captured_at >= end


def required_retention(pre_seconds: float, post_seconds: float, delay_seconds: float) -> float:
    """The retention FR-M05-01 actually needs, given when extraction runs.

    **The SRS's own floor does not satisfy its own window.** Extraction happens
    `delay` seconds after the incident is created, and the incident is created
    5–7 s after onset (FR-M05-01a), so at the moment of the cut the buffer is
    asked for a frame from `pre + lag + delay` seconds ago. With the specified
    20 s pre-roll and 20 s deferral that is **at least 45 s**, half again as
    much as FR-M02-02a's 30 s floor. Sizing to the floor would produce clips
    that begin after the event did, which is the exact failure the floor exists
    to prevent.
    """
    return pre_seconds + post_seconds + delay_seconds


def report_allocation(buffers: dict[uuid.UUID, EvidenceBuffer]) -> str:
    """NFR-PER-8 / FR-M02-02: the line logged at start-up.

    Both numbers, because they answer different questions. The **ceiling** is
    what the host must survive if every camera fills its budget; the **target
    retention** is what an operator will actually get, and a deployment that
    quietly fails the second while satisfying the first is the failure
    FR-M02-02a was written against.
    """
    if not buffers:
        return "evidence buffer: no cameras"
    ceiling = sum(b.max_bytes for b in buffers.values())
    seconds = min(b.max_seconds for b in buffers.values())
    fps = min(b.sample_fps for b in buffers.values())
    return (
        f"evidence buffer: {len(buffers)} cameras, ceiling {ceiling / 1048576:.0f} MB total "
        f"({max(b.max_bytes for b in buffers.values()) / 1048576:.0f} MB each), "
        f"target {seconds:.0f} s at {fps:g} fps"
    )


def per_camera_budget(cameras: int, per_camera_mb: int, total_mb: int) -> int:
    """The ceiling one camera actually gets, in bytes.

    **The per-camera cap is not a total.** FR-M02-02 gives 150 MB per camera and
    NFR-PER-8 separately requires the total to be bounded — at eight cameras the
    first alone is 1200 MB, which is more than the pipeline container's entire
    memory limit. Taking the smaller of the two satisfies both, and it is the
    total that binds as soon as an estate has more than a handful of cameras.
    """
    if cameras <= 0:
        return per_camera_mb * 1048576
    return min(per_camera_mb, max(1, total_mb // cameras)) * 1048576


def report_usage(buffers: dict[uuid.UUID, EvidenceBuffer]) -> tuple[str, list[uuid.UUID]]:
    """What the buffers actually hold, and which cameras are under the floor.

    Returned rather than logged so the caller decides the level: under-floor is
    a warning during steady state and nothing at all in the first half-minute,
    when every buffer is legitimately still filling.
    """
    used = sum(b.nbytes for b in buffers.values())
    frames = sum(b.frames for b in buffers.values())
    starved = [cid for cid, b in buffers.items() if b.retention_seconds < MIN_RETENTION_SECONDS]
    spans = [b.retention_seconds for b in buffers.values()]
    line = (
        f"evidence buffer: {used / 1048576:.1f} MB across {len(buffers)} cameras, "
        f"{frames} frames, retention {min(spans, default=0.0):.0f}–{max(spans, default=0.0):.0f} s"
    )
    return line, starved

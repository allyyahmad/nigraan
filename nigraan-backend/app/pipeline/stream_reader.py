"""M02 stream ingestion — one RTSP connection per camera. FR-M02-01/03/04/06/09.

**This module had no task in any phase.** Task 3.5 orchestrates "M02 frames",
task 4.4 buffers them, and nothing produced one: `cv2.VideoCapture` appeared
nowhere in the codebase. The gatekeeper, the motion stack and the zone rule
engine all take an `np.ndarray` that no code path could supply. Added as task
**3.4a**; the rest of M02 — the byte-budgeted ring buffer, `CAMERA_OFFLINE`
incidents and `coverage_gaps` — stays in Phase 4 where 4.4 already sits.

**A thread, not asyncio.** `cv2.VideoCapture.read()` is a blocking C call that
releases the GIL while it waits, so a thread per camera genuinely overlaps
decode with everything else; there is no async RTSP client here worth the
dependency. The runner is asyncio and reads the latest frame from a lock-guarded
slot, which costs it nothing.

**A latest-frame slot, not a queue.** If detection falls behind, an unbounded
queue grows until the host dies and a bounded one hands over frames that are
already history. For live surveillance the newest frame is the only one worth
having, so the slot overwrites. Note what this does *not* claim: FR-M02-07's
"without dropping frames" is about decode keeping up with the camera, which
`fps` measures — it is not a promise that every decoded frame reaches Tier-1,
which the gatekeeper's own frame skip already rules out by design.

**Reconnection is the normal case, not the error case.** Estate cameras sit on
PoE runs across a compound; brief drops are routine and a reader that needs
supervision after each one is useless unattended. FR-M02-01: retry fast, double,
cap at 30 s — so a camera that is genuinely gone is retried twice a minute
forever rather than being abandoned or hammered.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass

import cv2
import numpy as np

from app.models.camera import CameraStatus

log = logging.getLogger(__name__)


@dataclass(slots=True)
class StreamConfig:
    """Per-camera ingest settings."""

    # Decoded frames are downscaled to this before anything sees them.
    # FR-M02-03 permits downscaling at ingest where a sub-stream profile is not
    # available, and every consumer works at this scale or below: the motion
    # gate at 640x360, optical flow at 320x180.
    width: int = 640
    height: int = 360

    # FR-M02-01. The first retry is fast — a dropped TCP connection to a
    # healthy camera usually reopens immediately — then doubles to the cap.
    initial_backoff: float = 1.0
    max_backoff: float = 30.0

    # **Fallback only.** FR-M02-04's "nominal frame rate" is a property of the
    # stream, not of the system, and the stream declares it: the reader asks the
    # capture for `CAP_PROP_FPS` on connect and classifies against that. This
    # value is used only when a source reports nothing usable.
    #
    # A single global nominal is not a small error. The RTSP simulator publishes
    # at 10 fps, so with 25 hardcoded here every healthy camera reported
    # DEGRADED — and under FR-M02-04a camera state is a *security event*, so it
    # would have raised continuous noise about eight cameras that were fine.
    nominal_fps: float = 25.0
    degraded_ratio: float = 0.80

    # A source reporting something outside this is not reporting a frame rate.
    # Some RTSP servers answer 0, some answer 90000 (the RTP clock rate).
    min_credible_fps: float = 1.0
    max_credible_fps: float = 120.0

    # No frame for this long means the connection is dead even though the
    # socket has not said so — the failure a `read()` return code misses, and
    # the usual one when a camera reboots.
    stall_timeout: float = 10.0

    # Window over which the delivered rate is measured. Long enough not to flap
    # on one slow frame, short enough to notice inside an evaluation period.
    fps_window: int = 50

    # **A rate needs time to be a rate.** FFmpeg flushes its buffer on connect,
    # so the first frames arrive far faster than the camera sends them — a
    # 10 fps stream measured 429 fps in the first instant after connecting.
    # That never produced a wrong verdict (too fast reads HEALTHY, which is
    # correct) but it would put "429 fps" on M13's health surface, and SC-2's
    # published throughput figure must not be measured during the burst.
    min_measure_span: float = 1.0


def backoff_delay(attempt: int, config: StreamConfig) -> float:
    """Seconds to wait before retry number `attempt` (0-based).

    Pure, so the schedule can be checked without waiting for it. The cap is
    what makes this safe to run forever: without it, attempt 20 sleeps for
    twelve days and the camera never comes back after an outage.
    """
    from app.core.config import settings  # noqa: PLC0415

    # DEMO ONLY: the scripted demo restarts its video player; come back within a second, not 30.
    if settings.DEMO_MODE or settings.RECORDING_MODE:
        return config.initial_backoff
    if attempt <= 0:
        return config.initial_backoff
    return min(config.initial_backoff * (2**attempt), config.max_backoff)


def credible_nominal(reported: float | None, config: StreamConfig) -> float:
    """The stream's own declared rate, or the configured fallback.

    Separated so the "is this a frame rate at all" judgement is testable without
    a camera: sources answer 0 when they do not know, and some answer the RTP
    clock rate (90000) instead.
    """
    if reported is None or not (config.min_credible_fps <= reported <= config.max_credible_fps):
        return config.nominal_fps
    return reported


def classify_health(
    fps: float | None,
    connected: bool,
    config: StreamConfig,
    nominal: float | None = None,
) -> CameraStatus:
    """FR-M02-04, as arithmetic.

    Disconnected is OFFLINE regardless of the last measured rate — a stream
    that delivered 25 fps right up to the moment it died is not HEALTHY, and a
    rolling average would go on saying it was for another two seconds.

    **`fps is None` means "not measurable yet", which is not the same as zero.**
    A connection needs two arrivals before it has a rate at all, so treating the
    gap as 0 fps would report DEGRADED for the first frames of every connection
    and after every reconnect — flapping a healthy camera, and on a system where
    FR-M02-04a makes camera state a security event rather than a status light.
    Connected with no measurement is HEALTHY: the stream is up and there is no
    evidence against it.
    """
    if not connected:
        return CameraStatus.OFFLINE
    if fps is None:
        return CameraStatus.HEALTHY
    expected = config.nominal_fps if nominal is None else nominal
    if fps < expected * config.degraded_ratio:
        return CameraStatus.DEGRADED
    return CameraStatus.HEALTHY


@dataclass(slots=True)
class Frame:
    """One decoded frame and when it arrived."""

    image: np.ndarray
    captured_at: float
    # Monotonically increasing for the life of the reader. Lets a consumer tell
    # "no new frame yet" from "the same scene twice", which a timestamp cannot.
    sequence: int


@dataclass(slots=True)
class StreamStats:
    """What M13 and FR-M02-04's 30-second evaluation read."""

    connected: bool
    #: **Has this reader ever been connected?** A camera that has not come up
    #: yet is *starting*, not *lost*, and the two must not be recorded the same
    #: way: treating startup as loss raised a camera-loss security event for
    #: every camera on every restart.
    ever_connected: bool
    #: Seconds since `start()`, so a caller can tell "not up yet" from "not
    #: coming up".
    uptime: float
    #: None until two frames have arrived far enough apart to time.
    fps: float | None
    #: What the stream says it should deliver — what `status` is measured against.
    nominal_fps: float
    status: CameraStatus
    frames_decoded: int
    reconnects: int
    last_frame_at: float | None


class StreamReader:
    """One camera's connection. Start it, read `latest()`, stop it.

    **Thread-safe for one writer and many readers** (FR-M02-09), which is what
    M03 and M05 need: the decode thread replaces the slot, consumers read it.
    Frames are never mutated in place — each decode allocates — so a consumer
    holding a reference keeps a valid frame as the next one arrives, with no
    copy on the read path.
    """

    def __init__(
        self,
        camera_id: uuid.UUID,
        url: str,
        config: StreamConfig | None = None,
        *,
        capture_factory=None,
        clock=None,
    ) -> None:
        self._camera_id = camera_id
        #: `StageClock` for NFR-PER-3's published budget; `None` in tests.
        self._clock = clock
        self._url = url
        self._config = config or StreamConfig()
        # Injected so reconnect and stall handling can be driven by a fake
        # capture. Testing this against a real RTSP server would need a
        # network, a container and a way to make a camera fail on cue — none of
        # which would exercise the branches that matter.
        self._capture_factory = capture_factory or open_capture

        self._lock = threading.Lock()
        self._latest: Frame | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

        self._connected = False
        self._ever_connected = False
        self._started_at: float | None = None
        self._nominal = self._config.nominal_fps
        self._sequence = 0
        self._frames_decoded = 0
        self._reconnects = 0
        self._arrivals: deque[float] = deque(maxlen=self._config.fps_window)

    # -- lifecycle ------------------------------------------------------------

    @property
    def camera_id(self) -> uuid.UUID:
        return self._camera_id

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self._thread is not None:
            return
        self._stop.clear()
        self._started_at = time.monotonic()
        self._thread = threading.Thread(
            target=self._run, name=f"stream-{self._camera_id}", daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Idempotent, and safe to call more than once."""
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=timeout)

    def __enter__(self) -> StreamReader:
        self.start()
        return self

    def __exit__(self, *exc) -> None:
        self.stop()

    # -- the consumer side ----------------------------------------------------

    def latest(self) -> Frame | None:
        """The most recent decoded frame, or None before the first arrives."""
        with self._lock:
            return self._latest

    def stats(self) -> StreamStats:
        with self._lock:
            fps = self._measured_fps()
            connected = self._connected
            last = self._arrivals[-1] if self._arrivals else None
            return StreamStats(
                connected=connected,
                ever_connected=self._ever_connected,
                uptime=(time.monotonic() - self._started_at) if self._started_at else 0.0,
                fps=fps,
                nominal_fps=self._nominal,
                status=classify_health(fps, connected, self._config, self._nominal),
                frames_decoded=self._frames_decoded,
                reconnects=self._reconnects,
                last_frame_at=last,
            )

    def _measured_fps(self) -> float | None:
        """Delivered rate over the window, or None if not yet measurable.

        The caller holds the lock. A zero-width span is unmeasurable rather
        than infinitely fast: `time.monotonic()` is coarse on some platforms,
        and frames arriving inside one tick would otherwise divide by zero.
        """
        if len(self._arrivals) < 2:
            return None
        span = self._arrivals[-1] - self._arrivals[0]
        # Below the minimum span this is a decoder flush, not a frame rate.
        if span < self._config.min_measure_span:
            return None
        return (len(self._arrivals) - 1) / span

    # -- the decode thread ----------------------------------------------------

    def _run(self) -> None:
        attempt = 0
        connections = 0

        while not self._stop.is_set():
            capture = self._capture_factory(self._url)
            opened = capture is not None and capture.isOpened()

            if opened:
                self._adopt_nominal(capture)
                connections += 1
                if connections > 1:
                    # **Every reopen counts, not only those preceded by a
                    # failed connect.** The commonest fault on an estate is a
                    # stream that drops and is accepted again immediately;
                    # counting only the retried ones reports `reconnects: 0`
                    # for a camera cycling every two seconds, which is the one
                    # number an operator would use to find it.
                    self._reconnects += 1
                    log.info("camera %s: reconnected (connection %d)", self._camera_id, connections)
                delivered = self._pump(capture)
                capture.release()
                if delivered:
                    # A connection that actually produced frames clears the
                    # backoff; one that opened and delivered nothing does not.
                    attempt = 0
                    continue
                log.warning("camera %s: connection delivered no frames", self._camera_id)
            elif capture is not None:
                capture.release()

            # **Back off after a connection that yielded nothing, not only
            # after a refused one.** A camera that accepts TCP and sends no
            # video — rebooting, wrong path, out of licences — would otherwise
            # be reopened as fast as the CPU allows, hammering the camera and
            # burning a core on a stream that is down.
            delay = backoff_delay(attempt, self._config)
            attempt += 1
            log.warning(
                "camera %s: no video (attempt %d), retrying in %.0fs",
                self._camera_id,
                attempt,
                delay,
            )
            # `wait`, not `sleep`: a 30-second sleep would make shutdown take
            # 30 seconds, and `stop()` runs on every restart.
            self._stop.wait(delay)

        with self._lock:
            self._connected = False

    def _pump(self, capture) -> int:
        """Read until the stream fails or a stop is requested.

        Returns how many frames this connection delivered, which is what tells
        a working stream that ended from one that never started.
        """
        with self._lock:
            self._connected = True
            self._ever_connected = True
        last_ok = time.monotonic()
        delivered = 0

        while not self._stop.is_set():
            ok, image = capture.read()
            now = time.monotonic()
            if self._clock is not None:
                # Counted, not timed: the read blocks until the camera sends the
                # next frame, so its duration is mostly waiting. Decoding's CPU
                # is what `process_cores` holds beyond the timed stages.
                self._clock.add("decode", 0.0)

            if not ok or image is None:
                log.debug("camera %s: read failed after %d frames", self._camera_id, delivered)
                break

            if now - last_ok > self._config.stall_timeout:
                # Reached only when a read blocked past the timeout: the socket
                # is open, frames are not coming, and nothing else notices.
                log.warning("camera %s: stream stalled, reconnecting", self._camera_id)
                break
            last_ok = now

            self._publish(self._downscale(image), now)
            delivered += 1

        with self._lock:
            self._connected = False
        return delivered

    def _adopt_nominal(self, capture) -> None:
        """Take the stream's declared frame rate as the bar it is judged by."""
        try:
            reported = float(capture.get(cv2.CAP_PROP_FPS))
        except Exception:  # a fake or a backend that does not implement `get`
            reported = 0.0
        nominal = credible_nominal(reported, self._config)
        if nominal != self._nominal:
            log.info("camera %s: nominal rate %.1f fps", self._camera_id, nominal)
        with self._lock:
            self._nominal = nominal

    def _downscale(self, image: np.ndarray) -> np.ndarray:
        """Fit the frame inside the configured size, keeping its shape.

        **Never enlarged, never stretched.** Resizing every frame to exactly
        640x360 enlarged a 320x240 stream to nearly three times its pixels, which
        every stage after it then paid for (measured: the person detector at
        530-710 ms a call, the loop keeping up with 44-91 of 150 decoded frames
        a second across five cameras), and stretched 4:3 footage to 16:9, which
        no model here was trained on.
        """
        h, w = image.shape[:2]
        scale = min(self._config.width / w, self._config.height / h)
        if scale >= 1.0:
            return image
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        return cv2.resize(image, size, interpolation=cv2.INTER_AREA)

    def _publish(self, image: np.ndarray, at: float) -> None:
        with self._lock:
            self._sequence += 1
            self._frames_decoded += 1
            self._arrivals.append(at)
            self._latest = Frame(image=image, captured_at=at, sequence=self._sequence)


def open_capture(url: str):
    """`cv2.VideoCapture` over TCP with a one-frame internal buffer.

    **TCP, not UDP.** OpenCV defaults to UDP for RTSP, which on a congested
    estate LAN produces torn frames that decode without error and look like
    motion — the worst failure available here, because it feeds the gatekeeper
    garbage it cannot distinguish from a scene.

    **`CAP_PROP_BUFFERSIZE = 1`.** FFmpeg buffers ahead, so a consumer slower
    than the camera reads progressively older frames and the lag grows until
    the alert is about something that finished a minute ago.
    """
    import os

    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
    capture = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
    if capture.isOpened():
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return capture

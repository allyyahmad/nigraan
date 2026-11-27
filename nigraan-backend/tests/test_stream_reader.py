"""M02 stream ingestion — task 3.4a, FR-M02-01/03/04/09.

**Driven by a scripted fake capture, not a real RTSP server.** The branches
worth testing are the ones a healthy stream never reaches: a camera that
refuses the connection, one that dies mid-stream, one whose socket stays open
while frames stop arriving. Against a real server none of those can be produced
on cue, and a test that only ever sees a working camera tests nothing that
matters here.

No stack: threads, arrays and arithmetic.
"""

from __future__ import annotations

import threading
import time
import uuid

import numpy as np
import pytest

from app.models.camera import CameraStatus
from app.pipeline.stream_reader import (
    StreamConfig,
    StreamReader,
    backoff_delay,
    classify_health,
    credible_nominal,
)

CAMERA = uuid.uuid4()


def a_frame(value: int = 128, size=(720, 1280, 3)) -> np.ndarray:
    return np.full(size, value, dtype=np.uint8)


class FakeCapture:
    """A capture whose behaviour is scripted frame by frame.

    `script` is a list of `(ok, frame)`; once exhausted it reports failure,
    which is what a dead stream looks like to OpenCV.
    """

    def __init__(self, script, *, opens=True, fps=25.0) -> None:
        self._script = list(script)
        self._opens = opens
        self._fps = fps
        self.released = False
        self.properties: dict[int, float] = {}
        self.reads = 0

    def get(self, prop):
        import cv2

        return self._fps if prop == cv2.CAP_PROP_FPS else 0.0

    def isOpened(self) -> bool:  # noqa: N802 — the cv2 spelling
        return self._opens

    def read(self):
        self.reads += 1
        if self._script:
            return self._script.pop(0)
        # Block briefly rather than spinning: a real dead stream does not
        # return failure a million times a second, and a hot loop here would
        # make the test's timing meaningless.
        time.sleep(0.01)
        return False, None

    def set(self, prop, value):
        self.properties[prop] = value
        return True

    def release(self):
        self.released = True


def wait_for(predicate, timeout=3.0, interval=0.01) -> bool:
    """Poll until true. Threads make exact timing untestable; a deadline does
    not, and a sleep long enough to be safe would make the suite crawl."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


# -- the pure parts ----------------------------------------------------------


def test_backoff_starts_fast_and_doubles():
    config = StreamConfig(initial_backoff=1.0, max_backoff=30.0)
    assert [backoff_delay(i, config) for i in range(5)] == [1.0, 2.0, 4.0, 8.0, 16.0]


def test_the_first_retry_is_inside_the_five_second_requirement():
    """FR-M02-01: reconnect within 5 s."""
    assert backoff_delay(0, StreamConfig()) <= 5.0


def test_backoff_is_capped():
    """**Without the cap this is the bug that hides itself.** Attempt 20 would
    sleep for twelve days, so a camera that came back after a long outage would
    never be retried and the log would show nothing wrong."""
    config = StreamConfig()
    assert backoff_delay(50, config) == config.max_backoff
    assert all(backoff_delay(i, config) <= 30.0 for i in range(100))


@pytest.mark.parametrize(
    "fps,connected,expected",
    [
        (25.0, True, CameraStatus.HEALTHY),
        (20.0, True, CameraStatus.HEALTHY),  # exactly 80%
        (19.9, True, CameraStatus.DEGRADED),
        (0.0, True, CameraStatus.DEGRADED),
        (25.0, False, CameraStatus.OFFLINE),
        (None, False, CameraStatus.OFFLINE),
    ],
)
def test_health_classification(fps, connected, expected):
    assert classify_health(fps, connected, StreamConfig()) is expected


def test_an_unmeasured_rate_is_not_a_rate_of_zero():
    """**The difference between "slow" and "no reading yet".** A connection has
    no rate until two frames have arrived, and calling that 0 fps would report
    DEGRADED for the opening frames of every connection and after every
    reconnect — flapping a healthy camera, on a system where FR-M02-04a makes
    camera state a security event rather than a status light."""
    assert classify_health(None, True, StreamConfig()) is CameraStatus.HEALTHY
    assert classify_health(0.0, True, StreamConfig()) is CameraStatus.DEGRADED


def test_the_nominal_rate_comes_from_the_stream_not_a_constant():
    """**A global nominal is not a small error.** The RTSP simulator publishes
    at 10 fps; with 25 hardcoded, all seven working cameras reported DEGRADED —
    and FR-M02-04a makes camera state a *security event*, so that is continuous
    noise about cameras that are fine.
    """
    config = StreamConfig(nominal_fps=25.0)
    assert credible_nominal(10.0, config) == 10.0
    assert credible_nominal(30.0, config) == 30.0


@pytest.mark.parametrize("reported", [None, 0.0, -1.0, 90000.0, 0.2])
def test_an_incredible_reported_rate_falls_back(reported):
    """Sources answer 0 when they do not know, and some answer the RTP clock
    rate. Trusting 90000 would make every camera permanently DEGRADED."""
    config = StreamConfig(nominal_fps=25.0)
    assert credible_nominal(reported, config) == 25.0


def test_a_ten_fps_stream_delivering_ten_fps_is_healthy():
    """The exact case that was misreported in the running system."""
    config = StreamConfig(nominal_fps=25.0)
    assert classify_health(10.0, True, config, nominal=10.0) is CameraStatus.HEALTHY
    assert classify_health(10.0, True, config) is CameraStatus.DEGRADED, (
        "without the stream's own rate this is the old, wrong answer"
    )


def test_a_stream_falling_behind_its_own_rate_is_degraded():
    config = StreamConfig()
    assert classify_health(7.0, True, config, nominal=10.0) is CameraStatus.DEGRADED


def test_the_reader_adopts_the_streams_rate_on_connect():
    capture = FakeCapture([(True, a_frame())] * 30, fps=10.0)
    reader = StreamReader(
        CAMERA, "rtsp://x", StreamConfig(nominal_fps=25.0), capture_factory=lambda url: capture
    )
    with reader:
        assert wait_for(lambda: reader.stats().frames_decoded >= 2)
        assert reader.stats().nominal_fps == 10.0


def test_a_disconnected_stream_is_offline_whatever_it_last_delivered():
    """A camera that ran at 25 fps until the instant it died is not HEALTHY,
    and the rolling average would go on claiming it was."""
    assert classify_health(30.0, False, StreamConfig()) is CameraStatus.OFFLINE


# -- the reader --------------------------------------------------------------


def test_frames_are_downscaled_to_the_configured_size():
    """FR-M02-03's fallback: downscale at ingest. Every consumer works at this
    scale or below, and a 1280x720 frame through MOG2 costs four times as much
    for the same ratio."""
    capture = FakeCapture([(True, a_frame())] * 3)
    reader = StreamReader(
        CAMERA, "rtsp://x", StreamConfig(width=640, height=360), capture_factory=lambda url: capture
    )
    with reader:
        assert wait_for(lambda: reader.latest() is not None)
        frame = reader.latest()
    assert frame.image.shape == (360, 640, 3)


@pytest.mark.parametrize(
    ("size", "expected"),
    [
        ((240, 320, 3), (240, 320, 3)),  # already small: used as it is
        ((960, 1280, 3), (360, 480, 3)),  # 4:3 stays 4:3, fitted inside 640x360
    ],
)
def test_frames_are_never_enlarged_or_stretched(size, expected):
    """Enlarging a 320x240 stream to 640x360 cost every later stage nearly
    three times the pixels, and stretched 4:3 footage the models never saw."""
    capture = FakeCapture([(True, a_frame(size=size))] * 3)
    reader = StreamReader(
        CAMERA, "rtsp://x", StreamConfig(width=640, height=360), capture_factory=lambda url: capture
    )
    with reader:
        assert wait_for(lambda: reader.latest() is not None)
        frame = reader.latest()
    assert frame.image.shape == expected


def test_the_slot_holds_the_newest_frame():
    """A queue would hand a slow consumer frames that are already history."""
    script = [(True, a_frame(i)) for i in (10, 20, 30)]
    capture = FakeCapture(script)
    reader = StreamReader(CAMERA, "rtsp://x", capture_factory=lambda url: capture)
    with reader:
        assert wait_for(lambda: reader.latest() is not None and reader.latest().sequence == 3)
        assert int(reader.latest().image.mean()) == 30


def test_sequence_advances_so_a_consumer_can_tell_a_new_frame_from_a_repeat():
    """**Load-bearing for the runner.** Without it a pipeline polling faster
    than the camera re-processes one frame repeatedly, which teaches MOG2 the
    scene is static and makes optical flow read exactly zero — both gates go
    quiet on a busy camera."""
    capture = FakeCapture([(True, a_frame(i)) for i in range(5)])
    reader = StreamReader(CAMERA, "rtsp://x", capture_factory=lambda url: capture)
    with reader:
        assert wait_for(lambda: reader.latest() is not None and reader.latest().sequence >= 5)
    seen = reader.latest().sequence
    assert seen == 5


def test_nothing_is_published_before_the_first_frame():
    reader = StreamReader(
        CAMERA, "rtsp://x", capture_factory=lambda url: FakeCapture([], opens=False)
    )
    with reader:
        assert reader.latest() is None


def test_a_refused_connection_is_retried_not_fatal():
    attempts = []

    def factory(url):
        attempts.append(url)
        return FakeCapture([], opens=False)

    config = StreamConfig(initial_backoff=0.01, max_backoff=0.02)
    reader = StreamReader(CAMERA, "rtsp://down", config, capture_factory=factory)
    with reader:
        assert wait_for(lambda: len(attempts) >= 3)
    assert reader.stats().status is CameraStatus.OFFLINE


def test_a_refused_capture_is_released():
    """Otherwise every retry leaks an ffmpeg context, and a camera that is down
    overnight exhausts the host by morning."""
    captures = []

    def factory(url):
        capture = FakeCapture([], opens=False)
        captures.append(capture)
        return capture

    config = StreamConfig(initial_backoff=0.01, max_backoff=0.01)
    with StreamReader(CAMERA, "rtsp://down", config, capture_factory=factory):
        assert wait_for(lambda: len(captures) >= 2)
    assert all(c.released for c in captures[:-1])


def test_a_stream_that_dies_mid_flight_reconnects():
    """The normal case on an estate, not the error case."""
    captures = []

    def factory(url):
        # Each connection delivers two frames and then dies.
        capture = FakeCapture([(True, a_frame()), (True, a_frame())])
        captures.append(capture)
        return capture

    config = StreamConfig(initial_backoff=0.01, max_backoff=0.01)
    reader = StreamReader(CAMERA, "rtsp://flaky", config, capture_factory=factory)
    with reader:
        assert wait_for(lambda: reader.stats().reconnects >= 2, timeout=5.0)
    assert reader.stats().frames_decoded >= 4


def test_a_camera_that_accepts_connections_but_sends_no_video_is_backed_off():
    """**The hot loop.** A camera rebooting, on the wrong path, or out of
    licences accepts TCP and delivers nothing. If backoff applied only to a
    *refused* connection, this one would be reopened as fast as the CPU allows
    — hammering the camera and burning a core on a stream that is down, with
    the log growing by thousands of lines a minute.
    """
    opens = []

    def factory(url):
        opens.append(time.monotonic())
        return FakeCapture([], opens=True)  # connects, then delivers nothing

    config = StreamConfig(initial_backoff=0.4, max_backoff=0.4)
    reader = StreamReader(CAMERA, "rtsp://silent", config, capture_factory=factory)
    with reader:
        assert wait_for(lambda: len(opens) >= 2, timeout=3.0)
        time.sleep(1.0)
        attempts = len(opens)

    # ~0.4 s of backoff plus ~10 ms of reading means a handful of attempts.
    # Without the backoff this is in the hundreds.
    assert attempts < 12, f"reopened {attempts} times in ~1.4s — no backoff is being applied"


def test_a_reader_stops_promptly_while_waiting_to_reconnect():
    """`Event.wait`, not `sleep`. With a 30-second backoff a `sleep` would make
    every shutdown take half a minute, and `stop()` runs on every restart."""
    config = StreamConfig(initial_backoff=30.0, max_backoff=30.0)
    reader = StreamReader(
        CAMERA, "rtsp://down", config, capture_factory=lambda url: FakeCapture([], opens=False)
    )
    reader.start()
    assert wait_for(lambda: reader.stats().status is CameraStatus.OFFLINE)

    started = time.monotonic()
    reader.stop(timeout=5.0)
    assert time.monotonic() - started < 2.0, "stop waited out the backoff"
    assert not reader.is_running


def test_stop_is_idempotent():
    reader = StreamReader(
        CAMERA, "rtsp://x", capture_factory=lambda url: FakeCapture([(True, a_frame())])
    )
    reader.start()
    reader.stop()
    reader.stop()


def test_the_measured_rate_reflects_real_arrivals():
    """FR-M02-04 classifies on this number, so it has to be measured rather
    than assumed from the camera's advertised rate.

    Frames are paced: a fake capture returning instantly delivers a window of
    them inside one tick of `time.monotonic()`, which on Windows is 15.6 ms —
    and a rate measured across a zero-width span is not a rate.
    """

    class PacedCapture(FakeCapture):
        def read(self):
            time.sleep(0.01)  # ~100 fps, comfortably above clock resolution
            return super().read()

    # `min_measure_span` lowered so this test is about the arithmetic and not
    # about the burst guard, which has its own test above. At the production
    # default a 100 fps fake fills its window inside a tenth of a second and
    # would correctly report "not measurable yet".
    config = StreamConfig(nominal_fps=25.0, fps_window=10, min_measure_span=0.05)
    capture = PacedCapture([(True, a_frame())] * 60)
    reader = StreamReader(CAMERA, "rtsp://x", config, capture_factory=lambda url: capture)
    with reader:
        assert wait_for(lambda: (reader.stats().fps or 0) > 0, timeout=5.0)
        stats = reader.stats()

    assert stats.fps > 20, f"paced at ~100 fps but measured {stats.fps}"
    assert stats.status is CameraStatus.HEALTHY


def test_a_decoder_flush_is_not_reported_as_a_frame_rate():
    """**Measured in production: a 10 fps stream read 429 fps.**

    FFmpeg buffers ahead and dumps what it has the moment a reader attaches, so
    the opening frames arrive as fast as the CPU can decode them. It never
    produced a wrong health verdict — too fast reads HEALTHY, which is correct
    for a connected stream — but it would show an operator "429 fps", and
    SC-2's published throughput figure must not be taken during the burst.
    """
    config = StreamConfig(min_measure_span=1.0, fps_window=50)
    capture = FakeCapture([(True, a_frame())] * 40)  # returns instantly
    reader = StreamReader(CAMERA, "rtsp://x", config, capture_factory=lambda url: capture)
    with reader:
        assert wait_for(lambda: reader.stats().frames_decoded >= 30)
        stats = reader.stats()

    assert stats.fps is None, f"a sub-second burst reported {stats.fps} fps"
    assert stats.status is CameraStatus.HEALTHY, "and it must still read as connected"


def test_a_freshly_connected_camera_is_not_reported_degraded():
    """The regression the None/0.0 distinction exists for."""
    capture = FakeCapture([(True, a_frame())])
    reader = StreamReader(CAMERA, "rtsp://x", capture_factory=lambda url: capture)
    with reader:
        assert wait_for(lambda: reader.stats().frames_decoded >= 1)
        stats = reader.stats()
    assert stats.fps is None
    assert stats.status is CameraStatus.HEALTHY


def test_reading_from_another_thread_is_safe():
    """FR-M02-09: one writer, many readers — M03 and M05 both consume this."""
    # **Ten frames, reused**, not four hundred: 400 distinct 720p frames were
    # 1.1 GB, over the test container's 640 MB, and the suite was killed when
    # the VM had no swap left. The readers need frames arriving, not new memory.
    pool = [a_frame(value) for value in range(10)]
    capture = FakeCapture([(True, pool[i % len(pool)]) for i in range(400)])
    reader = StreamReader(CAMERA, "rtsp://x", capture_factory=lambda url: capture)
    seen: list[int] = []
    errors: list[BaseException] = []

    def consume():
        try:
            # Read for a fixed window rather than a fixed count: 200 dict
            # lookups finish in microseconds, well before the decode thread has
            # resized its first 720p frame, so a count-bounded consumer can
            # legitimately observe nothing and fail for no reason.
            deadline = time.monotonic() + 0.5
            while time.monotonic() < deadline:
                frame = reader.latest()
                if frame is not None:
                    # Touch the array: a torn read would show up here, not in
                    # the reference handed over.
                    seen.append(int(frame.image[0, 0, 0]))
        except BaseException as err:  # noqa: BLE001
            errors.append(err)

    with reader:
        assert wait_for(lambda: reader.latest() is not None)
        consumers = [threading.Thread(target=consume) for _ in range(4)]
        for thread in consumers:
            thread.start()
        for thread in consumers:
            thread.join(timeout=5)

    assert not errors, errors
    assert seen


def test_a_reader_that_has_never_connected_says_so():
    """**Starting is not the same as lost**, and the health recorder needs to
    tell them apart.

    A reader reports OFFLINE before its first connection, which is correct for
    the stream — but recording that as a coverage loss raised a `CAMERA_OFFLINE`
    security event for every camera on every restart. Measured against the real
    stack: 7 of 9 stored gaps were under 30 seconds, all of them restarts.
    """
    reader = StreamReader(
        CAMERA,
        "rtsp://down",
        StreamConfig(initial_backoff=0.01, max_backoff=0.01),
        capture_factory=lambda url: FakeCapture([], opens=False),
    )
    with reader:
        assert wait_for(lambda: reader.stats().status is CameraStatus.OFFLINE)
        # **Polled, not read once, and the reason is the clock.** `uptime` is a
        # difference of `time.monotonic()`, whose resolution on Windows is
        # `GetTickCount64()` at **15.625 ms** — and this reader reaches OFFLINE
        # in well under one tick, so a single read returns exactly 0.0. It
        # failed four runs in six locally and never once in CI, which is Linux
        # and nanosecond-resolution: a suite that is flaky only on the machine
        # the work happens on is worse than one that is flaky everywhere.
        measurable = wait_for(lambda: reader.stats().uptime > 0)
        stats = reader.stats()

    assert stats.ever_connected is False, "it has never been up"
    assert measurable, "but it has been trying, and for how long is the question"
    assert stats.uptime > 0


def test_a_reader_that_has_been_up_remembers_it():
    """After a real connection, a later drop *is* a loss — which is the case the
    grace window must not suppress."""
    captures = []

    def factory(url):
        capture = FakeCapture([(True, a_frame()), (True, a_frame())])
        captures.append(capture)
        return capture

    reader = StreamReader(
        CAMERA,
        "rtsp://flaky",
        StreamConfig(initial_backoff=0.01, max_backoff=0.01),
        capture_factory=factory,
    )
    with reader:
        assert wait_for(lambda: reader.stats().frames_decoded >= 2)
        assert reader.stats().ever_connected is True

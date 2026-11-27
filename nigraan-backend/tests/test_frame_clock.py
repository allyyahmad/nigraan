"""`FrameClock`: frames' wall-clock times in capture order, never backwards."""

from datetime import datetime, timedelta, timezone

from app.pipeline.frame_clock import REANCHOR_SECONDS, FrameClock

T0 = datetime(2026, 11, 3, 16, 0, tzinfo=timezone.utc)


class Clocks:
    """A wall clock and a monotonic one that read at slightly different
    instants, the way two calls a microsecond apart do on Windows, where
    `time.monotonic()` advances in ~15.6 ms ticks."""

    def __init__(self) -> None:
        self.mono = 100.0
        self.jitter = 0.0  # wall minus the true instant

    def wall(self) -> datetime:
        return T0 + timedelta(seconds=self.mono + self.jitter)


def test_frames_keep_their_capture_order_under_jitter():
    """The case that reset Tier-2's clip: two frames 5 ms apart, the clocks
    read with ±9 ms of disagreement. Per-frame conversion reversed them."""
    clocks = Clocks()
    clock = FrameClock(wall=clocks.wall, mono=lambda: clocks.mono)
    stamps = []
    for i, jitter in enumerate([0.009, -0.009, 0.004, -0.006, 0.009, -0.009]):
        clocks.mono = 100.0 + i * 0.005
        clocks.jitter = jitter
        stamps.append(clock.to_utc(clocks.mono))
    assert stamps == sorted(stamps)
    assert stamps[1] - stamps[0] == timedelta(seconds=0.005)


def test_the_naive_conversion_would_have_reversed_them():
    """The mutation, kept as a test: what the runner did before."""
    clocks = Clocks()
    naive = []
    for i, jitter in enumerate([0.009, -0.009]):
        clocks.mono = 100.0 + i * 0.005
        clocks.jitter = jitter
        naive.append(clocks.wall() - timedelta(seconds=clocks.mono - clocks.mono))
    assert naive[1] < naive[0]


def test_a_real_clock_change_is_followed():
    """Setting the system clock is the truth, not jitter: event times follow."""
    clocks = Clocks()
    clock = FrameClock(wall=clocks.wall, mono=lambda: clocks.mono)
    before = clock.to_utc(clocks.mono)
    clocks.mono += 1.0
    clocks.jitter = REANCHOR_SECONDS + 60  # the clock was set a minute ahead
    after = clock.to_utc(clocks.mono)
    assert after - before > timedelta(seconds=60)


def test_a_frame_is_stamped_when_it_was_captured_not_when_processed():
    clocks = Clocks()
    clock = FrameClock(wall=clocks.wall, mono=lambda: clocks.mono)
    clocks.mono = 200.0
    assert clock.to_utc(198.5) == T0 + timedelta(seconds=198.5)

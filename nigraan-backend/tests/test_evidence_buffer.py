"""The rolling pre-incident buffer — FR-M02-02/02a, task 4.4.

Three things carry the weight, and each of them is a way the buffer can look
perfectly healthy while being useless.

**The floor, because bytes alone do not guarantee footage.** FR-M02-02a exists
because a conforming byte-budgeted buffer can silently yield a two-second
pre-roll. `retention_seconds` is the number that catches that, so it is asserted
against real eviction rather than computed from the configuration.

**The eviction order, because the wrong end is a plausible mistake.** A ring
that dropped the *newest* frame when full would stay inside its budget, report
the right size, and hold only the approach — every clip ending before the event.

**`covers()`, because `is_partial` is derived from it.** A buffer that answers
"yes I have that window" when it has half of it produces a clip a reviewer reads
as the whole event.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.pipeline.evidence_buffer import (
    MIN_RETENTION_SECONDS,
    EvidenceBuffer,
    per_camera_budget,
    report_allocation,
    report_usage,
    required_retention,
)

T0 = datetime(2026, 9, 11, 3, 0, tzinfo=timezone.utc)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def feed(buffer: EvidenceBuffer, *, seconds: float, fps: float, size: int = 1000) -> int:
    """Offer frames at `fps` for `seconds`, as a camera would. Returns kept count."""
    kept = 0
    # Counted, not accumulated: `moment += 1/fps` five times a second drifts far
    # enough by the sixtieth second to land the last frame at 59.8 and make an
    # assertion about the newest frame fail for a reason that is not the code's.
    for index in range(int(round(seconds * fps)) + 1):
        moment = at(index / fps)
        if buffer.due(moment):
            buffer.add(moment, b"x" * size)
            kept += 1
    return kept


# -- sampling ----------------------------------------------------------------


def test_it_samples_down_to_the_configured_rate():
    """A 10 fps stream must not fill the ring at 10 fps.

    The buffer is sized in seconds; taking every frame would halve the retention
    while every byte counter still looked correct.
    """
    buffer = EvidenceBuffer(max_seconds=600, sample_fps=5.0)
    kept = feed(buffer, seconds=10.0, fps=10.0)
    assert kept == pytest.approx(51, abs=2), "10 s at 5 fps is ~50 frames, not ~100"


def test_the_first_frame_is_always_taken():
    """Otherwise a camera delivering slower than the sample rate buffers nothing
    at all until its second frame, and a camera delivering once every two
    seconds never starts."""
    buffer = EvidenceBuffer()
    assert buffer.due(at(0))


def test_a_frame_from_the_past_is_taken_rather_than_refused():
    """A reconnect restarts the reader's capture clock, so the wall-clock time
    derived from it can step backwards. Refusing those frames would stop
    sampling until real time caught up — silently, for as long as the jump."""
    buffer = EvidenceBuffer(sample_fps=5.0)
    buffer.add(at(100), b"x")
    assert buffer.due(at(10)), "a backwards jump must not stall sampling"


# -- eviction ----------------------------------------------------------------


def test_retention_is_bounded_by_duration():
    buffer = EvidenceBuffer(max_seconds=75.0, sample_fps=5.0)
    feed(buffer, seconds=200.0, fps=5.0)
    assert buffer.retention_seconds == pytest.approx(75.0, abs=0.5)


def test_it_evicts_the_oldest_not_the_newest():
    """**The mistake that would pass every size assertion.** A ring dropping the
    newest frame keeps the approach and loses the event, so every clip would end
    just before the thing worth watching."""
    buffer = EvidenceBuffer(max_seconds=10.0, sample_fps=5.0)
    feed(buffer, seconds=60.0, fps=5.0)
    assert buffer.newest == at(60.0), "the most recent frame must survive"
    assert buffer.oldest >= at(49.0), "and the oldest must have been dropped"


def test_the_byte_ceiling_binds_when_frames_are_large():
    """FR-M02-02's cap is a hard memory limit, not a target."""
    buffer = EvidenceBuffer(max_bytes=100_000, max_seconds=600.0, sample_fps=5.0)
    feed(buffer, seconds=120.0, fps=5.0, size=10_000)
    assert buffer.nbytes <= 100_000
    assert buffer.frames == 10


def test_a_frame_bigger_than_the_whole_budget_is_still_held():
    """Evicting it would leave the camera buffering nothing while every counter
    read zero — a camera that looks configured and is blind."""
    buffer = EvidenceBuffer(max_bytes=1000)
    buffer.add(at(0), b"x" * 50_000)
    assert buffer.frames == 1


def test_nbytes_tracks_eviction_rather_than_only_addition():
    """An accumulator that is incremented on add and not decremented on evict
    grows forever and makes the cap fire on every frame."""
    buffer = EvidenceBuffer(max_seconds=5.0, sample_fps=5.0)
    feed(buffer, seconds=60.0, fps=5.0, size=1000)
    assert buffer.nbytes == buffer.frames * 1000


# -- reading -----------------------------------------------------------------


def test_the_window_is_inclusive_at_both_ends():
    """A frame landing exactly on the boundary is inside the event."""
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    feed(buffer, seconds=30.0, fps=5.0)
    frames = buffer.window(at(10.0), at(20.0))
    assert frames[0].captured_at == at(10.0)
    assert frames[-1].captured_at == at(20.0)


def test_a_window_outside_the_buffer_returns_nothing():
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    feed(buffer, seconds=30.0, fps=5.0)
    assert buffer.window(at(100.0), at(120.0)) == []


def test_covers_is_false_when_the_buffer_starts_too_late():
    """**What `is_partial` is derived from.** The buffer holds 0–30 s; asked for
    −20–20 s it has most of the frames and none of the beginning."""
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    feed(buffer, seconds=30.0, fps=5.0)
    assert buffer.window(at(-20.0), at(20.0)), "it does have frames in range"
    assert not buffer.covers(at(-20.0), at(20.0)), "but not the whole window"


def test_covers_is_true_when_the_window_sits_inside_the_buffer():
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    feed(buffer, seconds=100.0, fps=5.0)
    assert buffer.covers(at(20.0), at(60.0))


def test_an_empty_buffer_covers_nothing():
    assert not EvidenceBuffer().covers(at(0), at(1))


# -- FR-M02-02a's arithmetic -------------------------------------------------


def test_the_srs_floor_does_not_satisfy_the_srs_window():
    """**The finding this function exists to record.**

    FR-M02-02a sets a 30 s floor. FR-M05-01 wants `onset ∓ 20 s`, cut
    FR-M05-01b's 20 s post-roll after an incident that FR-M05-01a says arrives
    5–7 s late. A buffer sized to the floor is asked, at the moment of the cut,
    for a frame it dropped fifteen seconds ago.
    """
    needed = required_retention(pre_seconds=20.0, post_seconds=20.0, delay_seconds=20.0)
    assert needed == 60.0
    assert needed > MIN_RETENTION_SECONDS, "the floor is not enough for the window"


def test_the_configured_default_clears_the_requirement():
    from app.core.config import settings

    needed = required_retention(
        settings.EVIDENCE_PRE_SECONDS,
        settings.EVIDENCE_POST_SECONDS,
        settings.EVIDENCE_EXTRACT_DELAY_SECONDS,
    )
    assert settings.EVIDENCE_BUFFER_SECONDS >= needed, (
        "the buffer must outlast the window plus the deferral, or clips begin after the event did"
    )


# -- NFR-PER-8: reported, not assumed ----------------------------------------


def test_allocation_reports_the_ceiling_and_the_target():
    import uuid

    buffers = {uuid.uuid4(): EvidenceBuffer(max_bytes=150 * 1048576) for _ in range(8)}
    line = report_allocation(buffers)
    assert "8 cameras" in line
    assert "1200 MB total" in line, "the total across cameras, which is what bounds the host"
    assert "150 MB each" in line


def test_usage_names_the_cameras_under_the_floor():
    """FR-M02-02a's failure is *quiet*, so the report has to name names."""
    import uuid

    starving, healthy = uuid.uuid4(), uuid.uuid4()
    buffers = {
        starving: EvidenceBuffer(max_seconds=600.0, sample_fps=5.0),
        healthy: EvidenceBuffer(max_seconds=600.0, sample_fps=5.0),
    }
    feed(buffers[starving], seconds=4.0, fps=5.0)
    feed(buffers[healthy], seconds=90.0, fps=5.0)

    _line, starved = report_usage(buffers)
    assert starved == [starving]


def test_reporting_an_empty_estate_does_not_raise():
    """Called at start-up, where a misconfigured deployment has no cameras yet —
    and a crash in the reporting path would take the pipeline with it."""
    assert "no cameras" in report_allocation({})
    line, starved = report_usage({})
    assert starved == []
    assert "0.0 MB" in line


def test_a_zero_sample_rate_is_refused_at_construction():
    """Rather than dividing by zero on the first frame of the first camera."""
    with pytest.raises(ValueError, match="positive"):
        EvidenceBuffer(sample_fps=0)


# -- NFR-PER-8's total, which the per-camera ceiling is not -------------------


def test_the_total_binds_before_the_per_camera_ceiling_does():
    """**The finding this function exists to record.**

    FR-M02-02 allows 150 MB per camera and NFR-PER-8 separately requires the
    total to be bounded. Those are different numbers, and at eight cameras the
    first alone is **1200 MB** — more than the pipeline container's entire
    `mem_limit: 1g`, before the ~690 MB OpenCV, ONNX Runtime and eight readers
    already hold. A per-camera cap that can only be reached by being OOM-killed
    first is not a bound.
    """
    budget = per_camera_budget(cameras=8, per_camera_mb=150, total_mb=128)
    assert budget == 16 * 1048576
    assert budget * 8 <= 128 * 1048576, "the estate total is what has to fit"


def test_the_per_camera_ceiling_still_binds_on_a_small_estate():
    """FR-M02-02's 150 MB is a real ceiling, not a target to divide up: two
    cameras must not be handed 64 MB each just because the total allows it."""
    assert per_camera_budget(cameras=1, per_camera_mb=150, total_mb=1000) == 150 * 1048576


def test_no_camera_is_budgeted_to_nothing():
    """A large estate divides the total finely, and a budget that rounded to
    zero would evict every frame the moment it arrived."""
    assert per_camera_budget(cameras=500, per_camera_mb=150, total_mb=128) > 0


def test_an_empty_estate_does_not_divide_by_zero():
    assert per_camera_budget(cameras=0, per_camera_mb=150, total_mb=128) == 150 * 1048576


def test_lowering_the_ceiling_evicts_immediately():
    """**Not on the next frame.** A camera that goes down while over a reduced
    budget would otherwise hold the excess for as long as it stayed down —
    which is exactly when the memory is wanted elsewhere."""
    buffer = EvidenceBuffer(max_bytes=1_000_000, max_seconds=600.0, sample_fps=5.0)
    feed(buffer, seconds=60.0, fps=5.0, size=10_000)
    assert buffer.nbytes > 100_000

    buffer.set_max_bytes(100_000)

    assert buffer.nbytes <= 100_000, "the new ceiling applies to what is already held"


def test_the_configured_total_fits_the_pipeline_container():
    """The compose file gives the pipeline `mem_limit: 1g` and it already uses
    ~690 MB for OpenCV, ONNX Runtime and eight readers. A buffer budget that
    did not leave room for that would be an OOM kill, not a cap."""
    from app.core.config import settings

    assert settings.EVIDENCE_BUFFER_TOTAL_MB <= 256, (
        "the pipeline container has 1 GiB and ~690 MB of it is already spoken for"
    )


# -- the lead frame, without which a clip loses its opening -------------------


def test_the_window_can_include_the_frame_that_preceded_it():
    """**The defect this exists for.** `clip.resample` renders a slot by holding
    the most recent frame at or before it. A window whose first frame arrives
    two seconds in has nothing to hold for those slots, so they are dropped and
    the clip loses its opening — the pre-roll the feature exists to capture.

    Measured live before the fix: a 40 s window holding 23 frames produced a
    **37 s** clip missing its first three seconds, while `covers()` correctly
    reported the buffer had the window. Coverage was right; the slice was wrong.
    """
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    buffer.add(at(0.0), b"before")
    buffer.add(at(12.0), b"inside")

    plain = buffer.window(at(10.0), at(20.0))
    with_lead = buffer.window(at(10.0), at(20.0), lead=True)

    assert [f.jpeg for f in plain] == [b"inside"]
    assert [f.jpeg for f in with_lead] == [b"before", b"inside"]


def test_the_lead_is_the_nearest_earlier_frame_not_the_oldest():
    """Holding the *oldest* frame in the buffer would open the clip on
    something from a minute before the event."""
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    for index, payload in enumerate((b"ancient", b"old", b"recent")):
        buffer.add(at(index * 2.0), payload)

    lead = buffer.window(at(10.0), at(20.0), lead=True)
    assert [f.jpeg for f in lead] == [b"recent"]


def test_asking_for_a_lead_that_does_not_exist_is_not_an_error():
    """The buffer may genuinely start inside the window — which is what
    `is_partial` records."""
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    buffer.add(at(12.0), b"inside")
    assert [f.jpeg for f in buffer.window(at(10.0), at(20.0), lead=True)] == [b"inside"]


def test_the_lead_is_off_by_default():
    """Every other caller wants the frames *in* the window; a silent extra
    frame would shift any count taken from it."""
    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    buffer.add(at(0.0), b"before")
    buffer.add(at(12.0), b"inside")
    assert len(buffer.window(at(10.0), at(20.0))) == 1

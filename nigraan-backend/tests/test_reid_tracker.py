"""The IoU tracker and its rate bound — FR-M04-02, task 5.10.

The requirement is a *cost* bound, so most of these measure cost rather than
correctness: how many embeddings does a person walking through a camera for
thirty seconds actually trigger? A tracker that associates perfectly and still
embeds every frame has failed this requirement completely.

Time is injected everywhere. A rate limiter tested with `sleep` is a slow test
that passes on a fast machine and fails on a loaded one, and this suite already
runs against a live stack.
"""

from __future__ import annotations

from app.pipeline.reid.tracker import (
    DEFAULT_INTERVAL_S,
    IoUTracker,
    iou,
)


def walk(tracker: IoUTracker, *, seconds: float, fps: float, box=(100.0, 100.0, 50.0, 120.0)):
    """One person crossing the frame. Returns how many embeddings were asked for."""
    frames = int(seconds * fps)
    embedded = 0
    for n in range(frames):
        x = 100.0 + n * 2.0  # a steady walk, so consecutive boxes overlap
        moment = n / fps
        for a in tracker.update([(x, box[1], box[2], box[3])], now=moment):
            embedded += a.should_embed
    return embedded


# ── the bound itself ──────────────────────────────────────────────────────────


def test_one_person_for_thirty_seconds_costs_fifteen_embeddings():
    """**The requirement, stated as a number.** At 10 fps that person appears in
    300 frames; embedding each one is what FR-M04-02 calls prohibitive."""
    tracker = IoUTracker()
    embedded = walk(tracker, seconds=30.0, fps=10.0)
    assert 15 <= embedded <= 16, f"expected ~15 embeddings over 30 s, got {embedded}"


def test_the_frame_rate_does_not_change_the_cost():
    """The bound is per *second*, not per frame. Doubling the frame rate must
    not double the CPU this stage spends."""
    slow = walk(IoUTracker(), seconds=20.0, fps=5.0)
    fast = walk(IoUTracker(), seconds=20.0, fps=20.0)
    assert abs(slow - fast) <= 1, f"{slow} at 5 fps vs {fast} at 20 fps"


def test_a_new_track_is_embedded_immediately():
    """Waiting 2 s to embed somebody who just walked in would lose the crop that
    matters most — the one where they are still near the edge of frame."""
    tracker = IoUTracker()
    (first,) = tracker.update([(0.0, 0.0, 10.0, 20.0)], now=0.0)
    assert first.should_embed and first.is_new_track


def test_the_interval_is_configurable():
    """FR-M04-02 says "(configurable)", and O-11 records `ai_config` already
    carrying the field."""
    tracker = IoUTracker(interval_s=0.5)
    assert walk(tracker, seconds=10.0, fps=10.0) >= 19


def test_retune_changes_the_rate_without_losing_tracks():
    """**In place, not rebuilt.** A rebuilt tracker treats everyone in frame as
    new and pays a full round of embeddings on the next frame — a CPU spike
    caused by changing a threshold."""
    tracker = IoUTracker()
    tracker.update([(0.0, 0.0, 10.0, 20.0)], now=0.0)
    live_before = tracker.live

    tracker.retune(interval_s=10.0)

    assert tracker.live == live_before, "retune must not drop tracks"
    # 1.5 s, not 3 s: `max_age_s` is 2 s, so a longer gap expires the track for
    # an unrelated and correct reason and the test stops measuring retune. The
    # first draft used 3 s and failed on exactly that.
    (again,) = tracker.update([(1.0, 0.0, 10.0, 20.0)], now=1.5)
    assert not again.is_new_track, "the track should have survived retune"
    assert not again.should_embed, "1.5 s into a 10 s interval should not embed"


# ── association ───────────────────────────────────────────────────────────────


def test_a_person_moving_smoothly_stays_one_track():
    tracker = IoUTracker()
    for n in range(20):
        tracker.update([(100.0 + n * 2.0, 100.0, 50.0, 120.0)], now=n / 10.0)
    assert tracker.live == 1


def test_two_separated_people_are_two_tracks():
    tracker = IoUTracker()
    tracker.update([(0.0, 0.0, 40.0, 100.0), (500.0, 0.0, 40.0, 100.0)], now=0.0)
    assert tracker.live == 2


def test_the_best_overlap_wins_rather_than_the_first():
    """**Greedy by descending IoU, not first-come.** Taking the first track over
    the threshold lets a poorly-overlapping detection claim a track a later one
    matches better; the loser then opens a spurious track, which costs an
    embedding immediately.
    """
    tracker = IoUTracker()
    tracker.update([(0.0, 0.0, 100.0, 100.0)], now=0.0)

    # Two candidates: a poor overlap listed first, an excellent one second.
    result = tracker.update([(60.0, 0.0, 100.0, 100.0), (2.0, 0.0, 100.0, 100.0)], now=0.1)
    best = next(a for a in result if a.box[0] == 2.0)
    poor = next(a for a in result if a.box[0] == 60.0)

    assert not best.is_new_track, "the better overlap should have kept the track"
    assert poor.is_new_track, "the worse overlap should have opened a new one"


def test_a_track_expires_when_the_person_leaves():
    tracker = IoUTracker()
    tracker.update([(0.0, 0.0, 10.0, 20.0)], now=0.0)
    tracker.update([], now=10.0)
    assert tracker.live == 0


def test_a_one_frame_flicker_does_not_cost_a_second_embedding():
    """A detector that drops a person for a single frame is normal. Paying for a
    fresh embedding every time it happens would undo the bound."""
    tracker = IoUTracker()
    tracker.update([(0.0, 0.0, 40.0, 100.0)], now=0.0)
    tracker.update([], now=0.1)
    (back,) = tracker.update([(1.0, 0.0, 40.0, 100.0)], now=0.2)

    assert not back.is_new_track
    assert not back.should_embed


def test_an_empty_frame_is_not_an_error():
    assert IoUTracker().update([], now=0.0) == []


# ── the geometry ──────────────────────────────────────────────────────────────


def test_iou_of_identical_boxes_is_one():
    assert iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0


def test_iou_of_disjoint_boxes_is_zero():
    assert iou((0, 0, 10, 10), (100, 100, 10, 10)) == 0.0


def test_iou_of_touching_boxes_is_zero():
    """Edge-adjacent boxes share a boundary and no area. A naive
    `max(0, right - left)` that forgot the `max` would report a negative
    overlap and, divided by a union, a negative IoU."""
    assert iou((0, 0, 10, 10), (10, 0, 10, 10)) == 0.0


def test_iou_is_symmetric():
    a, b = (0, 0, 10, 10), (5, 5, 10, 10)
    assert iou(a, b) == iou(b, a)


def test_a_degenerate_box_does_not_divide_by_zero():
    """A detector can emit a zero-area box; a crash in the pipeline is a far
    worse outcome than a meaningless similarity."""
    assert iou((0, 0, 0, 0), (0, 0, 10, 10)) == 0.0


def test_the_default_interval_is_the_requirement():
    assert DEFAULT_INTERVAL_S == 2.0

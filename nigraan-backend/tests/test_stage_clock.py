"""The pipeline's stage budget — NFR-PER-3/5's "measured and published"."""

from __future__ import annotations

import time

from app.pipeline.stage_clock import ProcessCpu, StageClock, summarise, timed


def test_calls_and_seconds_add_up_per_stage():
    clock = StageClock()
    clock.add("person", 0.020)
    clock.add("person", 0.030)
    clock.add("tier1", 0.010)
    assert clock.take() == {"person": (2, 0.050), "tier1": (1, 0.010)}
    assert clock.take() == {}, "taking starts the window again"


def test_a_timed_block_is_counted_even_when_it_raises():
    clock = StageClock()
    try:
        with clock.time("chaos"):
            raise RuntimeError("bad frame")
    except RuntimeError:
        pass
    calls, seconds = clock.take()["chaos"]
    assert calls == 1 and seconds >= 0


def test_no_clock_times_nothing():
    with timed(None, "motion"):
        pass  # tests and tools build pipeline parts without a clock


def test_cameras_are_summed_into_one_budget():
    a, b = {"person": (10, 0.5)}, {"person": (30, 1.5), "tier2_run": (2, 4.0)}
    budget = summarise([a, b], window_s=10.0)
    assert budget["person"] == {"per_s": 4.0, "ms": 50.0, "cores": 0.2}
    assert budget["tier2_run"] == {"per_s": 0.2, "ms": 2000.0, "cores": 0.4}
    assert list(budget) == ["person", "tier2_run"], "reported in the order a frame meets them"


def test_process_cpu_is_measured_in_cores():
    cpu = ProcessCpu()
    deadline = time.monotonic() + 0.2
    while time.monotonic() < deadline:
        pass
    assert 0.3 < cpu.take() < 8

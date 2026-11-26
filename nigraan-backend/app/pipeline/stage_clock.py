"""Where the pipeline's time goes, per stage — NFR-PER-3, NFR-PER-5, SC-2.

The SRS asks for the per-model CPU budget to be **measured and published**,
not asserted (§3.2.1, NFR-PER-3/5). Until this existed the only numbers were
whole-process CPU and an occasional benchmark of one model alone, and the two
disagreed by a factor of three: Tier-2 took 1.6 s alone and 5.4 s beside five
cameras. Which stage the other cores went to was a guess.

**Wall time inside each stage, counted per call.** Each stage is timed where it
runs (inside the worker thread for the ones that leave the event loop), so the
figure is how long that work held a thread, contention included. Summed over a
window and divided by the window it is the stage's share of cores; divided by
its calls it is milliseconds per call. ONNX Runtime's own intra-op threads are
inside those calls, so a 3-thread Tier-2 pass busy for 2 s counts 2 s, not 6:
the process CPU beside it (`process_cores`) is the check on the total.

Cheap by construction: a `perf_counter` pair and a dict update under a lock,
against stages that cost milliseconds.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager

#: The order stages are reported in: the order a frame meets them.
STAGES = (
    "decode",
    "frame",
    "evidence",
    "low_light",
    "motion",
    "person",
    "chaos",
    "buffers",
    "tier1",
    "tier2_wait",
    "tier2_run",
    "weapon",
    "reid",
    "reid_embed",
    "reid_search",
    "reid_picture",
    "reid_db",
)


class StageClock:
    """Calls and seconds per stage since the last `take()`. Thread-safe."""

    __slots__ = ("_lock", "_totals")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._totals: dict[str, list[float]] = {}

    def add(self, stage: str, seconds: float) -> None:
        with self._lock:
            total = self._totals.get(stage)
            if total is None:
                self._totals[stage] = [1, seconds]
            else:
                total[0] += 1
                total[1] += seconds

    @contextmanager
    def time(self, stage: str) -> Iterator[None]:
        started = time.perf_counter()
        try:
            yield
        finally:
            self.add(stage, time.perf_counter() - started)

    def take(self) -> dict[str, tuple[int, float]]:
        """The totals so far, as `{stage: (calls, seconds)}`, and start again."""
        with self._lock:
            taken = {stage: (int(c), s) for stage, (c, s) in self._totals.items()}
            self._totals = {}
        return taken


def timed(clock: StageClock | None, stage: str):
    """`clock.time(stage)`, or nothing when no clock was given (tests, tools)."""
    return clock.time(stage) if clock is not None else _NOTHING


class _Nothing:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *exc) -> bool:
        return False


_NOTHING = _Nothing()


def summarise(
    takes: Iterable[dict[str, tuple[int, float]]], window_s: float
) -> dict[str, dict[str, float]]:
    """Merge several clocks' takes into `{stage: {per_s, ms, cores}}`.

    - `per_s`: calls per second across every camera,
    - `ms`: mean milliseconds per call,
    - `cores`: seconds spent per second of wall time — the share of a core.
    """
    merged: dict[str, list[float]] = {}
    for take in takes:
        for stage, (calls, seconds) in take.items():
            total = merged.setdefault(stage, [0, 0.0])
            total[0] += calls
            total[1] += seconds
    window = max(window_s, 1e-9)
    order = {stage: i for i, stage in enumerate(STAGES)}
    return {
        stage: {
            "per_s": round(calls / window, 2),
            "ms": round(seconds * 1000 / calls, 1) if calls else 0.0,
            "cores": round(seconds / window, 3),
        }
        for stage, (calls, seconds) in sorted(
            merged.items(), key=lambda kv: (order.get(kv[0], len(order)), kv[0])
        )
    }


class ProcessCpu:
    """Cores the whole process used between two readings (user + system)."""

    __slots__ = ("_cpu", "_wall")

    def __init__(self) -> None:
        self._cpu, self._wall = _cpu_now(), time.monotonic()

    def take(self) -> float:
        cpu, wall = _cpu_now(), time.monotonic()
        used = (cpu - self._cpu) / max(wall - self._wall, 1e-9)
        self._cpu, self._wall = cpu, wall
        return round(used, 2)


def _cpu_now() -> float:
    times = os.times()
    return times.user + times.system


__all__ = ["STAGES", "ProcessCpu", "StageClock", "summarise", "timed"]

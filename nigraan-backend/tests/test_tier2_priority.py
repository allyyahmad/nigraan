"""D72: Tier-2 goes to the most urgent camera, and background work yields to it."""

import asyncio
import sys
import threading
import time

import pytest

from app.pipeline.background import run_in_background
from app.pipeline.learned_path import _PriorityGate


def _queue(gate: _PriorityGate, priority: int, order: list, name: str) -> threading.Thread:
    def wait():
        assert gate.acquire(priority, timeout=5)
        order.append(name)
        time.sleep(0.02)
        gate.release()

    t = threading.Thread(target=wait)
    t.start()
    return t


def _wait_until_queued(gate: _PriorityGate, n: int) -> None:
    deadline = time.monotonic() + 2
    while len(gate._waiting) < n:
        assert time.monotonic() < deadline, "the waiters never queued"
        time.sleep(0.005)


def test_the_urgent_camera_goes_first_however_late_it_asked():
    """The bug: a `threading.Lock` wakes any waiter, so a quiet camera was as
    likely to get the model next as the one showing a fight."""
    gate = _PriorityGate()
    assert gate.acquire(0)  # Tier-2 busy on some camera.
    order: list[str] = []
    threads = [_queue(gate, 0, order, "quiet-1")]
    _wait_until_queued(gate, 1)
    threads.append(_queue(gate, 0, order, "quiet-2"))
    _wait_until_queued(gate, 2)
    threads.append(_queue(gate, 1, order, "fight"))
    _wait_until_queued(gate, 3)

    gate.release()
    for t in threads:
        t.join(5)
    assert order == ["fight", "quiet-1", "quiet-2"]


def test_a_waiter_that_times_out_leaves_the_queue():
    gate = _PriorityGate()
    assert gate.acquire(0)
    assert gate.acquire(1, timeout=0.05) is False
    assert gate._waiting == []
    gate.release()
    # Free again: the next caller gets it at once.
    assert gate.acquire(0, timeout=0.05)
    gate.release()
    assert not gate.locked()


def test_a_timed_out_head_does_not_block_the_next_in_line():
    gate = _PriorityGate()
    assert gate.acquire(0)
    order: list[str] = []
    later = _queue(gate, 0, order, "later")
    _wait_until_queued(gate, 1)
    # An urgent waiter jumps the queue, then gives up.
    assert gate.acquire(5, timeout=0.05) is False
    gate.release()
    later.join(5)
    assert order == ["later"]


def test_background_work_runs_below_normal_priority():
    """Evidence clips and Re-ID sightings took Tier-2's CPU (5.75 s live against
    1.6 s alone). They run on lowered threads now."""

    def priority():
        if sys.platform == "win32":
            from app.pipeline.background import _kernel32

            k = _kernel32()
            return k.GetThreadPriority(k.GetCurrentThread())
        import os

        return os.getpriority(os.PRIO_PROCESS, threading.get_native_id())

    got = asyncio.run(run_in_background(priority))
    if sys.platform == "win32":
        assert got == -1  # THREAD_PRIORITY_BELOW_NORMAL
    else:
        assert got >= 10


def test_background_work_is_not_on_the_default_executor():
    """Lowered threads must not be shared with Tier-2's own calls."""
    name = asyncio.run(run_in_background(lambda: threading.current_thread().name))
    assert name.startswith("nigraan-background")


@pytest.mark.parametrize("args", [(1, 2), ()])
def test_arguments_and_results_pass_through(args):
    assert asyncio.run(run_in_background(lambda *a: sum(a), *args)) == sum(args)

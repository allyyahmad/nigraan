"""Low-priority threads for the pipeline's background work (D72).

Evidence clips and Re-ID sightings share the pipeline process with Tier-2, and
on the demo's 4-core laptop they took its CPU: Tier-2 ran a median 5.75 s live
against 1.6 s alone, so each camera was looked at once every ~20 s and short
crimes fell between the looks. These jobs can wait a second; a detection
cannot. They run here, on threads the operating system schedules below the
frame loops and Tier-2.

A dedicated pool rather than lowering the shared default executor's threads
for the duration of a call: on Linux an unprivileged thread cannot raise its
own priority back, so a lowered thread in the shared pool would later run
Tier-2 slowly too.
"""

from __future__ import annotations

import asyncio
import contextvars
import functools
import logging
import os
import sys
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

log = logging.getLogger(__name__)

T = TypeVar("T")

#: Two: an evidence extraction and a Re-ID sighting can proceed together, and
#: neither takes a third core from detection.
_WORKERS = 2

_pool: ThreadPoolExecutor | None = None
_pool_lock = threading.Lock()


def _kernel32():
    """kernel32 with its handle types declared. Left to ctypes' default `int`,
    the pseudo-handle is truncated to 32 bits on 64-bit Windows, and the call
    fails without a word: found by the test, the first version lowered nothing."""
    import ctypes
    from ctypes import wintypes

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetCurrentThread.restype = wintypes.HANDLE
    k.GetCurrentThread.argtypes = []
    k.SetThreadPriority.restype = wintypes.BOOL
    k.SetThreadPriority.argtypes = [wintypes.HANDLE, ctypes.c_int]
    k.GetThreadPriority.restype = ctypes.c_int
    k.GetThreadPriority.argtypes = [wintypes.HANDLE]
    return k


def lower_current_thread() -> bool:
    """Put the calling thread below normal priority. True if it worked."""
    try:
        if sys.platform == "win32":
            k = _kernel32()
            # THREAD_PRIORITY_BELOW_NORMAL; GetCurrentThread is a pseudo-handle.
            return bool(k.SetThreadPriority(k.GetCurrentThread(), -1))
        # Linux: a thread's nice value is per thread, addressed by its native id.
        os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
        return True
    except Exception:  # pragma: no cover - platform without the call
        log.debug("could not lower a background thread's priority", exc_info=True)
        return False


def _pool_or_create() -> ThreadPoolExecutor:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(
                max_workers=_WORKERS,
                thread_name_prefix="nigraan-background",
                initializer=lower_current_thread,
            )
        return _pool


async def run_in_background(fn: Callable[..., T], /, *args, **kwargs) -> T:
    """`asyncio.to_thread`, on a low-priority thread. The context is copied, so
    a correlation id set by the caller still reaches the log lines."""
    loop = asyncio.get_running_loop()
    ctx = contextvars.copy_context()
    call = functools.partial(ctx.run, fn, *args, **kwargs)
    return await loop.run_in_executor(_pool_or_create(), call)


def shutdown() -> None:
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.shutdown(wait=False, cancel_futures=True)
            _pool = None


def reserve_memory(megabytes: int) -> bool:
    """Ask Windows to keep this process's working set at `megabytes` or more
    (D72). A hard minimum: pages under it are not trimmed when memory runs
    short, so the models stay in RAM and other programs are paged instead.
    No-op off Windows or at 0; a refusal is logged, not raised."""
    if megabytes <= 0 or sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.GetCurrentProcess.argtypes = []
        k.SetProcessWorkingSetSizeEx.restype = wintypes.BOOL
        k.SetProcessWorkingSetSizeEx.argtypes = [
            wintypes.HANDLE,
            ctypes.c_size_t,
            ctypes.c_size_t,
            wintypes.DWORD,
        ]
        low = megabytes * 1024 * 1024
        # QUOTA_LIMITS_HARDWS_MIN_ENABLE | QUOTA_LIMITS_HARDWS_MAX_DISABLE: the
        # floor is enforced, the ceiling is not.
        ok = k.SetProcessWorkingSetSizeEx(k.GetCurrentProcess(), low, low * 2, 0x1 | 0x8)
        if ok:
            log.info("pipeline memory reserved: %d MB stays in RAM (D72)", megabytes)
        else:
            log.warning(
                "could not reserve %d MB of RAM (Windows error %d); the pipeline may be "
                "paged out when memory runs short",
                megabytes,
                ctypes.get_last_error(),
            )
        return bool(ok)
    except Exception:
        log.warning("could not reserve RAM for the pipeline", exc_info=True)
        return False
